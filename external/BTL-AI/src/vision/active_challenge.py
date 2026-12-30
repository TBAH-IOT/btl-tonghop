"""Random, timed pose response evidence, independent of identity and permission.

The sequence is CENTER followed by (random turn, CENTER) for each turn. Only the
current prompt is returned. A different pose, including the previous target
while moving back to center, resets the hold instead of immediately failing.
It cannot skip a prompt; the original step/session deadlines still apply.

Nose displacement is a coarse image measurement, not calibrated 3D head pose.
Passing this challenge alone does not prove liveness or defeat replay attacks.
The caller binds a challenge to the member/continuity epoch, combines passive
PAD, and manages retry cooldown. This object never restarts itself or grants
authorization. All timing comes from observation timestamps, not wall time.
"""

from dataclasses import dataclass
import math
from numbers import Integral, Real
import secrets

from src.config import ChallengeConfig
from src.core.types import FaceDetection


@dataclass(frozen=True)
class ChallengeResult:
    status: str
    prompt: str
    reason: str
    step_index: int
    total_steps: int
    valid_until_ms: int | None = None


class ActiveChallenge:
    """Require both distinct observations and elapsed hold time for every step.

    ``step_index`` is the number of completed steps, from zero to total_steps.
    Deadlines are exclusive: reaching a step/session deadline fails, and reaching
    valid_until_ms expires a passed result. Equal timestamps do not add evidence.
    Passed observations still require valid quality/landmarks and uninterrupted
    timing; valid_until_ms is never refreshed. Failed/expired states are terminal.
    """

    def __init__(self, config: ChallengeConfig, chooser=None):
        if not isinstance(config, ChallengeConfig):
            raise ValueError("config must be ChallengeConfig")
        for name in ("turns", "hold_frames", "hold_ms", "step_timeout_ms", "session_timeout_ms",
                     "max_observation_gap_ms", "valid_for_ms", "retry_cooldown_ms"):
            value = getattr(config, name)
            minimum = 0 if name == "retry_cooldown_ms" else 1
            if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        for name in ("turn_threshold", "center_threshold"):
            value = getattr(config, name)
            if (isinstance(value, bool) or not isinstance(value, Real)
                    or not math.isfinite(value) or not 0 < value <= 1):
                raise ValueError(f"{name} must be finite and in (0, 1]")
        if config.center_threshold >= config.turn_threshold:
            raise ValueError("center_threshold must be less than turn_threshold")
        if not config.hold_ms < config.step_timeout_ms <= config.session_timeout_ms:
            raise ValueError("hold_ms must be < step_timeout_ms <= session_timeout_ms")
        if chooser is not None and not callable(chooser):
            raise ValueError("chooser must be callable")
        choose = chooser if chooser is not None else secrets.choice
        steps = ["CENTER"]
        for _ in range(config.turns):
            turn = choose(("LEFT", "RIGHT"))
            if not isinstance(turn, str) or turn not in ("LEFT", "RIGHT"):
                raise ValueError("chooser must return LEFT or RIGHT")
            steps.extend((turn, "CENTER"))
        self.config = config
        self._steps = tuple(steps)
        self._index = 0
        self._started_ms: int | None = None
        self._step_started_ms: int | None = None
        self._last_timestamp_ms: int | None = None
        self._hold_started_ms: int | None = None
        self._hold_frames = 0
        self._result = self._active("WAITING_FOR_POSE")

    def _active(self, reason: str) -> ChallengeResult:
        self._result = ChallengeResult("ACTIVE", self._steps[self._index], reason,
                                       self._index, len(self._steps))
        return self._result

    def _terminal(self, status: str, reason: str, valid_until_ms=None) -> ChallengeResult:
        self._hold_started_ms = None
        self._hold_frames = 0
        self._result = ChallengeResult(status, "", reason, self._index,
                                       len(self._steps), valid_until_ms)
        return self._result

    def _pose(self, detection: FaceDetection) -> str | None:
        try:
            points = tuple(tuple(point) for point in detection.landmarks)
            if len(points) != 5 or any(len(point) != 2 for point in points):
                return None
            if any(isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value)
                   for point in points for value in point):
                return None
            eye_distance = abs(float(points[1][0]) - float(points[0][0]))
            if not math.isfinite(eye_distance) or eye_distance <= 1e-6:
                return None
            offset = (float(points[2][0]) - (float(points[0][0]) + float(points[1][0])) / 2) / eye_distance
            if not math.isfinite(offset):
                return None
        except (TypeError, ValueError, OverflowError):
            return None
        magnitude = abs(offset)
        if magnitude <= self.config.center_threshold or math.isclose(
            magnitude, self.config.center_threshold, rel_tol=0., abs_tol=1e-12
        ):
            return "CENTER"
        if magnitude >= self.config.turn_threshold or math.isclose(
            magnitude, self.config.turn_threshold, rel_tol=0., abs_tol=1e-12
        ):
            return "RIGHT" if offset > 0 else "LEFT"
        return "TRANSITION"

    def observe(self, detection: FaceDetection, timestamp_ms: int) -> ChallengeResult:
        if self._result.status in ("FAILED", "EXPIRED"):
            return self._result
        if (isinstance(timestamp_ms, bool) or not isinstance(timestamp_ms, Integral)
                or timestamp_ms < 0):
            return self._terminal("FAILED", "INVALID_TIMESTAMP")
        timestamp_ms = int(timestamp_ms)
        previous_ms = self._last_timestamp_ms
        if previous_ms is not None and timestamp_ms < previous_ms:
            return self._terminal("FAILED", "NON_MONOTONIC_TIMESTAMP")
        if self._result.status == "PASSED" and timestamp_ms >= self._result.valid_until_ms:
            return self._terminal("EXPIRED", "VALIDITY_EXPIRED")
        if previous_ms is not None and timestamp_ms - previous_ms > self.config.max_observation_gap_ms:
            return self._terminal("FAILED", "OBSERVATION_GAP")
        self._last_timestamp_ms = timestamp_ms
        if not isinstance(detection, FaceDetection):
            return self._terminal("FAILED", "INVALID_DETECTION")
        if detection.quality_status != "GOOD":
            return self._terminal("FAILED", "LOW_QUALITY")
        pose = self._pose(detection)
        if pose is None:
            return self._terminal("FAILED", "INVALID_LANDMARKS")
        if self._result.status == "PASSED":
            return self._result
        if self._started_ms is None:
            self._started_ms = self._step_started_ms = timestamp_ms
        if timestamp_ms - self._started_ms >= self.config.session_timeout_ms:
            return self._terminal("FAILED", "SESSION_TIMEOUT")
        if timestamp_ms - self._step_started_ms >= self.config.step_timeout_ms:
            return self._terminal("FAILED", "STEP_TIMEOUT")
        if previous_ms == timestamp_ms:
            return self._active("DUPLICATE_TIMESTAMP")
        if pose != self._steps[self._index]:
            self._hold_started_ms = None
            self._hold_frames = 0
            return self._active("WAITING_FOR_POSE")
        if self._hold_started_ms is None:
            self._hold_started_ms = timestamp_ms
        self._hold_frames += 1
        if (self._hold_frames < self.config.hold_frames
                or timestamp_ms - self._hold_started_ms < self.config.hold_ms):
            return self._active("HOLDING_POSE")
        self._index += 1
        self._hold_started_ms = None
        self._hold_frames = 0
        self._step_started_ms = timestamp_ms
        if self._index == len(self._steps):
            return self._terminal("PASSED", "ACTIVE_CHALLENGE_PASSED", timestamp_ms + self.config.valid_for_ms)
        return self._active("STEP_COMPLETED")
