"""Causal, conservative PAD decisions independent of camera and identity.

No score is changed or averaged. LIVE always needs a fresh, quality-gated LIVE
frame plus sustained evidence; any quality-gated PAD SPOOF observation vetoes LIVE
for the remainder of that trial. This cannot accept a new attack that never
had a frame-level LIVE on the same input stream. New detector/crop variants do
not inherit that guarantee and require their own presentation tests.
"""

from collections import deque
from dataclasses import dataclass
import math
from numbers import Integral, Real


@dataclass(frozen=True)
class TemporalConfig:
    min_live_frames: int = 3
    min_live_ms: int = 250
    min_spoof_frames: int = 3
    min_spoof_ms: int = 250
    window_ms: int = 1000
    max_gap_ms: int = 500
    spoof_hold_ms: int = 500
    hold_spoof: bool = True
    keep_scored_gray: bool = False
    final_negative_latch: bool = False

    def __post_init__(self):
        for key in ("min_live_frames", "min_spoof_frames", "window_ms", "max_gap_ms"):
            if type(getattr(self, key)) is not int or getattr(self, key) < 1:
                raise ValueError(f"{key} must be a positive integer")
        for key in ("min_live_ms", "min_spoof_ms", "spoof_hold_ms"):
            if type(getattr(self, key)) is not int or getattr(self, key) < 0:
                raise ValueError(f"{key} must be a nonnegative integer")
        for key in ("hold_spoof", "keep_scored_gray", "final_negative_latch"):
            if type(getattr(self, key)) is not bool:
                raise ValueError(f"{key} must be boolean")
        if max(self.min_live_ms, self.min_spoof_ms) > self.window_ms:
            raise ValueError("Minimum evidence duration must fit inside window_ms")
        if self.spoof_hold_ms > self.max_gap_ms:
            raise ValueError("Negative hold must not outlive max_gap_ms")


@dataclass(frozen=True)
class TemporalResult:
    status: str = "UNKNOWN"
    reason: str = "NO_EVIDENCE"
    ever_accepted_live: bool = False
    current_live_allowed: bool = False
    stable_live_frames: int = 0
    stable_spoof_frames: int = 0
    spoof_veto: bool = False
    valid_until_ms: int | None = None


