"""Fail-closed, expiring authorization from current per-track evidence only."""

from collections import Counter
from dataclasses import dataclass, replace
import math
from numbers import Integral, Real

from src.config import AppConfig, AuthorizationConfig, ChallengeConfig, FaceDetectorConfig, PADConfig, RecognitionConfig
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, TrackAuthorization, TrackIdentity, TrackLiveness


def _integer(value, name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return int(value)


def _number(value, name, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    try:
        value = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{name} is outside its finite range")
    return value


def _text(value, name, empty=False):
    if not isinstance(value, str) or not empty and not value.strip():
        raise ValueError(f"{name} must be a string" + ("" if empty else " with content"))
    return value


def _bbox(value):
    if not isinstance(value, (tuple, list)) or len(value) != 4:
        raise ValueError("bbox must have four finite xyxy coordinates")
    values = tuple(_number(item, "bbox coordinate", 0, float("inf")) for item in value)
    width, height = values[2] - values[0], values[3] - values[1]
    if width <= 0 or height <= 0 or not math.isfinite(width * height) or width * height <= 0:
        raise ValueError("bbox must have positive finite dimensions and area")
    return values


def _reasons(value):
    if not isinstance(value, (tuple, list)):
        raise ValueError("quality_reasons must be a sequence")
    return tuple(_text(item, "quality reason") for item in value)


def _key(value):
    return (_integer(value.track_id, "track_id"), _integer(value.continuity_epoch, "continuity_epoch"))


@dataclass(frozen=True)
class _Session:
    decision: TrackAuthorization
    source_deadline: int | None = None

    @property
    def token(self):
        if self.source_deadline is None:
            return None
        return (self.decision.track_id, self.decision.continuity_epoch,
                self.decision.identity, self.source_deadline)


class AuthorizationPolicy:
    """Verify then arm only the same fresh identity/challenge/track continuity.

    ``now_ms`` is supplied by the caller in the source timestamp's monotonic
    clock domain, after inference. There is no internal clock. Frame age may
    equal max_frame_age_ms; source/session validity ends at its exact deadline.

    A new valid challenge first yields VERIFIED without control. Its next fresh
    valid frame yields ARMED. Neither repeated evidence nor an ARMED frame
    extends the deadline. Revoked source tokens remain blocked until their TTL;
    changing display ID/epoch cannot transfer that identity/deadline evidence.

    Structural/clock errors revoke all sessions and raise ValueError. Their
    revocations remain queued for one subsequent revoke_all(), so an exception
    cannot hide a required safe stop. No gesture, byte or transport is emitted.
    """

    def __init__(self, config: AppConfig, *, isolate_confirmed_spoof=False):
        self._validate_config(config)
        if type(isolate_confirmed_spoof) is not bool:
            raise ValueError('isolate_confirmed_spoof must be boolean')
        self.config = config
        self.isolate_confirmed_spoof = isolate_confirmed_spoof
        self._states = {}
        self._blocked = {}
        self._pending = {}
        self._last_frame_id = None
        self._last_timestamp_ms = None
        self._last_now_ms = None

    @staticmethod
    def _validate_config(config):
        if not isinstance(config, AppConfig) or type(config.stage) is not int or config.stage != 4:
            raise ValueError("AuthorizationPolicy requires a stage 4 AppConfig")
        for name, expected in (("authorization", AuthorizationConfig), ("recognition", RecognitionConfig),
                               ("pad", PADConfig), ("challenge", ChallengeConfig), ("face_detector", FaceDetectorConfig)):
            if not isinstance(getattr(config, name), expected):
                raise ValueError(f"AuthorizationPolicy requires typed {name} configuration")
        auth, recognition, pad, challenge = config.authorization, config.recognition, config.pad, config.challenge
        if _number(config.face_detector.min_quality_score, "face_detector.min_quality_score", 0, 1) <= 0:
            raise ValueError("face_detector.min_quality_score must be positive")
        for name in ("max_frame_age_ms", "max_observation_gap_ms", "session_max_ms"):
            _integer(getattr(auth, name), f"authorization.{name}", 1)
        members = recognition.allowed_member_ids
        if (not isinstance(members, tuple) or not members
                or any(not isinstance(member, str) or not member.strip() or member == "UNKNOWN" for member in members)
                or len(set(members)) != len(members)):
            raise ValueError("allowed_member_ids must contain distinct, registered non-UNKNOWN IDs")
        threshold = _number(recognition.similarity_threshold, "similarity_threshold", 0, 1)
        margin = _number(recognition.match_margin, "match_margin", 0, 1)
        if threshold <= 0 or threshold + margin > 1:
            raise ValueError("Recognition requires 0 < threshold <= threshold + margin <= 1")
        _integer(recognition.stable_frames, "recognition.stable_frames", 1)
        _integer(recognition.max_templates_per_member, "max_templates_per_member", 1)
        live = _number(pad.live_threshold, "pad.live_threshold", 0, 1)
        spoof = _number(pad.spoof_threshold, "pad.spoof_threshold", 0, 1)
        if not spoof < live:
            raise ValueError("PAD requires spoof_threshold < live_threshold")
        _integer(pad.stable_frames, "pad.stable_frames", 1)
        crop = _number(pad.crop_scale, "pad.crop_scale", 0, float("inf"))
        minimum_crop = _number(pad.min_crop_scale, "pad.min_crop_scale", 0, float("inf"))
        if not 1 < minimum_crop <= crop:
            raise ValueError("PAD requires 1 < min_crop_scale <= crop_scale")
        for name in ("turns", "hold_frames", "hold_ms", "step_timeout_ms", "session_timeout_ms",
                     "max_observation_gap_ms", "valid_for_ms", "retry_cooldown_ms"):
            _integer(getattr(challenge, name), f"challenge.{name}", 0 if name == "retry_cooldown_ms" else 1)
        center = _number(challenge.center_threshold, "center_threshold", 0, 1)
        turn = _number(challenge.turn_threshold, "turn_threshold", 0, 1)
        if not 0 < center < turn or not challenge.hold_ms < challenge.step_timeout_ms <= challenge.session_timeout_ms:
            raise ValueError("Challenge pose/time ranges are invalid")
        if not auth.max_frame_age_ms <= auth.max_observation_gap_ms <= challenge.max_observation_gap_ms:
            raise ValueError("Authorization frame age/gap must fit challenge continuity")
        if auth.session_max_ms > challenge.valid_for_ms:
            raise ValueError("Authorization session cannot outlive challenge validity")

    def _validate_frame(self, frame_id, timestamp_ms, now_ms, analysis):
        frame_id = _integer(frame_id, "frame_id")
        timestamp_ms = _integer(timestamp_ms, "timestamp_ms")
        now_ms = _integer(now_ms, "now_ms")
        if self._last_frame_id is not None and frame_id <= self._last_frame_id:
            raise ValueError("frame_id must strictly increase")
        if self._last_timestamp_ms is not None and timestamp_ms <= self._last_timestamp_ms:
            raise ValueError("timestamp_ms must strictly increase")
        if self._last_now_ms is not None and now_ms < self._last_now_ms:
            raise ValueError("now_ms must not move backwards")
        if now_ms < timestamp_ms:
            raise ValueError("Frame timestamp is in the future")
        if now_ms - timestamp_ms > self.config.authorization.max_frame_age_ms:
            raise ValueError("Frame is stale after inference")
        if not isinstance(analysis, FaceAnalysis) or type(analysis.stage) is not int or analysis.stage != 4:
            raise ValueError("Authorization requires stage 4 FaceAnalysis")
        for name in ("detections", "tracks", "identities", "liveness"):
            if not isinstance(getattr(analysis, name), (tuple, list)):
                raise ValueError(f"analysis.{name} must be a sequence")
        detections = []
        for detection in analysis.detections:
            if not isinstance(detection, FaceDetection):
                raise ValueError("detections must contain FaceDetection values")
            box = _bbox(detection.bbox)
            _number(detection.confidence, "detection.confidence", 0, 1)
            if detection.quality_status not in ("GOOD", "UNCERTAIN"):
                raise ValueError("Detection quality status is invalid")
            _reasons(detection.quality_reasons)
            if detection.blur_score is not None:
                _number(detection.blur_score, "blur_score", 0, float("inf"))
            detections.append((box, detection))
        tracks = {}
        display_ids = set()
        for track in analysis.tracks:
            if not isinstance(track, FaceTrack):
                raise ValueError("tracks must contain FaceTrack values")
            key = _key(track)
            if key in tracks or track.track_id in display_ids:
                raise ValueError("Current track IDs/keys must be unique")
            display_ids.add(track.track_id)
            _bbox(track.bbox)
            _number(track.confidence, "track.confidence", 0, 1)
            _integer(track.last_seen_ms, "last_seen_ms")
            _integer(track.hits, "hits", 1)
            if track.quality_status not in ("GOOD", "UNCERTAIN") or track.tracking_status not in (
                "ACTIVE", "OCCLUDED", "REACQUIRED", "AMBIGUOUS",
            ):
                raise ValueError("Track quality/tracking status is invalid")
            _reasons(track.quality_reasons)
            tracks[key] = track
        identities, liveness = {}, {}
        for item in analysis.identities:
            if not isinstance(item, TrackIdentity):
                raise ValueError("identities must contain TrackIdentity values")
            key = _key(item)
            if key in identities or key not in tracks:
                raise ValueError("Identity keys must be unique and refer to current tracks")
            _text(item.identity, "identity")
            _text(item.reason, "identity.reason")
            _integer(item.stable_frames, "stable_frames")
            if item.score is not None:
                _number(item.score, "identity.score", -1, 1)
            identities[key] = item
        for item in analysis.liveness:
            if not isinstance(item, TrackLiveness):
                raise ValueError("liveness must contain TrackLiveness values")
            key = _key(item)
            if key in liveness or key not in tracks:
                raise ValueError("Liveness keys must be unique and refer to current tracks")
            if item.status not in ("LIVE", "SPOOF", "UNCERTAIN") or item.passive_status not in ("LIVE", "SPOOF", "UNCERTAIN"):
                raise ValueError("Liveness/PAD status is invalid")
            if item.challenge_status not in ("NOT_STARTED", "ACTIVE", "PASSED", "FAILED", "EXPIRED", "CANCELLED", "COOLDOWN"):
                raise ValueError("Challenge status is invalid")
            _text(item.prompt, "prompt", empty=True)
            _text(item.reason, "liveness.reason")
            _integer(item.step_index, "step_index")
            _integer(item.total_steps, "total_steps")
            if item.valid_until_ms is not None:
                _integer(item.valid_until_ms, "valid_until_ms")
            if item.live_score is not None:
                _number(item.live_score, "live_score", 0, 1)
            liveness[key] = item
        return frame_id, timestamp_ms, now_ms, detections, tracks, identities, liveness

    def _block(self, token):
        if token is not None:
            self._blocked[token] = token[3]

    def _is_blocked(self, token):
        # A challenge cannot be transferred to a new display ID or continuity
        # epoch by replaying its member/deadline after the old binding was lost.
        return token in self._blocked or any(
            old[2:] == token[2:] for old in self._blocked
        )

    def _retire(self, state, reason, queue=False):
        self._block(state.token)
        previous = state.decision
        decision = TrackAuthorization(previous.track_id, previous.continuity_epoch,
                                      identity=previous.identity, reason=reason,
                                      safe_stop_required=previous.auth_status == "ARMED")
        if queue:
            key = (decision.track_id, decision.continuity_epoch)
            if key in self._pending:
                decision = replace(decision, safe_stop_required=decision.safe_stop_required or self._pending[key].safe_stop_required)
            self._pending[key] = decision
        return decision

    def _retire_all(self, reason):
        for state in self._states.values():
            self._retire(state, reason, queue=True)
        self._states = {}

    def _isolated_claims(self, analysis, timestamp_ms, now_ms):
        if not self.isolate_confirmed_spoof:
            return frozenset()
        from src.auth.negative_evidence import current_spoof_keys
        return current_spoof_keys(analysis, self.config, timestamp_ms=timestamp_ms, now_ms=now_ms)

    def _reason(self, track, timestamp_ms, detections, identity, live, collisions, box_claims, now_ms):
        if track.tracking_status != "ACTIVE":
            return "TRACK_" + track.tracking_status
        minimum_quality = self.config.face_detector.min_quality_score
        if track.quality_status != "GOOD" or track.quality_reasons or track.confidence < minimum_quality:
            return "LOW_QUALITY"
        if track.last_seen_ms != timestamp_ms:
            return "TRACK_NOT_CURRENT"
        candidates = [d for box, d in detections if box == tuple(track.bbox)]
        if len(candidates) != 1 or box_claims[tuple(track.bbox)] != 1:
            return "ASSOCIATION_UNCERTAIN"
        if (candidates[0].quality_status != "GOOD" or candidates[0].quality_reasons
                or candidates[0].confidence < minimum_quality):
            return "LOW_QUALITY"
        recognition = self.config.recognition
        if (identity is None or identity.identity not in recognition.allowed_member_ids or identity.reason != "MATCHED"
                or identity.stable_frames < recognition.stable_frames or identity.score is None
                or identity.score < recognition.similarity_threshold + recognition.match_margin):
            return "IDENTITY_NOT_CONFIRMED"
        if identity.identity in collisions:
            return "IDENTITY_COLLISION"
        if live is None:
            return "LIVENESS_NOT_CONFIRMED"
        if live.passive_status != "LIVE" or live.live_score is None or live.live_score < self.config.pad.live_threshold:
            return "PAD_NOT_LIVE"
        if self.isolate_confirmed_spoof and (
                live.pad_temporal_status != 'LIVE' or live.pad_spoof_veto is not False
                or type(live.pad_valid_until_ms) is not int
                or not now_ms < live.pad_valid_until_ms <= now_ms + self.config.authorization.max_observation_gap_ms):
            return 'PAD_NOT_CURRENT_LIVE'
        steps = 2 * self.config.challenge.turns + 1
        if (live.status == "UNCERTAIN" and live.challenge_status == "ACTIVE" and live.valid_until_ms is None
                and live.total_steps == steps and live.step_index < steps and live.prompt in ("CENTER", "LEFT", "RIGHT")):
            return "CHALLENGE_PENDING"
        if live.status != "LIVE" or live.challenge_status != "PASSED":
            return "LIVENESS_NOT_CONFIRMED"
        if live.total_steps != steps or live.step_index != steps or live.prompt:
            return "INCOMPLETE_CHALLENGE"
        if live.valid_until_ms is None or live.valid_until_ms > timestamp_ms + self.config.challenge.valid_for_ms:
            return "INVALID_LIVENESS_DEADLINE"
        if now_ms >= live.valid_until_ms:
            return "SOURCE_EXPIRED"
        return None

    def evaluate(self, frame_id, timestamp_ms, analysis, *, now_ms) -> tuple[TrackAuthorization, ...]:
        try:
            if self._pending:
                raise ValueError("Pending revocations must be consumed with revoke_all before evaluation")
            frame_id, timestamp_ms, now_ms, detections, tracks, identities, liveness = self._validate_frame(
                frame_id, timestamp_ms, now_ms, analysis,
            )
        except Exception as exc:
            self._retire_all("INVALID_POLICY_INPUT")
            if isinstance(exc, ValueError):
                raise
            raise ValueError("Malformed authorization metadata") from exc
        self._blocked = {token: deadline for token, deadline in self._blocked.items() if now_ms < deadline}
        previous, self._states = self._states, {}
        results = {}
        if self._last_timestamp_ms is not None and timestamp_ms - self._last_timestamp_ms > self.config.authorization.max_observation_gap_ms:
            results.update({key: self._retire(state, "OBSERVATION_GAP") for key, state in previous.items()})
            previous = {}
        for key, state in previous.items():
            if key not in tracks:
                results[key] = self._retire(state, "TRACK_LOST")
        isolated = self._isolated_claims(analysis, timestamp_ms, now_ms)
        matches = Counter(identity.identity for key, identity in identities.items()
                          if tracks[key].tracking_status == "ACTIVE" and identity.reason == "MATCHED"
                          and identity.identity in self.config.recognition.allowed_member_ids and key not in isolated)
        collisions = {identity for identity, count in matches.items() if count > 1}
        box_claims = Counter(tuple(track.bbox) for track in tracks.values() if track.tracking_status == "ACTIVE")
        for key, track in tracks.items():
            old = previous.get(key)
            identity, live = identities.get(key), liveness.get(key)
            name = identity.identity if identity is not None and identity.identity in self.config.recognition.allowed_member_ids else "UNKNOWN"
            token = (*key, name, int(live.valid_until_ms)) if live is not None and live.challenge_status == "PASSED" and live.valid_until_ms is not None and name != "UNKNOWN" else None
            reason = self._reason(track, timestamp_ms, detections, identity, live, collisions, box_claims, now_ms)
            if old is not None and name != old.decision.identity:
                reason = "IDENTITY_CHANGED"
            stop = results.get(key, TrackAuthorization(*key)).safe_stop_required
            if reason is not None:
                if old is not None:
                    stop |= self._retire(old, reason).safe_stop_required
                self._block(token)
                status = "CHALLENGE" if reason == "CHALLENGE_PENDING" else "LOCKED"
                decision = TrackAuthorization(*key, identity=name, auth_status=status, reason=reason,
                                              safe_stop_required=stop)
                if status == "CHALLENGE":
                    self._states[key] = _Session(replace(decision, safe_stop_required=False))
            elif self._is_blocked(token):
                if old is not None:
                    stop |= self._retire(old, "REAUTH_REQUIRED").safe_stop_required
                decision = TrackAuthorization(*key, identity=name, reason="REAUTH_REQUIRED", safe_stop_required=stop)
            elif old is not None and old.token == token:
                if now_ms >= old.decision.valid_until_ms:
                    stop |= self._retire(old, "SESSION_EXPIRED").safe_stop_required
                    decision = TrackAuthorization(*key, identity=name, reason="SESSION_EXPIRED", safe_stop_required=stop)
                else:
                    decision = replace(old.decision, auth_status="ARMED", reason="AUTHENTICATED_CURRENT_TRACK",
                                       can_control=True, safe_stop_required=stop)
                    self._states[key] = _Session(replace(decision, safe_stop_required=False), old.source_deadline)
            else:
                if old is not None:
                    stop |= self._retire(old, "EVIDENCE_CHANGED").safe_stop_required
                deadline = min(int(live.valid_until_ms), now_ms + self.config.authorization.session_max_ms)
                decision = TrackAuthorization(*key, identity=name, auth_status="VERIFIED", reason="FRESH_CHALLENGE_VERIFIED",
                                              valid_until_ms=deadline, safe_stop_required=stop)
                self._states[key] = _Session(replace(decision, safe_stop_required=False), int(live.valid_until_ms))
            results[key] = decision
        self._last_frame_id, self._last_timestamp_ms, self._last_now_ms = frame_id, timestamp_ms, now_ms
        return tuple(results[key] for key in sorted(results))

    def revoke_all(self, reason, *, now_ms) -> tuple[TrackAuthorization, ...]:
        try:
            _text(reason, "revocation reason")
            now_ms = _integer(now_ms, "now_ms")
            if self._last_now_ms is not None and now_ms < self._last_now_ms:
                raise ValueError("Revocation now_ms must not move backwards")
        except Exception as exc:
            self._retire_all("INVALID_REVOCATION_INPUT")
            if isinstance(exc, ValueError):
                raise
            raise ValueError("Malformed revocation metadata") from exc
        self._retire_all(reason)
        pending, self._pending = self._pending, {}
        self._last_now_ms = now_ms
        self._blocked = {token: deadline for token, deadline in self._blocked.items() if now_ms < deadline}
        return tuple(pending[key] for key in sorted(pending))
