"""Real CPU PAD wiring on public assignment imagery, without liveness labels.

The duplicated illustration is an inference fixture, not bona fide/attack ground
truth. This test establishes no PAD accuracy, anti-spoofing, or authorization.
No camera, embedding, private gallery, or saved image is involved.
"""

import math
import unittest

import numpy as np

from src.config import DEFAULT_LIVENESS_CONFIG, ROOT, load_config
from src.vision.face_detector import FaceDetector
from src.vision.passive_pad import PassivePAD
from tests.integration.test_face_pipeline import composed_assignment_faces


_PAD_MODEL = ROOT / "models/public_models/MiniFASNetV2.onnx"


@unittest.skipUnless(_PAD_MODEL.is_file(), "Optional pinned MiniFASNet binary is not installed")
class PADModelTests(unittest.TestCase):
    def test_real_detector_and_pad_score_all_good_faces_without_mutating_image(self):
        config = load_config(DEFAULT_LIVENESS_CONFIG)
        image = composed_assignment_faces()
        original = image.copy()
        detections = FaceDetector(config.face_detector).detect(image)
        self.assertEqual(len(detections), 2)
        self.assertTrue(all(face.quality_status == "GOOD" for face in detections))

        pad = PassivePAD(config.pad)
        results = [pad.check(image, face) for face in detections]
        self.assertEqual(len(results), len(detections))
        for result in results:
            self.assertIn(result.status, ("LIVE", "SPOOF", "UNCERTAIN"))
            self.assertIsInstance(result.live_score, float)
            self.assertTrue(math.isfinite(result.live_score))
            self.assertGreaterEqual(result.live_score, 0)
            self.assertLessEqual(result.live_score, 1)
            self.assertIn(result.reason, ("LIVE_THRESHOLD_MET", "SPOOF_THRESHOLD_MET", "INCONCLUSIVE_SCORE"))
        np.testing.assert_array_equal(image, original)


if __name__ == "__main__":
    unittest.main()