class TemporalDecision:
    """One independent trial/session; call reset() before changing presentation.

    Parameters are validation candidates, not calibrated population thresholds.
    The defaults reuse the existing three-frame/250ms stability conventions and
    500ms observation gap. Model thresholds remain caller-supplied and unchanged.

    ``track_key`` is a (track ID, continuity epoch) pair on current detections.
    None permits historical solo CSV replay, which cannot prove real continuity.
    A track change, missed face, poor quality, or long gap clears positive
    stability. Error and multiple-face contamination are sticky within a trial;
    only reset() clears them or the SPOOF veto. Negative-only evidence may bridge
    a short quality skip, never a missing face, person change or elapsed deadline.
    """

    def __init__(self, config=TemporalConfig(), *, live_threshold=.9, spoof_threshold=.2):
        if not isinstance(config, TemporalConfig):
            raise ValueError("config must be TemporalConfig")
        for value in (live_threshold, spoof_threshold):
            if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
                raise ValueError("PAD thresholds must be finite numbers")
        if not 0 <= spoof_threshold < live_threshold <= 1:
            raise ValueError("PAD thresholds must satisfy 0 <= spoof < live <= 1")
        self.config = config
        self.live_threshold = float(live_threshold)
        self.spoof_threshold = float(spoof_threshold)
        self.reset()

    def reset(self):
        self._last_ms = None
        self._clock_watermark = None
        self._track = None
        self._track_observed = False
        self._live = deque()
        self._spoof = deque()
        self._last_reliable_spoof_ms = None
        self._negative_latched = False
        self._current_face_count = 0
        self._raw_live_seen = False
        self._spoof_veto = False
        self._error = False
        self._multi_face = False
        self._ever_live = False
        self._result = TemporalResult()

    def _clear_stability(self):
        self._live.clear()
        self._spoof.clear()
        self._last_reliable_spoof_ms = None
        self._negative_latched = False

    def _publish(self, status, reason, until=None):
        self._ever_live |= status == "LIVE"
        self._result = TemporalResult(status, reason, self._ever_live, status == "LIVE",
                                      len(self._live), len(self._spoof), self._spoof_veto, until)
        return self._result

    def _record_frame_evidence(self, timestamp_ms, label):
        """Legacy policy: any trusted raw SPOOF sets a whole-trial veto."""
        if label == "LIVE":
            self._raw_live_seen = True
        if label == "SPOOF":
            self._spoof_veto = True

    def invalidate_current(self, reason, *, spoof_evidence=False):
        """Reject stale/ambiguous upstream observations without forgetting danger.

        Call after a timestamped UNKNOWN update. A quality-gated raw SPOOF may
        veto future LIVE even when its tracking/age cannot support classification.
        No negative or positive classification is carried through this boundary.
        """
        if not isinstance(reason, str) or not reason or type(spoof_evidence) is not bool:
            self._error = True
            self._clear_stability()
            self._publish("ERROR", "INVALID_EVIDENCE")
            raise ValueError("Invalid current-observation rejection")
        self._spoof_veto |= spoof_evidence
        self._clear_stability()
        return self._publish("ERROR" if self._error else "UNKNOWN", reason)

    @staticmethod
    def _timestamp(value):
        if isinstance(value, bool) or not isinstance(value, Integral) or value < 0:
            raise ValueError("timestamp_ms must be a nonnegative integer")
        return int(value)

    def update(self, timestamp_ms, label, score=None, face_count=1, track_key=None,
               quality_good=None, reason=""):
        try:
            return self._update(timestamp_ms, label, score, face_count, track_key, quality_good, reason)
        except Exception:
            self._error = True
            self._clear_stability()
            self._publish("ERROR", "INVALID_EVIDENCE")
            raise

    def _update(self, timestamp_ms, label, score, face_count, track_key, quality_good, reason):
        timestamp_ms = self._timestamp(timestamp_ms)
        if self._last_ms is not None and timestamp_ms <= self._last_ms:
            raise ValueError("Temporal timestamps must increase strictly")
        if self._clock_watermark is not None and timestamp_ms < self._clock_watermark:
            raise ValueError("Observation cannot precede the latest finish clock")
        if label not in ("LIVE", "SPOOF", "UNKNOWN", "NO_FACE", "ERROR"):
            raise ValueError("Unsupported frame label")
        if isinstance(face_count, bool) or not isinstance(face_count, Integral) or face_count < 0:
            raise ValueError("face_count must be a nonnegative integer")
        if quality_good is not None and type(quality_good) is not bool:
            raise ValueError("quality_good must be boolean or unknown")
        if not isinstance(reason, str):
            raise ValueError("reason must be a string")
        if track_key is not None and (not isinstance(track_key, tuple) or len(track_key) != 2
                or any(isinstance(v, bool) or not isinstance(v, Integral) or v < 0 for v in track_key)):
            raise ValueError("track_key must be a (track_id, continuity_epoch) pair")
        if score is not None:
            if isinstance(score, bool) or not isinstance(score, Real) or not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError("PAD score must be finite and in [0,1]")
            if face_count != 1 or quality_good is not True:
                raise ValueError("A PAD score requires one quality-gated face")
            expected = ("LIVE" if score >= self.live_threshold else
                        "SPOOF" if score <= self.spoof_threshold else "UNKNOWN")
            if label != expected:
                raise ValueError("Frame label does not match unchanged PAD thresholds")
        elif label in ("LIVE", "SPOOF"):
            raise ValueError("Binary PAD labels require a score")
        if (face_count == 0 and label not in ("NO_FACE", "ERROR")) or (label == "NO_FACE" and face_count != 0):
            raise ValueError("Face count and NO_FACE label disagree")
        gap = self._last_ms is not None and timestamp_ms - self._last_ms >= self.config.max_gap_ms
        changed = self._track_observed and track_key != self._track
        if gap or changed:
            self._clear_stability()
        self._last_ms = timestamp_ms
        self._clock_watermark = timestamp_ms
        self._current_face_count = int(face_count)
        self._track = track_key
        self._track_observed = True
        if label == "ERROR":
            self._error = True
        if face_count > 1:
            self._multi_face = True
        if self._error:
            self._clear_stability()
            return self._publish("ERROR", "PIPELINE_ERROR")
        if self._multi_face:
            self._clear_stability()
            return self._publish("UNKNOWN", "MULTI_FACE_CONTAMINATION")
        if face_count == 0:
            self._clear_stability()
            return self._publish("NO_FACE", "NO_CURRENT_FACE")
        self._record_frame_evidence(timestamp_ms, label)
        # Reliable opposite evidence is never outvoted or forgotten by a window.
        if self._raw_live_seen and self._spoof_veto:
            self._clear_stability()
            return self._publish("UNKNOWN", "CONFLICTING_PAD_EVIDENCE")
        for samples in (self._live, self._spoof):
            while samples and timestamp_ms - samples[0] > self.config.window_ms:
                samples.popleft()
        if label != "LIVE" and not (self.config.keep_scored_gray and label == "UNKNOWN" and score is not None):
            self._live.clear()
        if label != "SPOOF":
            self._spoof.clear()
        if label == "LIVE":
            self._live.append(timestamp_ms)
            stable = (len(self._live) >= self.config.min_live_frames
                      and timestamp_ms - self._live[0] >= self.config.min_live_ms)
            if stable and not self._spoof_veto:
                return self._publish("LIVE", "SUSTAINED_CURRENT_LIVE", timestamp_ms + self.config.max_gap_ms)
            return self._publish("UNKNOWN", "LIVE_STABILIZING")
        if label == "SPOOF":
            self._spoof.append(timestamp_ms)
            stable = (len(self._spoof) >= self.config.min_spoof_frames
                      and timestamp_ms - self._spoof[0] >= self.config.min_spoof_ms)
            if stable:
                self._last_reliable_spoof_ms = timestamp_ms
                self._negative_latched = True
                return self._publish("SPOOF", "SUSTAINED_SPOOF", timestamp_ms + self.config.spoof_hold_ms)
            return self._publish("UNKNOWN", "SPOOF_STABILIZING")
        # Never carry LIVE through an unscored/uncertain current observation.
        last = self._last_reliable_spoof_ms
        if (self.config.hold_spoof and last is not None
                and timestamp_ms - last < self.config.spoof_hold_ms):
            return self._publish("SPOOF", "RECENT_SPOOF_DURING_QUALITY_SKIP", last + self.config.spoof_hold_ms)
        return self._publish("UNKNOWN", reason or "NO_SUSTAINED_CURRENT_EVIDENCE")

    def finish(self, timestamp_ms=None, error=False):
        if type(error) is not bool:
            self._error = True
            self._clear_stability()
            self._publish("ERROR", "INVALID_EVIDENCE")
            raise ValueError("error must be boolean")
        if error:
            self._error = True
        if self._error:
            return self._publish("ERROR", "PIPELINE_ERROR")
        if self._multi_face:
            return self._publish("UNKNOWN", "MULTI_FACE_CONTAMINATION")
        now = self._clock_watermark
        if timestamp_ms is not None:
            try:
                timestamp_ms = self._timestamp(timestamp_ms)
                if self._last_ms is not None and timestamp_ms < self._last_ms:
                    raise ValueError("Finish timestamp cannot precede the last observation")
                if self._clock_watermark is not None and timestamp_ms < self._clock_watermark:
                    raise ValueError("Finish clock cannot move backwards")
            except ValueError:
                self._error = True
                self._clear_stability()
                self._publish("ERROR", "INVALID_EVIDENCE")
                raise
            now = timestamp_ms
            self._clock_watermark = timestamp_ms
            until = self._result.valid_until_ms
            if until is not None and timestamp_ms >= until:
                self._clear_stability()
                self._publish("UNKNOWN", "EVIDENCE_EXPIRED")
        # A trial-level negative classification cannot grant LIVE. Preserve raw
        # UNKNOWN frame records; summarize sustained negative evidence only when
        # the same detected subject is still present and was observed recently.
        # Missing face, a clock gap or a track change has already cleared latch.
        if (self.config.final_negative_latch and self._negative_latched
                and not self._raw_live_seen and self._current_face_count == 1
                and self._last_ms is not None and now is not None
                and now - self._last_ms < self.config.max_gap_ms):
            return self._publish("SPOOF", "SUSTAINED_NEGATIVE_TRIAL_EVIDENCE", self._last_ms + self.config.max_gap_ms)
        return self._result
