"""Three display labels, without changing recognition, PAD or authorization.

FALSE means not accepted, including unresolved evidence; it does not assert
that an uncertain face is an outsider. Positive display confirmation delays
TRUE only. It never holds TRUE over a missing/unsafe current observation.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class CrowdDisplaySettings:
    # UI timings only. Model and temporal PAD thresholds live in their configs.
    true_confirmation_ms: int = 500
    max_observation_gap_ms: int = 500

    def __post_init__(self):
        if (type(self.true_confirmation_ms) is not int or self.true_confirmation_ms < 0
                or type(self.max_observation_gap_ms) is not int or self.max_observation_gap_ms <= 0):
            raise ValueError('Display confirmation must be nonnegative; gap must be positive')


@dataclass(frozen=True)
class DisplayLabel:
    label: str
    reason: str
    confirmed_label: str | None = None


class CrowdLabelPresentation:
    def __init__(self, settings=None):
        self.settings = settings or CrowdDisplaySettings()
        self._positive_since = {}
        self._confirmed = {}
        self._last_clock = self._last_frame = None

    def update(self, frame_id, timestamp_ms, tracks, identities, verdicts):
        ordered = (self._last_clock is None or
                   timestamp_ms > self._last_clock and frame_id > self._last_frame)
        if (not ordered or self._last_clock is not None and
                timestamp_ms-self._last_clock >= self.settings.max_observation_gap_ms):
            self._positive_since = {}
            self._confirmed = {}
        self._last_clock, self._last_frame = timestamp_ms, frame_id
        identity_map = {(i.track_id, i.continuity_epoch): i for i in identities}
        verdict_map = {(v.track_id, v.continuity_epoch): v for v in verdicts}
        result, history, confirmed = {}, {}, {}
        for track in tracks:
            key = track.track_id, track.continuity_epoch
            verdict, identity = verdict_map.get(key), identity_map.get(key)
            old_result = self._confirmed.get(key) if ordered and track.tracking_status == 'ACTIVE' else None
            if verdict is not None and verdict.label == 'SPOOF':
                confirmed[key] = 'SPOOF'
                result[key] = DisplayLabel('SPOOF', verdict.reason, 'SPOOF')
                continue
            if old_result == 'SPOOF':
                confirmed[key] = 'SPOOF'
                result[key] = DisplayLabel('FALSE', 'PREVIOUS_SPOOF_REQUIRES_NEW_TRACK_EVIDENCE', 'SPOOF')
                continue
            good = track.tracking_status == 'ACTIVE' and track.quality_status == 'GOOD' and not track.quality_reasons
            if (not ordered or not good or verdict is None or verdict.label != 'TRUE'
                    or identity is None or identity.identity == 'UNKNOWN'
                    or verdict.identity != identity.identity):
                reason = (verdict.reason if verdict is not None else 'NO_CURRENT_EVIDENCE')
                if ordered and good and verdict is not None and verdict.label == 'FALSE':
                    old_result = 'FALSE'
                if old_result is not None:
                    confirmed[key] = old_result
                result[key] = DisplayLabel('FALSE', reason, old_result)
                continue
            old = self._positive_since.get(key)
            since = old[1] if old is not None and old[0] == identity.identity else timestamp_ms
            history[key] = identity.identity, since
            ready = timestamp_ms-since >= self.settings.true_confirmation_ms
            old_result = 'TRUE' if ready else old_result
            if old_result is not None:
                confirmed[key] = old_result
            result[key] = DisplayLabel('TRUE' if ready else 'FALSE',
                                       verdict.reason if ready else 'DISPLAY_CONFIRMING_LIVE', old_result)
        self._positive_since = history
        self._confirmed = confirmed
        return result
