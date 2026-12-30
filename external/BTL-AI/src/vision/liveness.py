"""Combine PAD and an expiring challenge per identity/track; never motor authority."""

from dataclasses import dataclass
import math

from src.core.types import PADResult, TrackLiveness
from src.vision.face_detector import VisionError


@dataclass
class _Evidence:
    member_id: str
    live_frames: int = 0
    challenge: object | None = None


class LivenessChecker:
    def __init__(self, config, *, pad=None, challenge_factory=None):
        if config.pad is None or config.challenge is None or config.recognition is None:
            raise ValueError("LivenessChecker cần cấu hình PAD, challenge và recognition")
        from src.vision.active_challenge import ActiveChallenge
        from src.vision.passive_pad import PassivePAD
        self.config = config
        self.pad = pad if pad is not None else PassivePAD(config.pad)
        self.challenge_factory = challenge_factory or ActiveChallenge
        self._states = {}
        # Retry deadlines outlive discarded identity/PAD evidence. A brief
        # UNKNOWN/poor-quality frame must not bypass a failed attempt's delay.
        self._cooldowns = {}
        self._last_timestamp_ms = None

    def reset(self):
        """Discard evidence; retry deadlines remain until a later frame expires them."""
        self._states = {}

    def evaluate(self, frame, detections, tracks, identities):
        previous = self._states
        self._states = {}
        timestamp = frame.timestamp_ms
        if (type(timestamp) is not int or timestamp < 0 or
                (self._last_timestamp_ms is not None and timestamp <= self._last_timestamp_ms)):
            raise VisionError("Liveness cần timestamp tăng nghiêm ngặt")
        if (self._last_timestamp_ms is not None and
                timestamp - self._last_timestamp_ms > self.config.challenge.max_observation_gap_ms):
            previous = {}
        self._last_timestamp_ms = timestamp
        self._cooldowns = {key: deadline for key, deadline in self._cooldowns.items()
                           if timestamp < deadline}
        identity_by_key = {(item.track_id, item.continuity_epoch): item for item in identities}
        results = []
        next_states = {}
        for track in tracks:
            key = (track.track_id, track.continuity_epoch)
            identity = identity_by_key.get(key)
            reason = None
            candidates = [face for face in detections if face.bbox == track.bbox]
            if track.tracking_status != "ACTIVE":
                reason = "TRACK_" + track.tracking_status
            elif track.quality_status != "GOOD":
                reason = "LOW_QUALITY"
            elif identity is None or identity.identity not in self.config.recognition.allowed_member_ids:
                reason = "IDENTITY_NOT_CONFIRMED"
            elif len(candidates) != 1:
                reason = "ASSOCIATION_UNCERTAIN"
            elif len(detections) > 1:
                from src.vision.track_liveness import crop_has_other_face
                if crop_has_other_face(candidates[0],detections,frame.image,self.config.pad):
                    reason = 'PAD_CROP_OTHER_FACE'
            if reason:
                results.append(TrackLiveness(track.track_id, track.continuity_epoch, reason=reason))
                continue

            passive = self.pad.check(frame.image, candidates[0])
            if (not isinstance(passive, PADResult) or passive.status not in {"LIVE", "SPOOF", "UNCERTAIN"}
                    or (passive.live_score is not None and
                        (type(passive.live_score) not in (int, float) or not math.isfinite(passive.live_score)
                         or not 0 <= passive.live_score <= 1))
                    or (passive.status != "UNCERTAIN" and passive.live_score is None)):
                raise VisionError("Kết quả PAD không hợp lệ")
            if passive.status != "LIVE":
                results.append(TrackLiveness(
                    track.track_id, track.continuity_epoch,
                    status="SPOOF" if passive.status == "SPOOF" else "UNCERTAIN",
                    passive_status=passive.status, live_score=passive.live_score,
                    challenge_status="CANCELLED", reason=passive.reason))
                continue

            state = previous.get(key)
            if state is None or state.member_id != identity.identity:
                state = _Evidence(identity.identity)
            state.live_frames += 1
            next_states[key] = state
            if timestamp < self._cooldowns.get(key, 0):
                results.append(TrackLiveness(
                    track.track_id, track.continuity_epoch, passive_status="LIVE",
                    live_score=passive.live_score, challenge_status="COOLDOWN", reason="RETRY_COOLDOWN"))
                continue
            if state.live_frames < self.config.pad.stable_frames:
                results.append(TrackLiveness(
                    track.track_id, track.continuity_epoch, passive_status="LIVE",
                    live_score=passive.live_score, reason="PAD_STABILIZING"))
                continue
            if state.challenge is None:
                state.challenge = self.challenge_factory(self.config.challenge)
            challenge = state.challenge.observe(candidates[0], timestamp)
            if challenge.status not in {"ACTIVE", "PASSED", "FAILED", "EXPIRED"}:
                raise VisionError("Kết quả challenge không hợp lệ")
            passed = (challenge.status == "PASSED" and type(challenge.valid_until_ms) is int
                      and timestamp < challenge.valid_until_ms)
            if challenge.status == "PASSED" and not passed:
                raise VisionError("Challenge PASSED không có thời hạn hợp lệ")
            results.append(TrackLiveness(
                track.track_id, track.continuity_epoch,
                status="LIVE" if passed else "UNCERTAIN", passive_status="LIVE",
                live_score=passive.live_score, challenge_status=challenge.status,
                prompt=challenge.prompt, reason="PAD_AND_CHALLENGE_PASSED" if passed else challenge.reason,
                step_index=challenge.step_index, total_steps=challenge.total_steps,
                valid_until_ms=challenge.valid_until_ms if passed else None))
            if challenge.status in {"FAILED", "EXPIRED"}:
                state.challenge = None
                state.live_frames = 0
                self._cooldowns[key] = timestamp + self.config.challenge.retry_cooldown_ms
        # A missing track, epoch change, UNKNOWN or PAD uncertainty loses evidence.
        self._states = next_states
        return tuple(results)
