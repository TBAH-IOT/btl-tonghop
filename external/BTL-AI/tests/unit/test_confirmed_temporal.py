"""EXAMPLE_ONLY sequences expose acceptance risk; no real attack metrics."""

from dataclasses import replace
import itertools
import unittest

from src.vision.confirmed_temporal import ConfirmedTemporalDecision
from src.vision.temporal_decision import TemporalConfig, TemporalDecision
from tests.unit.test_temporal_decision import evidence


class ConfirmedTemporalTests(unittest.TestCase):
    def test_isolated_negative_is_pending_not_confirmed_or_accepted(self):
        engine = ConfirmedTemporalDecision()
        first = evidence(engine, 0, 'SPOOF')
        self.assertFalse(first.spoof_veto)
        self.assertEqual(first.status, 'UNKNOWN')
        for ts in (100,225,350,475):
            result = evidence(engine, ts, 'LIVE')
        self.assertEqual(result.reason, 'UNRESOLVED_NEGATIVE_EVIDENCE')
        self.assertFalse(result.ever_accepted_live)
        self.assertIsNone(engine.diagnostics()['first_confirmed_ms'])

    def test_risk_probe_exposes_new_acceptance_after_isolated_negative(self):
        old, probe = TemporalDecision(), ConfirmedTemporalDecision(allow_pending_live=True)
        for engine in (old, probe):
            evidence(engine, 0, 'SPOOF')
            for ts in (100,225,350):
                evidence(engine, ts, 'LIVE')
        self.assertFalse(old.finish().ever_accepted_live)
        self.assertTrue(probe.finish().ever_accepted_live)
        self.assertTrue(probe.diagnostics()['probe_only'])

    def test_frame_count_without_duration_cannot_confirm_spoof(self):
        engine = ConfirmedTemporalDecision()
        for ts in (0,50,100,150):
            self.assertFalse(evidence(engine, ts, 'SPOOF').spoof_veto)
        self.assertTrue(evidence(engine, 250, 'SPOOF').spoof_veto)
        self.assertEqual(engine.diagnostics()['first_confirmed_ms'], 250)

    def test_confirmed_negative_is_never_outvoted_even_by_probe(self):
        for probe in (False, True):
            engine = ConfirmedTemporalDecision(allow_pending_live=probe)
            for ts in (0,125,250):
                result = evidence(engine, ts, 'SPOOF')
            self.assertEqual(result.status, 'SPOOF')
            for ts in range(350,2000,125):
                self.assertEqual(evidence(engine, ts, 'LIVE').status, 'UNKNOWN')
            self.assertFalse(engine.finish().ever_accepted_live)

    def test_late_confirmed_negative_preserves_probe_acceptance(self):
        engine = ConfirmedTemporalDecision(allow_pending_live=True)
        evidence(engine, 0, 'SPOOF')
        for ts in (100,225,350):
            evidence(engine, ts, 'LIVE')
        for ts in (450,575,700):
            result = evidence(engine, ts, 'SPOOF')
        self.assertEqual(result.status, 'UNKNOWN')
        self.assertTrue(result.spoof_veto)
        self.assertTrue(result.ever_accepted_live)

    def test_gray_quality_skip_gap_and_epoch_reset_confirmation(self):
        for label, ts, track in (('GRAY',200,(1,0)),('UNKNOWN',200,(1,0)),
                                 ('NO_FACE',200,(1,0)),('SPOOF',625,(1,0)),('SPOOF',250,(1,1))):
            engine = ConfirmedTemporalDecision()
            evidence(engine,0,'SPOOF')
            evidence(engine,125,'SPOOF')
            result = evidence(engine,ts,label,track=track)
            self.assertFalse(result.spoof_veto)
            self.assertIsNone(engine.diagnostics()['first_confirmed_ms'])

    def test_no_frame_quality_skip_or_gray_can_create_live(self):
        for probe in (False, True):
            engine = ConfirmedTemporalDecision(allow_pending_live=probe)
            for ts,label in enumerate(('GRAY','UNKNOWN','NO_FACE','GRAY')):
                self.assertFalse(evidence(engine,ts*125,label).ever_accepted_live)

    def test_current_live_still_needs_duration_and_expires(self):
        engine = ConfirmedTemporalDecision()
        self.assertEqual(evidence(engine,0,'LIVE').status,'UNKNOWN')
        self.assertEqual(evidence(engine,125,'LIVE').status,'UNKNOWN')
        self.assertEqual(evidence(engine,250,'LIVE').status,'LIVE')
        self.assertEqual(engine.finish(750).status,'UNKNOWN')

    def test_pending_negative_does_not_disappear_on_track_change_or_gap(self):
        engine = ConfirmedTemporalDecision()
        evidence(engine,0,'SPOOF')
        for ts in (1000,1125,1250):
            self.assertFalse(evidence(engine,ts,'LIVE',track=(2,1)).current_live_allowed)

    def test_untrusted_spoof_remains_veto_only_in_both_modes(self):
        for probe in (False, True):
            engine = ConfirmedTemporalDecision(allow_pending_live=probe)
            evidence(engine,0,'UNKNOWN')
            result=engine.invalidate_current('STALE_FRAME',spoof_evidence=True)
            self.assertEqual(result.status,'UNKNOWN')
            self.assertTrue(result.spoof_veto)
            self.assertEqual(engine.diagnostics()['veto_source'],'UNTRUSTED_SPOOF_BOUNDARY')
            self.assertIsNone(engine.diagnostics()['first_confirmed_ms'])

    def test_error_multiface_and_reset_keep_their_existing_semantics(self):
        engine=ConfirmedTemporalDecision()
        evidence(engine,0,'SPOOF')
        self.assertEqual(engine.finish(error=True).status,'ERROR')
        engine.reset()
        self.assertFalse(engine.diagnostics()['unresolved_negative'])
        evidence(engine,0,'UNKNOWN',face_count=2)
        for ts in (100,225,350):
            self.assertEqual(evidence(engine,ts,'LIVE').status,'UNKNOWN')

    def test_safe_acceptance_equals_legacy_for_every_short_prefix(self):
        # Every pending negative blocks LIVE; a confirmed one cannot be ignored.
        for sequence in itertools.product(('LIVE','SPOOF','GRAY','UNKNOWN','NO_FACE'),repeat=5):
            old=TemporalDecision(TemporalConfig(keep_scored_gray=True))
            safe=ConfirmedTemporalDecision(TemporalConfig(keep_scored_gray=True))
            for i,label in enumerate(sequence):
                first=evidence(old,i*125,label)
                second=evidence(safe,i*125,label)
                self.assertEqual(first.current_live_allowed,second.current_live_allowed)
                self.assertEqual(first.ever_accepted_live,second.ever_accepted_live)

    def test_invalid_probe_switch_rejected(self):
        with self.assertRaises(ValueError):
            ConfirmedTemporalDecision(allow_pending_live='true')


if __name__=='__main__':
    unittest.main()
