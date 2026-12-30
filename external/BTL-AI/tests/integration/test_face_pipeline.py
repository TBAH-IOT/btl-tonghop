"""Real CPU model on a composed assignment fixture, never a live-user claim."""

import unittest
from dataclasses import replace
from pathlib import Path
import tempfile

import cv2
import numpy as np

from src.config import DEFAULT_FACE_CONFIG, DEFAULT_AUTH_CONFIG, ROOT, load_config
from src.core.types import Frame
from src.vision.pipeline import FacePipeline


def composed_assignment_faces():
    original = cv2.imread(str(ROOT / "image.png"))
    if original is None:
        raise RuntimeError("Thiếu ảnh đề bài gốc cho fixture inference")
    face = cv2.resize(original[453:519, 78:143], (190, 190))
    image = np.full((480, 640, 3), 210, np.uint8)
    image[160:350, 45:235] = face
    image[160:350, 405:595] = face
    return image


class FacePipelineTests(unittest.TestCase):
    def test_stage_four_models_feed_policy_without_using_private_gallery(self):
        from src.auth.policy import AuthorizationPolicy

        with tempfile.TemporaryDirectory() as directory:
            config = load_config(DEFAULT_AUTH_CONFIG)
            config = replace(config, recognition=replace(config.recognition, database_path=Path(directory) / "missing-gallery.npz"))
            image = composed_assignment_faces()
            original = image.copy()
            analysis = FacePipeline(config).process(Frame(0, 1000, image))
            self.assertEqual(analysis.stage, 4)
            self.assertEqual(len(analysis.detections), 2)
            self.assertTrue(all(item.identity == "UNKNOWN" for item in analysis.identities))
            decisions = AuthorizationPolicy(config).evaluate(0, 1000, analysis, now_ms=1100)
            self.assertTrue(decisions)
            self.assertTrue(all(item.auth_status == "LOCKED" and not item.can_control for item in decisions))
            np.testing.assert_array_equal(image, original)

    def test_real_yunet_returns_both_faces_and_retains_ids_on_repeated_frame(self):
        pipeline = FacePipeline(load_config(DEFAULT_FACE_CONFIG))
        image = composed_assignment_faces()
        original = image.copy()
        first = pipeline.process(Frame(0, 1000, image))
        second = pipeline.process(Frame(1, 1033, image))
        self.assertEqual(len(first.detections), 2)
        self.assertEqual(len(second.detections), 2)
        self.assertEqual([t.track_id for t in first.tracks], [t.track_id for t in second.tracks])
        np.testing.assert_array_equal(image, original)

    def test_short_dropout_recovers_display_ids_with_new_continuity_epoch(self):
        pipeline = FacePipeline(load_config(DEFAULT_FACE_CONFIG))
        image = composed_assignment_faces()
        first = pipeline.process(Frame(0, 1000, image))
        blank = pipeline.process(Frame(1, 1033, np.zeros_like(image)))
        returned = pipeline.process(Frame(2, 1066, image))
        self.assertEqual(len(blank.detections), 0)
        self.assertTrue(all(t.tracking_status == "OCCLUDED" for t in blank.tracks))
        original_ids = {t.track_id for t in first.tracks}
        active_ids = {t.track_id for t in returned.tracks if t.tracking_status != "OCCLUDED"}
        self.assertEqual(original_ids, active_ids)
        self.assertTrue(all(t.continuity_epoch == 1 for t in blank.tracks))
        self.assertTrue(all(t.continuity_epoch == 1 and t.tracking_status == "REACQUIRED"
                            and t.quality_status == "UNCERTAIN" for t in returned.tracks))

    def test_pipeline_refuses_baseline_config(self):
        with self.assertRaises(ValueError):
            FacePipeline(load_config())
