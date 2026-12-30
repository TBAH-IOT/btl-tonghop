"""Multi-face parsing and safe failures with real OpenCV image-quality math."""

from dataclasses import replace
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from src.config import FaceDetectorConfig
from src.vision import FaceDetector, VisionError


def face_row(x, y, width, height, score=0.95):
    landmarks = [
        x + width * 0.3, y + height * 0.35,
        x + width * 0.7, y + height * 0.35,
        x + width * 0.5, y + height * 0.55,
        x + width * 0.35, y + height * 0.75,
        x + width * 0.65, y + height * 0.75,
    ]
    return [x, y, width, height, *landmarks, score]


class FaceDetectorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.model_path = Path(temporary.name) / "model.onnx"
        model_bytes = b"test model bytes; actual inference is replaced by a driver double"
        self.model_path.write_bytes(model_bytes)
        self.config = FaceDetectorConfig(
            model_path=self.model_path,
            model_sha256=hashlib.sha256(model_bytes).hexdigest(),
            score_threshold=0.5,
            nms_threshold=0.3,
            top_k=5000,
            min_face_size=20,
            min_blur_variance=10.0,
            min_quality_score=0.8,
        )
        pattern = (np.indices((160, 240)).sum(axis=0) % 2 * 255).astype(np.uint8)
        self.image = np.repeat(pattern[:, :, None], 3, axis=2)
        self.engine = Mock()
        self.engine.detect.return_value = (1, None)
        self.factory = Mock(return_value=self.engine)

    def detector(self, rows=None, config=None):
        if rows is not None:
            self.engine.detect.return_value = (1, np.asarray(rows, dtype=np.float32))
        return FaceDetector(config if config is not None else self.config, self.factory)

    def test_initializes_cpu_engine_with_verified_model_and_all_face_capacity(self):
        self.detector()
        self.factory.assert_called_once_with(
            str(self.model_path), "", (320, 320), 0.5, 0.3, 5000,
            cv2.dnn.DNN_BACKEND_OPENCV, cv2.dnn.DNN_TARGET_CPU,
        )

    def test_all_faces_are_returned_including_small_background_face(self):
        rows = [face_row(20, 20, 60, 70), face_row(110, 40, 45, 55), face_row(180, 30, 8, 10)]
        detector = self.detector(rows)
        detections = detector.detect(self.image)
        self.assertEqual(len(detections), 3)
        self.assertEqual([face.bbox for face in detections], [(20, 20, 80, 90), (110, 40, 155, 95), (180, 30, 188, 40)])
        self.assertEqual(detections[0].quality_status, "GOOD")
        self.assertEqual(detections[1].quality_status, "GOOD")
        self.assertEqual(detections[2].quality_status, "UNCERTAIN")
        self.assertEqual(detections[2].quality_reasons, ("SMALL_FACE",))
        self.assertEqual(len(detections[0].landmarks), 5)
        self.assertIsInstance(detections[0].blur_score, float)

    def test_uses_actual_frame_dimensions_on_each_inference(self):
        detector = self.detector()
        detector.detect(self.image)
        detector.detect(np.zeros((48, 64, 3), np.uint8))
        self.assertEqual(self.engine.setInputSize.call_args_list[0].args, ((240, 160),))
        self.assertEqual(self.engine.setInputSize.call_args_list[1].args, ((64, 48),))
        self.assertIs(self.engine.detect.call_args_list[0].args[0], self.image)

    def test_no_faces_is_an_empty_list(self):
        detector = self.detector()
        self.assertEqual(detector.detect(self.image), [])
        self.engine.detect.return_value = (1, np.empty((0, 15), np.float32))
        self.assertEqual(detector.detect(self.image), [])

    def test_boxes_are_clipped_and_original_landmark_geometry_is_preserved(self):
        row = face_row(-5, -10, 30, 40)
        row[4], row[5] = -2, -3
        detector = self.detector([row])
        face = detector.detect(self.image)[0]
        self.assertEqual(face.bbox, (0, 0, 25, 30))
        self.assertEqual(face.landmarks[0], (-2, -3))
        self.assertIn("FRAME_EDGE", face.quality_reasons)
        self.assertEqual(face.quality_status, "UNCERTAIN")

    def test_right_and_bottom_edges_are_clipped(self):
        face = self.detector([face_row(220, 140, 40, 40)]).detect(self.image)[0]
        self.assertEqual(face.bbox, (220, 140, 240, 160))
        self.assertEqual(face.quality_reasons, ("FRAME_EDGE",))

    def test_blur_size_and_low_confidence_reasons_accumulate(self):
        detector = self.detector([face_row(20, 20, 8, 10, score=0.6)])
        face = detector.detect(np.zeros_like(self.image))[0]
        self.assertEqual(face.blur_score, 0)
        self.assertEqual(face.quality_status, "UNCERTAIN")
        self.assertEqual(face.quality_reasons, ("SMALL_FACE", "BLUR", "LOW_CONFIDENCE"))

    def test_quality_thresholds_include_equality(self):
        config = replace(self.config, min_blur_variance=0, min_quality_score=0.5)
        face = self.detector([face_row(20, 20, 20, 20, score=0.5)], config).detect(np.zeros_like(self.image))[0]
        self.assertEqual(face.quality_status, "GOOD")
        self.assertEqual(face.quality_reasons, ())

    def test_input_is_preserved(self):
        original = self.image.copy()
        self.detector([face_row(20, 20, 40, 40)]).detect(self.image)
        np.testing.assert_array_equal(self.image, original)

    def test_invalid_frames_fail_before_inference(self):
        detector = self.detector()
        for image in (
            None, [], np.zeros((10, 10), np.uint8), np.zeros((0, 10, 3), np.uint8),
            np.zeros((10, 0, 3), np.uint8), np.zeros((10, 10, 4), np.uint8),
            np.zeros((10, 10, 3), np.float32),
        ):
            with self.subTest(shape=getattr(image, "shape", None)), self.assertRaisesRegex(VisionError, "BGR"):
                detector.detect(image)
        self.engine.setInputSize.assert_not_called()
        self.engine.detect.assert_not_called()

    def test_missing_model_fails_before_factory(self):
        self.model_path.unlink()
        with self.assertRaisesRegex(VisionError, "model is missing"):
            self.detector()
        self.factory.assert_not_called()

    def test_directory_is_not_a_model(self):
        with self.assertRaisesRegex(VisionError, "not a file"):
            self.detector(config=replace(self.config, model_path=self.model_path.parent))
        self.factory.assert_not_called()

    def test_corrupt_model_fails_before_factory(self):
        self.model_path.write_bytes(b"changed or corrupt model")
        with self.assertRaisesRegex(VisionError, "SHA256 mismatch"):
            self.detector()
        self.factory.assert_not_called()

    def test_unreadable_model_is_wrapped(self):
        with patch.object(Path, "open", side_effect=PermissionError("read denied")):
            with self.assertRaisesRegex(VisionError, "Cannot verify.*read denied"):
                self.detector()
        self.factory.assert_not_called()

    def test_invalid_settings_fail_before_factory(self):
        for kwargs in (
            {"model_sha256": "not a checksum"}, {"score_threshold": float("nan")},
            {"nms_threshold": 1.5}, {"min_quality_score": -0.1}, {"top_k": 0},
            {"top_k": True}, {"min_face_size": 0}, {"min_blur_variance": -1},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(VisionError):
                self.detector(config=replace(self.config, **kwargs))
        self.factory.assert_not_called()

    def test_initialization_exception_is_wrapped(self):
        self.factory.side_effect = RuntimeError("model parse failed")
        with self.assertRaisesRegex(VisionError, "Cannot initialize.*model parse failed"):
            self.detector()

    def test_missing_engine_is_rejected(self):
        self.factory.return_value = None
        with self.assertRaisesRegex(VisionError, "invalid inference engine"):
            self.detector()

    def test_inference_and_size_setup_errors_are_wrapped(self):
        for method in ("setInputSize", "detect"):
            with self.subTest(method=method):
                engine = Mock()
                getattr(engine, method).side_effect = RuntimeError("backend failed")
                detector = FaceDetector(self.config, Mock(return_value=engine))
                with self.assertRaisesRegex(VisionError, "inference failed.*backend failed"):
                    detector.detect(self.image)

    def test_malformed_backend_outputs_fail_closed(self):
        detector = self.detector()
        for output in (
            None, (1,), (1, None, None), (None, None), (-1, None),
            (1, []), (1, np.zeros((15,), np.float32)),
            (1, np.zeros((1, 14), np.float32)),
            (1, np.full((1, 15), "bad", dtype=object)),
            (1, np.zeros((1, 15), np.complex64)),
        ):
            with self.subTest(output=str(output)), self.assertRaises(VisionError):
                self.engine.detect.return_value = output
                detector.detect(self.image)

    def test_invalid_face_row_discards_entire_frame_including_prior_valid_rows(self):
        detector = self.detector()
        invalid_rows = [
            face_row(20, 20, 0, 30), face_row(20, 20, 30, -1),
            face_row(250, 20, 20, 30), face_row(-50, 20, 20, 30),
            face_row(20, 20, 30, 30, score=1.1),
            face_row(20, 20, 30, 30, score=-0.1),
        ]
        nonfinite_landmark = face_row(20, 20, 30, 30)
        nonfinite_landmark[6] = float("nan")
        invalid_rows.append(nonfinite_landmark)
        nonfinite_width = face_row(20, 20, float("inf"), 30)
        invalid_rows.append(nonfinite_width)
        for row in invalid_rows:
            with self.subTest(row=row), self.assertRaises(VisionError):
                self.engine.detect.return_value = (1, np.asarray([face_row(20, 20, 30, 30), row], np.float32))
                detector.detect(self.image)


if __name__ == "__main__":
    unittest.main()
