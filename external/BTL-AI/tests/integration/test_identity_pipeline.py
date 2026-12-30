"""Open-set identity is per-track and never becomes control permission."""

from dataclasses import replace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from src.config import DEFAULT_MEMBER_CONFIG, load_config
from src.core.types import FaceDetection, Frame
from src.vision.face_detector import VisionError
from src.vision.pipeline import FacePipeline


def detection(x=10, quality="GOOD"):
    return FaceDetection((x, 20., x + 40., 70.), .99,
                         ((x + 10., 35.), (x + 30., 35.), (x + 20., 45.),
                          (x + 12., 55.), (x + 28., 55.)),
                         quality_status=quality, quality_reasons=() if quality == "GOOD" else ("BLUR",))


class IdentityPipelineTests(unittest.TestCase):
    def setUp(self):
        config = load_config(DEFAULT_MEMBER_CONFIG)
        self.config = replace(config, recognition=replace(config.recognition, stable_frames=3))
        self.encoder = Mock()
        self.encoder.encode.return_value = np.eye(128, dtype=np.float32)[0]
        self.detector = Mock()
        self.detector.detect.return_value = [detection()]
        self.gallery = {"member_001": np.eye(128, dtype=np.float32)[:1]}
        self.patches = [
            patch("src.vision.pipeline.FaceDetector", return_value=self.detector),
            patch("src.vision.face_recognizer.SFaceEncoder", return_value=self.encoder),
            patch("src.vision.face_recognizer.load_gallery", return_value=self.gallery),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.pipeline = FacePipeline(self.config)
        self.number = 0

    def process(self, detections=None):
        if detections is not None:
            self.detector.detect.return_value = detections
        self.number += 1
        return self.pipeline.process(Frame(self.number, self.number * 33, np.zeros((100, 200, 3), np.uint8)))

    def test_match_requires_consecutive_frames(self):
        self.assertEqual(self.process().identities[0].reason, "STABILIZING")
        self.assertEqual(self.process().identities[0].identity, "UNKNOWN")
        self.assertEqual(self.process().identities[0].identity, "member_001")

    def test_unknown_replaces_a_member_on_the_same_geometric_track_immediately(self):
        for _ in range(3):
            member = self.process()
        self.encoder.encode.return_value = np.eye(128, dtype=np.float32)[1]
        unknown = self.process()
        self.assertEqual(member.tracks[0].track_id, unknown.tracks[0].track_id)
        self.assertEqual(unknown.identities[0].identity, "UNKNOWN")
        self.assertEqual(unknown.identities[0].stable_frames, 0)

    def test_recovery_changes_epoch_and_cannot_reuse_old_identity(self):
        for _ in range(3):
            matched = self.process()
        missing = self.process([])
        self.assertEqual(missing.identities[0].identity, "UNKNOWN")
        recovered = self.process([detection()])
        self.assertEqual(recovered.tracks[0].track_id, matched.tracks[0].track_id)
        self.assertGreater(recovered.identities[0].continuity_epoch, matched.identities[0].continuity_epoch)
        self.assertEqual(recovered.identities[0].identity, "UNKNOWN")
        self.assertEqual(self.process().identities[0].stable_frames, 1)
        self.assertEqual(self.process().identities[0].identity, "UNKNOWN")
        self.assertEqual(self.process().identities[0].identity, "member_001")

    def test_low_quality_resets_confirmation(self):
        self.process()
        self.process()
        poor = self.process([detection(quality="UNCERTAIN")])
        self.assertEqual(poor.identities[0].reason, "LOW_QUALITY")
        self.assertEqual(self.process([detection()]).identities[0].stable_frames, 1)

    def test_two_faces_have_independent_identity_results(self):
        self.encoder.encode.side_effect = lambda image, face: np.eye(128, dtype=np.float32)[0 if face.bbox[0] == 10 else 1]
        for _ in range(3):
            result = self.process([detection(100), detection(10)])
        matches = {t.bbox[0]: next(i.identity for i in result.identities if i.track_id == t.track_id)
                   for t in result.tracks}
        self.assertEqual(matches, {10.: "member_001", 100.: "UNKNOWN"})

    def test_missing_gallery_has_no_match_and_does_not_encode(self):
        self.pipeline.gallery = {}
        result = self.process()
        self.assertEqual(result.identities[0].reason, "NOT_ENROLLED")
        self.encoder.encode.assert_not_called()

    def assert_error_resets_confirmation(self, failing_backend):
        self.process()
        self.assertEqual(self.process().identities[0].stable_frames, 2)
        with failing_backend:
            with self.assertRaises(VisionError):
                self.process()
        resumed = self.process().identities[0]
        self.assertEqual(resumed.identity, "UNKNOWN")
        self.assertEqual(resumed.reason, "STABILIZING")
        self.assertEqual(resumed.stable_frames, 1)

    def test_detector_error_resets_confirmation_if_pipeline_is_reused(self):
        self.assert_error_resets_confirmation(
            patch.object(self.detector, "detect", side_effect=VisionError("detector failed")))

    def test_encoder_error_resets_confirmation_if_pipeline_is_reused(self):
        self.assert_error_resets_confirmation(
            patch.object(self.encoder, "encode", side_effect=VisionError("encoder failed")))

    def test_matching_error_resets_confirmation_if_pipeline_is_reused(self):
        self.assert_error_resets_confirmation(
            patch("src.vision.face_recognizer.match_embedding", side_effect=VisionError("matcher failed")))
