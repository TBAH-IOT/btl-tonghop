"""PAD/challenge evidence belongs to an observed identity and continuity epoch."""

from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from src.config import DEFAULT_LIVENESS_CONFIG, load_config
from src.core.types import FaceTrack, Frame, PADResult, TrackIdentity
from src.vision.face_detector import VisionError
from src.vision.liveness import LivenessChecker
from src.vision.pipeline import FacePipeline
from tests.integration.test_identity_pipeline import detection


class LivenessPipelineTests(unittest.TestCase):
    def setUp(self):
        config = load_config(DEFAULT_LIVENESS_CONFIG)
        self.config = replace(config, pad=replace(config.pad, stable_frames=2))
        self.pad = Mock()
        self.pad.check.return_value = PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")
        self.challenge_factory = Mock(side_effect=self.make_challenge)
        self.checker = LivenessChecker(self.config, pad=self.pad, challenge_factory=self.challenge_factory)
        self.timestamp = 0

    @staticmethod
    def make_challenge(config):
        return SimpleNamespace(observe=lambda face, timestamp: SimpleNamespace(
            status="PASSED", prompt="", reason="TEST_CHALLENGE_PASSED",
            step_index=7, total_steps=7, valid_until_ms=timestamp + 1000))

    def evaluate(self, *, identity="member_001", epoch=0, tracking="ACTIVE", quality="GOOD", step_ms=100):
        self.timestamp += step_ms
        face = detection(quality=quality)
        track = FaceTrack(1, face.bbox, .99, quality, face.quality_reasons,
                          self.timestamp, tracking_status=tracking, continuity_epoch=epoch)
        member = TrackIdentity(1, epoch, identity, .9, "MATCHED", 5)
        frame = Frame(self.timestamp, self.timestamp, np.zeros((100, 200, 3), np.uint8))
        return self.checker.evaluate(frame, [face], [track], [member])[0]

    def test_pad_alone_does_not_pass_before_stability_and_active_challenge(self):
        self.assertEqual(self.evaluate().reason, "PAD_STABILIZING")
        self.challenge_factory.assert_not_called()
        passed = self.evaluate()
        self.assertEqual(passed.status, "LIVE")
        self.assertEqual(passed.challenge_status, "PASSED")
        self.assertEqual(passed.passive_status, "LIVE")

    def test_active_challenge_alone_cannot_override_uncertain_or_spoof_pad(self):
        for status, score in (("UNCERTAIN", .5), ("SPOOF", .1)):
            with self.subTest(status=status):
                self.pad.check.return_value = PADResult(status, score, "PAD_TEST")
                self.assertEqual(self.evaluate().status, status)
                self.challenge_factory.assert_not_called()

    def test_unknown_does_not_run_pad_or_keep_previous_match_evidence(self):
        self.evaluate()
        self.assertEqual(self.evaluate().status, "LIVE")
        self.pad.check.reset_mock()
        unknown = self.evaluate(identity="UNKNOWN")
        self.assertEqual(unknown.reason, "IDENTITY_NOT_CONFIRMED")
        self.pad.check.assert_not_called()
        self.assertEqual(self.evaluate().reason, "PAD_STABILIZING")

    def test_lost_quality_continuity_or_long_gap_requires_new_evidence(self):
        for options in ({"tracking": "OCCLUDED"}, {"quality": "UNCERTAIN"},
                        {"epoch": 1}, {"step_ms": 501}):
            with self.subTest(options=options):
                self.checker.reset()
                self.evaluate()
                self.assertEqual(self.evaluate().status, "LIVE")
                interrupted = self.evaluate(**options)
                self.assertNotEqual(interrupted.status, "LIVE")
                if options.get("epoch") or options.get("step_ms"):
                    self.assertEqual(interrupted.reason, "PAD_STABILIZING")
                else:
                    self.assertEqual(self.evaluate().reason, "PAD_STABILIZING")

    def test_spoof_revokes_a_previously_live_result_immediately(self):
        self.evaluate()
        self.assertEqual(self.evaluate().status, "LIVE")
        self.pad.check.return_value = PADResult("SPOOF", .01, "SPOOF_THRESHOLD_MET")
        self.assertEqual(self.evaluate().status, "SPOOF")
        self.pad.check.return_value = PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")
        self.assertEqual(self.evaluate().reason, "PAD_STABILIZING")

    def test_inference_error_cannot_preserve_prior_live_result(self):
        self.evaluate()
        self.assertEqual(self.evaluate().status, "LIVE")
        self.pad.check.side_effect = VisionError("PAD inference failed")
        with self.assertRaises(VisionError):
            self.evaluate()
        self.pad.check.side_effect = None
        self.assertEqual(self.evaluate().reason, "PAD_STABILIZING")

    def test_failed_challenge_has_cooldown_and_new_challenge(self):
        failed = SimpleNamespace(status="FAILED", prompt="", reason="STEP_TIMEOUT",
                                 step_index=0, total_steps=7, valid_until_ms=None)
        self.challenge_factory.side_effect = lambda config: SimpleNamespace(observe=lambda *args: failed)
        self.evaluate()
        self.assertEqual(self.evaluate().challenge_status, "FAILED")
        self.assertEqual(self.evaluate().challenge_status, "COOLDOWN")
        self.challenge_factory.assert_called_once()
        self.evaluate(step_ms=500)
        self.evaluate(step_ms=500)
        self.evaluate(step_ms=500)
        self.evaluate(step_ms=500)
        self.assertEqual(self.challenge_factory.call_count, 2)

    def failed_challenge(self):
        failed = SimpleNamespace(status="FAILED", prompt="", reason="STEP_TIMEOUT",
                                 step_index=0, total_steps=7, valid_until_ms=None)
        self.challenge_factory.side_effect = lambda config: SimpleNamespace(observe=lambda *args: failed)
        self.evaluate()
        self.assertEqual(self.evaluate().challenge_status, "FAILED")
        self.challenge_factory.assert_called_once()

    def test_unknown_cancels_evidence_without_bypassing_retry_deadline(self):
        self.failed_challenge()
        self.assertEqual(self.evaluate(identity="UNKNOWN").reason, "IDENTITY_NOT_CONFIRMED")
        for _ in range(3):
            self.assertEqual(self.evaluate().challenge_status, "COOLDOWN")
        self.challenge_factory.assert_called_once()

    def test_uncertain_pad_cancels_evidence_without_bypassing_retry_deadline(self):
        self.failed_challenge()
        self.pad.check.return_value = PADResult("UNCERTAIN", .5, "INCONCLUSIVE_SCORE")
        self.assertEqual(self.evaluate().status, "UNCERTAIN")
        self.pad.check.return_value = PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")
        for _ in range(3):
            self.assertEqual(self.evaluate().challenge_status, "COOLDOWN")
        self.challenge_factory.assert_called_once()

    def test_quality_interruption_and_reset_preserve_retry_deadline(self):
        self.failed_challenge()
        self.assertEqual(self.evaluate(quality="UNCERTAIN").reason, "LOW_QUALITY")
        self.checker.reset()
        self.assertEqual(self.evaluate().challenge_status, "COOLDOWN")
        self.assertEqual(self.evaluate().challenge_status, "COOLDOWN")
        self.challenge_factory.assert_called_once()
        # The deadline is based on the failed attempt, not the most recent
        # invalid frame/reset. At exactly the deadline it no longer blocks.
        while self.timestamp < 2200:
            result = self.evaluate(step_ms=min(500, 2200 - self.timestamp))
        self.assertEqual(result.challenge_status, "FAILED")
        self.assertEqual(self.challenge_factory.call_count, 2)

    def test_new_continuity_epoch_does_not_inherit_old_retry_deadline(self):
        self.failed_challenge()
        self.assertEqual(self.evaluate(epoch=1).reason, "PAD_STABILIZING")
        self.assertEqual(self.evaluate(epoch=1).challenge_status, "FAILED")
        self.assertEqual(self.challenge_factory.call_count, 2)

    def test_malformed_or_stale_passed_result_is_rejected(self):
        self.challenge_factory.side_effect = lambda config: SimpleNamespace(observe=lambda face, now: SimpleNamespace(
            status="PASSED", prompt="", reason="STALE", step_index=7, total_steps=7, valid_until_ms=now))
        self.evaluate()
        with self.assertRaises(VisionError):
            self.evaluate()
        self.assertEqual(self.evaluate().reason, "PAD_STABILIZING")

    def test_different_epoch_identity_record_cannot_be_used(self):
        face = detection()
        track = FaceTrack(1, face.bbox, .99, "GOOD", (), 100, continuity_epoch=1)
        old_identity = TrackIdentity(1, 0, "member_001", .99, "MATCHED", 5)
        result = self.checker.evaluate(Frame(0, 100, np.zeros((100, 200, 3), np.uint8)),
                                       [face], [track], [old_identity])[0]
        self.assertEqual(result.reason, "IDENTITY_NOT_CONFIRMED")
        self.pad.check.assert_not_called()

    def test_geometry_backend_error_clears_liveness_if_pipeline_is_reused(self):
        detector = Mock()
        detector.detect.return_value = [detection()]
        checker = Mock()
        checker.evaluate.return_value = ()
        with patch("src.vision.pipeline.FaceDetector", return_value=detector), \
             patch("src.vision.face_recognizer.SFaceEncoder"), \
             patch("src.vision.face_recognizer.load_gallery", return_value={}), \
             patch("src.vision.liveness.LivenessChecker", return_value=checker):
            pipeline = FacePipeline(self.config)
            frame = Frame(0, 100, np.zeros((100, 200, 3), np.uint8))
            pipeline.process(frame)
            detector.detect.side_effect = VisionError("detector failed")
            with self.assertRaises(VisionError):
                pipeline.process(frame)
            checker.reset.assert_called_once()


if __name__ == "__main__":
    unittest.main()
