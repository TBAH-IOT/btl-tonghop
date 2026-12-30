"""EXAMPLE_ONLY public illustration: real adapter wiring, never trial accuracy."""

from dataclasses import replace
import unittest

import numpy as np

from evaluation.pad_runner import run_trial
from src.config import DEFAULT_LIVENESS_CONFIG, ROOT, load_config
from src.core.types import Frame
from src.vision.face_detector import FaceDetector
from src.vision.passive_pad import PassivePAD
from tests.integration.test_face_pipeline import composed_assignment_faces


@unittest.skipUnless((ROOT / "models/public_models/MiniFASNetV2.onnx").is_file(), "Optional PAD model missing")
class PADEvaluationIntegrationTests(unittest.TestCase):
    def test_unregistered_public_fixture_uses_actual_pad_score_without_camera(self):
        config = replace(load_config(DEFAULT_LIVENESS_CONFIG), warmup_frames=0)
        image = composed_assignment_faces()
        image[:, 320:] = 210
        detector = FaceDetector(config.face_detector)
        faces = detector.detect(image)
        self.assertEqual(len(faces), 1)
        pad = PassivePAD(config.pad)
        expected = pad.check(image, faces[0])
        self.assertIsNotNone(expected.live_score)
        current = [0.0]

        class Source:
            closed = False

            def open(self):
                pass

            def read(self):
                current[0] += 1
                return Frame(int(current[0]), int(current[0] * 1000), image.copy())

            def close(self):
                self.closed = True

        source = Source()
        spec = dict(run_id="EXAMPLE_ONLY", trial_id="T01_P01_001", person_id="P01",
                    ground_truth="LIVE", attack_type="NONE", lighting="EXAMPLE_ONLY",
                    distance_cm=60, angle_deg=0, display_device="NONE", source_id="EXAMPLE_ONLY",
                    phase="pilot", duration_seconds=5, repeat_of="", notes="EXAMPLE_ONLY; illustration, not LIVE ground truth")
        trial, frames = run_trial(config, spec, detector=detector, pad=pad, source=source,
                                  clock=lambda: current[0], display_factory=None, countdown_seconds=0)
        self.assertTrue(source.closed)
        self.assertEqual(len(frames), 5)
        self.assertTrue(all(abs(row["pad_score"] - expected.live_score) < 1e-10 for row in frames))
        expected_label = "UNKNOWN" if expected.status == "UNCERTAIN" else expected.status
        self.assertEqual(trial["final_decision"], expected_label)
        self.assertIn("EXAMPLE_ONLY", trial["notes"])
        np.testing.assert_array_equal(image[:, 320:], np.full((480, 320, 3), 210, np.uint8))
