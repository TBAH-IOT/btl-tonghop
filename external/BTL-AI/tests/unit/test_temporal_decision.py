"""EXAMPLE_ONLY sequences verify policy safety, never presentation accuracy."""

from dataclasses import replace
import itertools
import unittest

from src.vision.temporal_decision import TemporalConfig, TemporalDecision


def evidence(engine, timestamp, label, *, quality=None, face_count=None, track=(1, 0)):
    scored = label in ("LIVE", "SPOOF", "GRAY")
    score = {"LIVE": .97, "SPOOF": .05, "GRAY": .5}.get(label)
    if label == "GRAY":
        label = "UNKNOWN"
    return engine.update(timestamp, label, score=score,
                         face_count=(0 if label == "NO_FACE" else 1) if face_count is None else face_count,
                         track_key=track, quality_good=scored if quality is None else quality,
                         reason="EXAMPLE_ONLY")


class TemporalDecisionTests(unittest.TestCase):
    def test_live_requires_both_current_quality_and_elapsed_stability(self):
        engine = TemporalDecision()
        self.assertEqual(evidence(engine, 0, "LIVE").status, "UNKNOWN")
        self.assertEqual(evidence(engine, 50, "LIVE").status, "UNKNOWN")
        self.assertEqual(evidence(engine, 100, "LIVE").status, "UNKNOWN")
        self.assertEqual(evidence(engine, 250, "LIVE").status, "LIVE")
        self.assertTrue(engine.finish().ever_accepted_live)

    def test_short_quality_skip_never_retains_live(self):
        engine = TemporalDecision()
        for ts in (0, 125, 250):
            evidence(engine, ts, "LIVE")
        result = evidence(engine, 300, "UNKNOWN")
        self.assertEqual(result.status, "UNKNOWN")
        self.assertFalse(result.current_live_allowed)
        self.assertTrue(result.ever_accepted_live)
        self.assertEqual(evidence(engine, 400, "LIVE").status, "UNKNOWN")

    def test_gray_zone_is_preserved_instead_of_majority_live(self):
        engine = TemporalDecision()
        for ts in range(0, 500, 50):
            evidence(engine, ts, "LIVE")
        result = evidence(engine, 500, "GRAY")
        self.assertEqual(result.status, "UNKNOWN")
        self.assertFalse(result.current_live_allowed)

    def test_quality_gated_gray_history_does_not_require_consecutive_live(self):
        cfg=replace(TemporalConfig(),keep_scored_gray=True)
        engine=TemporalDecision(cfg)
        for ts,label in ((0,"LIVE"),(60,"GRAY"),(125,"LIVE"),(190,"GRAY"),(250,"LIVE")):
            result=evidence(engine,ts,label)
        self.assertEqual(result.status,"LIVE")
        self.assertEqual(evidence(engine,300,"GRAY").status,"UNKNOWN")
        self.assertEqual(evidence(engine,350,"UNKNOWN").status,"UNKNOWN")
        self.assertEqual(evidence(engine,400,"LIVE").status,"UNKNOWN")

    def test_trial_negative_latch_reduces_tail_skip_without_fabricating_live(self):
        engine=TemporalDecision(replace(TemporalConfig(),final_negative_latch=True))
        for ts in (0,125,250):
            evidence(engine,ts,"SPOOF")
        for ts in (400,600,800,1000):
            evidence(engine,ts,"UNKNOWN")
        self.assertEqual(engine.finish(timestamp_ms=1001).status,"SPOOF")
        self.assertFalse(engine.finish().ever_accepted_live)
        self.assertEqual(evidence(engine,1100,"NO_FACE").status,"NO_FACE")
        self.assertEqual(engine.finish().status,"NO_FACE")

    def test_latch_never_summarizes_another_subject_or_expired_observation(self):
        for change in ("track","gap","error","conflict","expiry"):
            engine=TemporalDecision(replace(TemporalConfig(),final_negative_latch=True))
            for ts in (0,125,250):
                evidence(engine,ts,"SPOOF")
            if change=="track":
                evidence(engine,400,"UNKNOWN",track=(2,0))
            elif change=="gap":
                evidence(engine,800,"UNKNOWN")
            elif change=="error":
                engine.finish(error=True)
            elif change=="conflict":
                evidence(engine,400,"LIVE")
            result=engine.finish(timestamp_ms=750 if change=="expiry" else None)
            self.assertNotIn(result.status,("LIVE","SPOOF"))

    def test_any_spoof_veto_survives_live_majority_and_track_changes(self):
        engine = TemporalDecision()
        evidence(engine, 0, "SPOOF")
        for ts in range(100, 2200, 100):
            result = evidence(engine, ts, "LIVE", track=(2, 1))
            self.assertNotEqual(result.status, "LIVE")
            self.assertTrue(result.spoof_veto)
        self.assertFalse(result.ever_accepted_live)

    def test_conflicting_live_and_spoof_stays_unknown_not_false_spoof(self):
        engine = TemporalDecision()
        evidence(engine, 0, "LIVE")
        for ts in (50, 150, 250, 350, 450):
            result = evidence(engine, ts, "SPOOF")
        self.assertEqual(result.status, "UNKNOWN")
        self.assertEqual(result.reason, "CONFLICTING_PAD_EVIDENCE")

    def test_later_negative_cannot_erase_an_earlier_acceptance(self):
        engine = TemporalDecision()
        for ts in (0, 125, 250):
            evidence(engine, ts, "LIVE")
        result = evidence(engine, 350, "SPOOF")
        self.assertEqual(result.status, "UNKNOWN")
        self.assertTrue(result.ever_accepted_live)

    def test_negative_only_hold_is_one_factor_and_bounded(self):
        held = TemporalDecision()
        fresh = TemporalDecision(replace(TemporalConfig(), hold_spoof=False))
        for engine in (held, fresh):
            for ts in (0, 125, 250):
                self.assertEqual(evidence(engine, ts, "SPOOF").ever_accepted_live, False)
        self.assertEqual(evidence(held, 400, "UNKNOWN").status, "SPOOF")
        self.assertEqual(evidence(fresh, 400, "UNKNOWN").status, "UNKNOWN")
        self.assertEqual(evidence(held, 750, "UNKNOWN").status, "UNKNOWN")

    def test_no_face_resets_hold_and_positive_stability(self):
        for label in ("LIVE", "SPOOF"):
            engine = TemporalDecision()
            for ts in (0, 125, 250):
                evidence(engine, ts, label)
            self.assertEqual(evidence(engine, 300, "NO_FACE").status, "NO_FACE")
            self.assertEqual(evidence(engine, 350, "UNKNOWN").status, "UNKNOWN")
            self.assertEqual(evidence(engine, 400, label).status, "UNKNOWN")

    def test_gap_and_epoch_change_require_new_stability(self):
        for timestamp, track in ((800, (1, 0)), (300, (1, 1)), (300, (2, 0))):
            engine = TemporalDecision()
            for ts in (0, 125, 250):
                evidence(engine, ts, "LIVE")
            self.assertEqual(evidence(engine, timestamp, "LIVE", track=track).status, "UNKNOWN")

    def test_finish_rechecks_expiry(self):
        engine = TemporalDecision()
        for ts in (0, 125, 250):
            evidence(engine, ts, "LIVE")
        self.assertEqual(engine.finish(timestamp_ms=749).status, "LIVE")
        self.assertEqual(engine.finish(timestamp_ms=750).status, "UNKNOWN")
        self.assertTrue(engine.finish().ever_accepted_live)

    def test_multi_face_is_sticky_and_reset_is_explicit(self):
        engine = TemporalDecision()
        result = evidence(engine, 0, "UNKNOWN", face_count=2)
        self.assertEqual(result.reason, "MULTI_FACE_CONTAMINATION")
        for ts in (100, 225, 350):
            self.assertEqual(evidence(engine, ts, "LIVE").status, "UNKNOWN")
        engine.reset()
        for ts in (0, 125, 250):
            result = evidence(engine, ts, "LIVE")
        self.assertEqual(result.status, "LIVE")

    def test_error_remains_error_and_retains_previous_live(self):
        engine = TemporalDecision()
        for ts in (0, 125, 250):
            evidence(engine, ts, "LIVE")
        result = engine.finish(error=True)
        self.assertEqual(result.status, "ERROR")
        self.assertTrue(result.ever_accepted_live)
        self.assertEqual(evidence(engine, 500, "LIVE").status, "ERROR")

    def test_malformed_or_unsafely_qualified_evidence_fails_closed(self):
        for args in (
            dict(timestamp_ms=0,label="LIVE",score=.97),
            dict(timestamp_ms=0,label="LIVE",score=.97,quality_good=False),
            dict(timestamp_ms=0,label="LIVE",score=.97,quality_good=True,face_count=2),
            dict(timestamp_ms=0,label="LIVE",score=.5,quality_good=True),
            dict(timestamp_ms=0,label="LIVE",score=None,quality_good=True),
            dict(timestamp_ms=0,label="UNKNOWN",score=float('nan'),quality_good=True),
            dict(timestamp_ms=0,label="UNKNOWN",score=True,quality_good=True),
            dict(timestamp_ms=True,label="UNKNOWN"),
            dict(timestamp_ms=0,label="NO_FACE",face_count=1),
            dict(timestamp_ms=0,label="UNKNOWN",track_key=(1,-1)),
        ):
            engine = TemporalDecision()
            with self.subTest(args=args), self.assertRaises(ValueError):
                engine.update(**args)
            self.assertEqual(engine.finish().status, "ERROR")

    def test_rollback_duplicate_and_invalid_finish_fail_closed(self):
        for timestamp in (0, -1):
            engine = TemporalDecision()
            evidence(engine, 0, "LIVE")
            with self.assertRaises(ValueError):
                evidence(engine, timestamp, "LIVE")
            self.assertEqual(engine.finish().status, "ERROR")
        engine = TemporalDecision()
        evidence(engine, 100, "LIVE")
        with self.assertRaises(ValueError):
            engine.finish(timestamp_ms=50)
        self.assertEqual(engine.finish().status, "ERROR")

    def test_unknown_no_face_error_cannot_create_sticky_live(self):
        for label in ("UNKNOWN", "NO_FACE", "ERROR"):
            engine = TemporalDecision()
            for ts in (0, 125, 250, 400):
                result = evidence(engine, ts, label)
                self.assertFalse(result.ever_accepted_live)
                self.assertFalse(result.current_live_allowed)

    def test_every_accepted_prefix_is_subset_of_raw_live_prefixes(self):
        # Exhaustive small sequences cover ordering; no source/GT labels enter it.
        for sequence in itertools.product(("LIVE", "SPOOF", "GRAY", "UNKNOWN", "NO_FACE"), repeat=5):
            engine = TemporalDecision()
            raw_accepted = False
            for index,label in enumerate(sequence):
                raw_accepted |= label == "LIVE"
                result = evidence(engine, index*125, label)
                if result.current_live_allowed:
                    self.assertEqual(label, "LIVE")
                self.assertFalse(result.ever_accepted_live and not raw_accepted)

    def test_invalid_configuration_rejected(self):
        for changes in (dict(min_live_frames=0),dict(window_ms=1),dict(max_gap_ms=0),
                        dict(hold_spoof=1),dict(spoof_hold_ms=501),dict(min_live_ms=-1)):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                TemporalConfig(**changes)

    def test_untrusted_observation_clears_latches_but_preserves_spoof_danger(self):
        engine = TemporalDecision(TemporalConfig(final_negative_latch=True))
        for timestamp in (0, 125, 250):
            evidence(engine, timestamp, 'SPOOF')
        evidence(engine, 300, 'UNKNOWN')
        result = engine.invalidate_current('TRACK_REACQUIRED', spoof_evidence=True)
        self.assertEqual(result.status, 'UNKNOWN')
        self.assertTrue(result.spoof_veto)
        self.assertEqual(engine.finish(301).status, 'UNKNOWN')
        for timestamp in (400, 525, 650):
            self.assertFalse(evidence(engine, timestamp, 'LIVE').current_live_allowed)
        self.assertFalse(engine.finish().ever_accepted_live)

    def test_untrusted_boundary_does_not_erase_previous_acceptance(self):
        engine = TemporalDecision()
        for timestamp in (0, 125, 250):
            evidence(engine, timestamp, 'LIVE')
        evidence(engine, 300, 'UNKNOWN')
        self.assertTrue(engine.invalidate_current('STALE_FRAME').ever_accepted_live)
        self.assertEqual(engine.finish().status, 'UNKNOWN')
        with self.assertRaises(ValueError):
            engine.invalidate_current('', spoof_evidence=True)
        self.assertEqual(engine.finish().status, 'ERROR')

    def test_finish_clock_cannot_rewind_or_revive_expired_live(self):
        for action in ('finish', 'update'):
            engine = TemporalDecision()
            for timestamp in (0, 125, 250):
                evidence(engine, timestamp, 'LIVE')
            self.assertEqual(engine.finish(800).status, 'UNKNOWN')
            with self.assertRaises(ValueError):
                if action == 'finish':
                    engine.finish(300)
                else:
                    evidence(engine, 300, 'LIVE')
            self.assertEqual(engine.finish().status, 'ERROR')

    def test_finish_without_clock_does_not_revive_expired_negative_latch(self):
        engine = TemporalDecision(TemporalConfig(final_negative_latch=True))
        for timestamp in (0, 125, 250):
            evidence(engine, timestamp, 'SPOOF')
        self.assertEqual(engine.finish(800).status, 'UNKNOWN')
        self.assertEqual(engine.finish().status, 'UNKNOWN')

    def test_invalid_finish_error_argument_fails_closed(self):
        engine = TemporalDecision()
        for timestamp in (0, 125, 250):
            evidence(engine, timestamp, 'LIVE')
        with self.assertRaises(ValueError):
            engine.finish(error='invalid')
        self.assertEqual(engine.finish().status, 'ERROR')

    def test_observation_at_expiry_requires_fresh_stability(self):
        for explicitly_finished in (True, False):
            engine = TemporalDecision()
            for timestamp in (0, 125, 250):
                evidence(engine, timestamp, 'LIVE')
            if explicitly_finished:
                engine.finish(750)
            self.assertEqual(evidence(engine, 750, 'LIVE').status, 'UNKNOWN')


if __name__ == "__main__":
    unittest.main()
