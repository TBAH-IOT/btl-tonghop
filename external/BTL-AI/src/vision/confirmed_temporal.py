"""Offline confirmation experiments; never selected by the live runner.

Confirmation separates an isolated negative from sustained evidence. It cannot
prove that an isolated negative is harmless. The safe default keeps unresolved
negative evidence UNKNOWN until an explicit new trial. The opt-in probe ignores
that restriction ONLY to measure the risk of loosening the old policy offline.
"""

from collections import deque

from src.vision.temporal_decision import TemporalConfig, TemporalDecision


class ConfirmedTemporalDecision(TemporalDecision):
    def __init__(self, config=TemporalConfig(), *, allow_pending_live=False,
                 live_threshold=.9, spoof_threshold=.2):
        if type(allow_pending_live) is not bool:
            raise ValueError('allow_pending_live must be boolean')
        self.allow_pending_live = allow_pending_live
        super().__init__(config, live_threshold=live_threshold, spoof_threshold=spoof_threshold)

    def reset(self):
        super().reset()
        self._confirmation = deque()
        self._unresolved_negative = False
        self._first_negative_ms = None
        self._first_confirmed_ms = None
        self._veto_source = None

    def _clear_stability(self):
        super()._clear_stability()
        self._confirmation.clear()

    def _record_frame_evidence(self, timestamp_ms, label):
        if label == 'LIVE':
            self._raw_live_seen = True
        if label != 'SPOOF':
            self._confirmation.clear()
            return
        self._unresolved_negative = True
        if self._first_negative_ms is None:
            self._first_negative_ms = timestamp_ms
        self._confirmation.append(timestamp_ms)
        while self._confirmation and timestamp_ms - self._confirmation[0] > self.config.window_ms:
            self._confirmation.popleft()
        confirmed = (len(self._confirmation) >= self.config.min_spoof_frames and
                     timestamp_ms - self._confirmation[0] >= self.config.min_spoof_ms)
        if confirmed:
            self._spoof_veto = True
            if self._first_confirmed_ms is None:
                self._first_confirmed_ms = timestamp_ms
                self._veto_source = 'SUSTAINED_CURRENT_SPOOF'

    def _publish(self, status, reason, until=None):
        if status == 'LIVE' and self._unresolved_negative and not self.allow_pending_live:
            # Do this BEFORE the base sticky flag is updated. No temporary LIVE
            # or acceptance is manufactured and hidden by a subsequent UNKNOWN.
            status, reason, until = 'UNKNOWN', 'UNRESOLVED_NEGATIVE_EVIDENCE', None
        return super()._publish(status, reason, until)

    def invalidate_current(self, reason, *, spoof_evidence=False):
        if spoof_evidence is True:
            self._unresolved_negative = True
            if self._first_negative_ms is None:
                self._first_negative_ms = self._last_ms
            self._veto_source = 'UNTRUSTED_SPOOF_BOUNDARY'
        # Stale/ambiguous raw negative evidence remains conservative veto-only.
        # Confirming trusted frames must not weaken this existing boundary.
        return super().invalidate_current(reason, spoof_evidence=spoof_evidence)

    def diagnostics(self):
        return dict(unresolved_negative=self._unresolved_negative,
                    first_negative_ms=self._first_negative_ms,
                    first_confirmed_ms=self._first_confirmed_ms,
                    veto_source=self._veto_source,
                    confirmation_frames=len(self._confirmation),
                    probe_only=self.allow_pending_live)
