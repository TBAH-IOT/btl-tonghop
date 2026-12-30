"""Passive PAD parsing/crops and safe refusals without camera access."""

from dataclasses import replace
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import cv2
import numpy as np

from src.config import PADConfig
from src.core.types import FaceDetection
from src.vision.face_detector import VisionError
from src.vision.passive_pad import PassivePAD


class PassivePADTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "pad.onnx"
        self.path.write_bytes(b"synthetic model; network is mocked")
        self.config = PADConfig(
            model_path=self.path, model_sha256=hashlib.sha256(self.path.read_bytes()).hexdigest(),
            crop_scale=2.7, min_crop_scale=2.0, live_threshold=0.9, spoof_threshold=0.2,
        )
        self.net = Mock()
        self.net.forward.return_value = np.asarray([[0, 10, 0]], np.float32)
        self.factory = Mock(return_value=self.net)
        self.image = np.full((200, 240, 3), (11, 83, 237), np.uint8)
        self.detection = FaceDetection(bbox=(70, 65, 110, 105), confidence=0.95)

    def pad(self, config=None):
        return PassivePAD(self.config if config is None else config, self.factory)

    def test_initialization_verifies_model_and_selects_opencv_cpu(self):
        self.pad()
        self.factory.assert_called_once_with(str(self.path))
        self.net.setPreferableBackend.assert_called_once_with(cv2.dnn.DNN_BACKEND_OPENCV)
        self.net.setPreferableTarget.assert_called_once_with(cv2.dnn.DNN_TARGET_CPU)

    def test_raw_bgr_nchw_input_and_live_class_one_softmax(self):
        image_before = self.image.copy()
        result = self.pad().check(self.image, self.detection)
        blob = self.net.setInput.call_args.args[0]
        self.assertEqual(blob.shape, (1, 3, 80, 80))
        self.assertEqual(blob.dtype, np.float32)
        self.assertTrue(blob.flags.c_contiguous)
        np.testing.assert_array_equal(blob[0, :, 40, 40], [11, 83, 237])
        self.assertEqual((result.status, result.reason), ("LIVE", "LIVE_THRESHOLD_MET"))
        self.assertAlmostEqual(result.live_score, float(np.exp(10) / (np.exp(10) + 2)))
        np.testing.assert_array_equal(self.image, image_before)

    def test_spoof_and_inconclusive_scores_use_class_one_not_largest_class(self):
        pad = self.pad()
        self.net.forward.return_value = np.asarray([[10, 0, 0]], np.float32)
        self.assertEqual(pad.check(self.image, self.detection).status, "SPOOF")
        self.net.forward.return_value = np.asarray([[0, 0, 0]], np.float32)
        result = pad.check(self.image, self.detection)
        self.assertEqual((result.status, result.reason), ("UNCERTAIN", "INCONCLUSIVE_SCORE"))
        self.assertAlmostEqual(result.live_score, 1 / 3)

    def test_large_logits_use_numerically_stable_softmax(self):
        self.net.forward.return_value = np.asarray([[1000, 1010, 1000]], np.float32)
        result = self.pad().check(self.image, self.detection)
        self.assertEqual(result.status, "LIVE")
        self.assertTrue(np.isfinite(result.live_score))

    def test_threshold_equality_includes_live_and_spoof_boundaries(self):
        self.net.forward.return_value = np.zeros((1, 3), np.float32)
        live = self.pad(replace(self.config, live_threshold=1 / 3)).check(self.image, self.detection)
        self.assertEqual(live.status, "LIVE")
        spoof = self.pad(replace(self.config, spoof_threshold=1 / 3)).check(self.image, self.detection)
        self.assertEqual(spoof.status, "SPOOF")

    def test_low_quality_is_uncertain_without_inference(self):
        pad = self.pad()
        for detection in (
            replace(self.detection, quality_status="UNCERTAIN"),
            replace(self.detection, quality_reasons=("BLUR",)),
        ):
            with self.subTest(detection=detection):
                result = pad.check(self.image, detection)
                self.assertEqual((result.status, result.live_score, result.reason), ("UNCERTAIN", None, "LOW_QUALITY"))
        self.net.setInput.assert_not_called()
        self.net.forward.assert_not_called()

    def test_insufficient_context_is_uncertain_without_inference(self):
        result = self.pad().check(self.image, replace(self.detection, bbox=(10, 10, 230, 190)))
        self.assertEqual((result.status, result.live_score, result.reason), ("UNCERTAIN", None, "INSUFFICIENT_CONTEXT"))
        self.net.setInput.assert_not_called()

    def test_edge_context_is_shifted_without_shrinking_and_contains_full_face(self):
        pad = self.pad()
        # Upstream inclusive crop for a 40x40 face at (0,0), scale=2.7.
        self.assertEqual(pad._context_box((0, 0, 40, 40), 240, 200), (0, 0, 108, 108))
        self.assertEqual(pad._context_box((200, 160, 240, 200), 240, 200), (131, 91, 239, 199))
        self.assertEqual(pad.check(self.image, replace(self.detection, bbox=(0, 0, 40, 40))).status, "LIVE")

    def test_crop_reduces_requested_scale_only_when_minimum_context_is_retained(self):
        pad = self.pad()
        context = pad._context_box((50, 50, 90, 90), 101, 101)
        self.assertEqual(context, (0, 0, 100, 100))
        self.assertIsNone(pad._context_box((0, 0, 60, 60), 101, 101))

    def test_invalid_frames_and_geometry_raise_before_network_input(self):
        pad = self.pad()
        for image in (None, [], np.zeros((10, 10), np.uint8), np.zeros((0, 10, 3), np.uint8), self.image.astype(np.float32)):
            with self.subTest(shape=getattr(image, "shape", None)), self.assertRaises(VisionError):
                pad.check(image, self.detection)
        for bbox in ((1, 2, 3), (5, 5, 1, 1), (-1, 5, 20, 20), (0, 0, 500, 500), (float("nan"), 0, 10, 10)):
            with self.subTest(bbox=bbox), self.assertRaises(VisionError):
                pad.check(self.image, replace(self.detection, bbox=bbox))
        self.net.setInput.assert_not_called()

    def test_malformed_model_output_raises_instead_of_a_live_result(self):
        pad = self.pad()
        for output in (
            None, [[0, 1, 0]], np.ones(3), np.ones((1, 2)), np.ones((2, 3)),
            np.full((1, 3), np.nan), np.full((1, 3), np.inf),
            np.ones((1, 3), dtype=object), np.ones((1, 3), np.complex64),
        ):
            with self.subTest(output=str(output)), self.assertRaisesRegex(VisionError, "PAD output"):
                self.net.forward.return_value = output
                pad.check(self.image, self.detection)

    def test_missing_or_changed_model_fails_before_network_creation(self):
        self.path.unlink()
        with self.assertRaisesRegex(VisionError, "model is missing"):
            self.pad()
        self.path.write_bytes(b"corrupt or changed")
        with self.assertRaisesRegex(VisionError, "SHA256 mismatch"):
            self.pad()
        self.factory.assert_not_called()

    def test_invalid_configuration_is_rejected(self):
        for change in (
            {"crop_scale": float("nan")}, {"crop_scale": 1.5}, {"min_crop_scale": 0.5},
            {"live_threshold": 1.1}, {"spoof_threshold": 0.95}, {"model_sha256": "wrong"},
        ):
            with self.subTest(change=change), self.assertRaises(VisionError):
                self.pad(replace(self.config, **change))
        self.factory.assert_not_called()

    def test_setup_and_inference_errors_are_wrapped(self):
        self.factory.side_effect = RuntimeError("ONNX parse failed")
        with self.assertRaisesRegex(VisionError, "initialize CPU passive PAD"):
            self.pad()
        self.factory.side_effect = None
        pad = self.pad()
        for method in ("setInput", "forward"):
            with self.subTest(method=method):
                operation = getattr(self.net, method)
                operation.side_effect = RuntimeError("inference failure")
                with self.assertRaisesRegex(VisionError, "Passive PAD inference failed"):
                    pad.check(self.image, self.detection)
                operation.side_effect = None


if __name__ == "__main__":
    unittest.main()
