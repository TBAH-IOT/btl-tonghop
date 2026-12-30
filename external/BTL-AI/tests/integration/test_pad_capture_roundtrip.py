"""Real private-capture/PAD replay wiring using only public fixture pixels.

Two duplicated illustration faces are not independent PAD trials or liveness
ground truth. All PNGs/index data remain in a temporary directory; no webcam,
gallery, embeddings or authentication state is used.
"""

from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

from src.config import DEFAULT_LIVENESS_CONFIG, ROOT, load_config
from src.core.types import FaceAnalysis, FaceTrack, Frame, TrackLiveness
from src.private_capture import PrivateFrameCapture
from src.vision.face_detector import FaceDetector
from src.vision.passive_pad import PassivePAD
from tests.integration.test_face_pipeline import composed_assignment_faces
from tools.evaluate_pad_capture import evaluate_capture


_PAD_MODEL = ROOT / "models/public_models/MiniFASNetV2.onnx"


@unittest.skipUnless(_PAD_MODEL.is_file(), "Optional pinned MiniFASNet binary is not installed")
class PADCaptureRoundtripTests(unittest.TestCase):
    def test_real_pad_scores_survive_private_png_capture_and_offline_replay(self):
        config = load_config(DEFAULT_LIVENESS_CONFIG)
        image = composed_assignment_faces()
        original = image.copy()
        detections = FaceDetector(config.face_detector).detect(image)
        self.assertEqual(len(detections), 2)
        self.assertTrue(all(face.quality_status == "GOOD" for face in detections))
        checker = PassivePAD(config.pad)
        results = [checker.check(image, face) for face in detections]
        self.assertTrue(all(result.live_score is not None for result in results))
        tracks = tuple(
            FaceTrack(index, face.bbox, face.confidence, face.quality_status, face.quality_reasons, 1000)
            for index, face in enumerate(detections, 1)
        )
        liveness = tuple(
            TrackLiveness(track.track_id, track.continuity_epoch, status="UNCERTAIN",
                          passive_status=result.status, live_score=result.live_score,
                          reason="SYNTHETIC_FIXTURE_NO_AUTHENTICATION")
            for track, result in zip(tracks, results)
        )
        analysis = FaceAnalysis(tuple(detections), tracks, stage=3, liveness=liveness)

        with tempfile.TemporaryDirectory() as directory:
            capture_directory = Path(directory) / "private/synthetic-frames"
            capture = PrivateFrameCapture(capture_directory, test_case="unspecified")
            try:
                self.assertTrue(capture.consider(Frame(5, 1000, image), analysis))
                self.assertTrue(capture.consider(Frame(6, 1500, image), analysis))
            finally:
                capture.close()
            self.assertEqual(capture.info()["frames_saved"], 2)
            report = evaluate_capture(capture_directory, config)
            self.assertFalse(report["injected_pad"])
            self.assertEqual(report["pad_backend"], "PassivePAD")
            self.assertEqual((report["image_count"], report["prediction_count"]), (2, 4))
            self.assertEqual(report["recorded_passive_status_counts"], report["reevaluated_passive_status_counts"])
            for saved in report["images"]:
                np.testing.assert_array_equal(cv2.imread(str(capture_directory / saved["image"])), original)
                self.assertEqual(len(saved["predictions"]), 2)
                for prediction in saved["predictions"]:
                    self.assertEqual(prediction["recorded_passive_status"], prediction["reevaluated_passive_status"])
                    self.assertAlmostEqual(prediction["recorded_live_score"], prediction["reevaluated_live_score"], places=7)
                    self.assertEqual(prediction["recorded_liveness_status"], "UNCERTAIN")
            self.assertEqual((report["auth_status"], report["decision"], report["commands_emitted"]),
                             ("LOCKED", "DENY", 0))
        self.assertFalse(capture_directory.exists())
        np.testing.assert_array_equal(image, original)


if __name__ == "__main__":
    unittest.main()
