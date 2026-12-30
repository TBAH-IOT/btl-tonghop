"""Real-model baseline equivalence on public fixture pixels, not PAD accuracy."""

import unittest

import numpy as np

from src.config import DEFAULT_LIVENESS_CONFIG, ROOT, load_config
from src.vision.adaptive_quality import AdaptiveQuality
from src.vision.face_detector import FaceDetector
from src.vision.passive_pad import PassivePAD
from tests.integration.test_face_pipeline import composed_assignment_faces


_MODELS = (ROOT / "models/public_models/face_detection_yunet_2023mar.onnx",
           ROOT / "models/public_models/MiniFASNetV2.onnx")


@unittest.skipUnless(all(path.is_file() for path in _MODELS), "Optional pinned CPU models are not installed")
class AdaptiveQualityIntegrationTests(unittest.TestCase):
    def test_disabled_adapter_matches_real_detector_and_pad_without_mutating_pixels(self):
        config = load_config(DEFAULT_LIVENESS_CONFIG)
        image = composed_assignment_faces()
        before = image.copy()
        detector, pad = FaceDetector(config.face_detector), PassivePAD(config.pad)
        direct_detections = detector.detect(image)
        direct_results = [pad.check(image, face) for face in direct_detections]
        adapter = AdaptiveQuality(config, detector=detector, pad=pad)
        wrapped_detections = adapter.detect(image)
        self.assertEqual(wrapped_detections, direct_detections)
        self.assertEqual(len(wrapped_detections), 2)
        wrapped_results = [adapter.check(image, face) for face in wrapped_detections]
        for direct, wrapped in zip(direct_results, wrapped_results):
            self.assertEqual(direct.status, wrapped.status)
            self.assertEqual(direct.reason, wrapped.reason)
            self.assertAlmostEqual(direct.live_score, wrapped.live_score, places=7)
        self.assertEqual(adapter.diagnostics()["detection"]["retries"], [])
        self.assertTrue(all(item["effective_crop_xyxy"] is not None
                            for item in adapter.diagnostics()["detection"]["faces"]))
        np.testing.assert_array_equal(image, before)


if __name__ == "__main__":
    unittest.main()
