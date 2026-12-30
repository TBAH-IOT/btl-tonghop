"""EXAMPLE_ONLY synthetic images; these checks establish no PAD accuracy."""

from dataclasses import replace
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import cv2
import numpy as np

from src.config import DEFAULT_LIVENESS_CONFIG, load_config
from src.core.types import FaceDetection, PADResult
from src.vision.adaptive_quality import AdaptiveQuality, AdaptiveQualityConfig, quality_guidance
from src.vision.face_detector import FaceDetector, VisionError
from src.vision.passive_pad import PassivePAD


def face(box=(70., 50., 120., 100.), **changes):
    x1, y1, x2, y2 = box
    result = FaceDetection(box, .99, ((x1 + 10, y1 + 10), (x2 - 10, y1 + 10),
                                    ((x1 + x2) / 2, (y1 + y2) / 2),
                                    (x1 + 12, y2 - 10), (x2 - 12, y2 - 10)),
                           blur_score=500.)
    return replace(result, **changes)


def scaled(detection, scale):
    return replace(detection, bbox=tuple(value * scale for value in detection.bbox),
                   landmarks=tuple((x * scale, y * scale) for x, y in detection.landmarks))


class AdaptiveQualityTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(DEFAULT_LIVENESS_CONFIG)
        self.image = np.random.default_rng(1234).integers(0, 256, (160, 200, 3), dtype=np.uint8)
        self.detector = Mock(spec=["detect"])
        self.detector.detect.return_value = [face()]
        self.pad = Mock(spec=["check"])
        self.pad.check.return_value = PADResult("SPOOF", .05, "SPOOF_THRESHOLD_MET")

    def adapter(self, options=AdaptiveQualityConfig()):
        return AdaptiveQuality(self.config, options=options, detector=self.detector, pad=self.pad)

    def test_default_is_baseline_without_retry_or_pixel_changes(self):
        adapter = self.adapter()
        before = self.image.copy()
        expected = self.detector.detect.return_value
        results = adapter.detect(self.image)
        self.assertEqual(results, expected)
        self.assertIs(results[0], expected[0])
        self.detector.detect.assert_called_once()
        self.assertIs(self.detector.detect.call_args.args[0], self.image)
        result = adapter.check(self.image, results[0])
        self.assertEqual(result, self.pad.check.return_value)
        self.assertIs(self.pad.check.call_args.args[0], self.image)
        self.assertIs(self.pad.check.call_args.args[1], results[0])
        np.testing.assert_array_equal(self.image, before)
        self.assertEqual(adapter.diagnostics()["detection"]["retries"], [])

    def test_retry_projects_five_landmarks_and_remeasures_original_quality(self):
        expected = face()
        self.detector.detect.side_effect = [[], [scaled(expected, 2.)]]
        adapter = self.adapter(AdaptiveQualityConfig(True, (2.,)))
        before = self.image.copy()
        results = adapter.detect(self.image)
        self.assertEqual(results[0].bbox, expected.bbox)
        self.assertEqual(results[0].landmarks, expected.landmarks)
        self.assertEqual(results[0].quality_status, "GOOD")
        roi = self.image[50:100, 70:120]
        actual_blur = cv2.Laplacian(cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        self.assertEqual(results[0].blur_score, actual_blur)
        self.assertEqual(self.detector.detect.call_args.args[0].shape, (320, 400, 3))
        adapter.check(self.image, results[0])
        self.assertIs(self.pad.check.call_args.args[0], self.image)
        np.testing.assert_array_equal(self.image, before)

    def test_enlargement_cannot_promote_small_face_in_original_pixels(self):
        small = face((75., 55., 115., 95.))
        self.detector.detect.side_effect = [[], [scaled(small, 2.)]]
        results = self.adapter(AdaptiveQualityConfig(True, (2.,))).detect(self.image)
        self.assertEqual(results[0].bbox, small.bbox)
        self.assertEqual(results[0].quality_status, "UNCERTAIN")
        self.assertIn("SMALL_FACE", results[0].quality_reasons)

    def test_enlargement_cannot_promote_original_blur_or_low_confidence(self):
        blurry = np.full_like(self.image, 100)
        self.detector.detect.side_effect = [[], [scaled(face(confidence=.85), 2.)]]
        results = self.adapter(AdaptiveQualityConfig(True, (2.,))).detect(blurry)
        self.assertEqual(results[0].blur_score, 0)
        self.assertEqual(results[0].quality_reasons, ("BLUR", "LOW_CONFIDENCE"))

    def test_projection_quality_matches_existing_detector_gates(self):
        candidate = face((0., 55., 40., 95.), confidence=.85, quality_status="UNCERTAIN", quality_reasons=("FRAME_EDGE",))
        self.detector.detect.side_effect = [[], [scaled(candidate, 2.)]]
        results = self.adapter(AdaptiveQualityConfig(True, (2.,))).detect(self.image)
        row = np.asarray([0., 55., 40., 40., *[value for pair in candidate.landmarks for value in pair], .85])
        # Exercise the existing gate implementation without initializing a model.
        parser = Mock(config=self.config.face_detector, _cv2=cv2)
        baseline = FaceDetector._parse_face(parser, row, self.image, 200, 160)
        self.assertEqual(results[0], baseline)

    def test_retries_only_no_face_or_original_small_face(self):
        for reasons in ((), ("BLUR",), ("LOW_CONFIDENCE",)):
            with self.subTest(reasons=reasons):
                self.detector.reset_mock()
                self.detector.detect.return_value = [face(quality_status="UNCERTAIN" if reasons else "GOOD", quality_reasons=reasons)]
                adapter = self.adapter(AdaptiveQualityConfig(True))
                adapter.detect(self.image)
                self.detector.detect.assert_called_once()
        self.detector.reset_mock()
        small = face((75., 55., 115., 95.), quality_status="UNCERTAIN", quality_reasons=("SMALL_FACE",))
        self.detector.detect.side_effect = [[small], [], []]
        results = self.adapter(AdaptiveQualityConfig(True)).detect(self.image)
        self.assertEqual(results, [small])
        self.assertEqual(self.detector.detect.call_count, 3)

    def test_duplicates_do_not_select_highest_confidence_or_pad_result(self):
        first = face(confidence=.95)
        second = face(confidence=.85)
        self.detector.detect.side_effect = [[], [scaled(first, 1.5)], [scaled(second, 2.)]]
        adapter = self.adapter(AdaptiveQualityConfig(True))
        results = adapter.detect(self.image)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].bbox, first.bbox)
        self.assertEqual(results[0].confidence, .85)
        self.assertIn("LOW_CONFIDENCE", results[0].quality_reasons)
        self.pad.check.assert_not_called()
        self.assertEqual(len(adapter.diagnostics()["detection"]["retries"]), 2)

    def test_never_merges_two_faces_in_same_retry_invocation(self):
        first, second = face(), face((72., 52., 122., 102.))
        self.detector.detect.side_effect = [[], [scaled(first, 2.), scaled(second, 2.)]]
        results = self.adapter(AdaptiveQualityConfig(True, (2.,))).detect(self.image)
        self.assertEqual(len(results), 2)

    def test_ambiguous_cross_scale_matches_preserve_extra_faces_and_mark_uncertain(self):
        first, second = face(), face((72., 52., 122., 102.))
        self.detector.detect.side_effect = [[], [scaled(first, 1.5)], [scaled(first, 2.), scaled(second, 2.)]]
        results = self.adapter(AdaptiveQualityConfig(True)).detect(self.image)
        self.assertEqual(len(results), 3)
        self.assertTrue(all(result.quality_status == "UNCERTAIN" for result in results))
        self.assertTrue(all("SCALE_ASSOCIATION_UNCERTAIN" in result.quality_reasons for result in results))

    def test_baseline_faces_survive_and_distinct_retry_faces_are_retained(self):
        first = face((20., 50., 60., 90.), quality_status="UNCERTAIN", quality_reasons=("SMALL_FACE",))
        second = face((130., 50., 180., 100.))
        self.detector.detect.side_effect = [[first], [scaled(second, 2.)]]
        results = self.adapter(AdaptiveQualityConfig(True, (2.,))).detect(self.image)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0], first)
        self.assertEqual(results[1].bbox, second.bbox)

    def test_pixel_budget_is_logged_without_allocating_or_running_retry(self):
        self.detector.detect.return_value = []
        adapter = self.adapter(AdaptiveQualityConfig(True, (2.,), max_retry_pixels=100))
        self.assertEqual(adapter.detect(self.image), [])
        self.detector.detect.assert_called_once()
        self.assertEqual(adapter.diagnostics()["detection"]["retries"][0]["status"], "SKIPPED_PIXEL_LIMIT")

    def test_no_face_clears_previous_check_and_diagnostics_are_independent_copies(self):
        adapter = self.adapter()
        adapter.detect(self.image)
        adapter.check(self.image, face())
        self.detector.detect.return_value = []
        self.assertEqual(adapter.detect(self.image), [])
        diagnostics = adapter.diagnostics()
        self.assertIsNone(diagnostics["check"])
        self.assertEqual(diagnostics["detection"]["faces"], [])
        self.assertIn("MOT MAT", diagnostics["detection"]["guidance"][0])
        diagnostics["detection"]["faces"].append("mutated")
        self.assertEqual(adapter.diagnostics()["detection"]["faces"], [])

    def test_crop_metadata_matches_existing_shifted_context_and_no_padding(self):
        candidate = face((2., 50., 52., 100.))
        self.detector.detect.return_value = [candidate]
        adapter = self.adapter()
        adapter.detect(self.image)
        info = adapter.diagnostics()["detection"]["faces"][0]
        context = PassivePAD._context_box(adapter._cropper, candidate.bbox, 200, 160)
        self.assertEqual(info["effective_crop_xyxy"], [context[0], context[1], context[2] + 1, context[3] + 1])
        self.assertLess(info["requested_crop_xyxy"][0], 0)
        self.assertEqual(info["effective_crop_xyxy"][0], 0)
        self.assertTrue(all(value >= 2 for value in info["effective_crop_scale"]))

    def test_insufficient_context_stays_uncertain_without_inventing_pixels(self):
        candidate = face((30., 20., 170., 140.))
        self.detector.detect.return_value = [candidate]
        self.pad.check.return_value = PADResult(reason="INSUFFICIENT_CONTEXT")
        adapter = self.adapter()
        adapter.detect(self.image)
        result = adapter.check(self.image, candidate)
        info = adapter.diagnostics()["check"]
        self.assertEqual(result.reason, "INSUFFICIENT_CONTEXT")
        self.assertIsNone(info["effective_crop_xyxy"])
        self.assertEqual(info["guidance"], ["LUI RA XA; GIU DAU O GIUA KHUNG"])

    def test_guidance_uses_subreasons_without_lowering_quality_gates(self):
        guidance = quality_guidance(("SMALL_FACE", "BLUR", "LOW_CONFIDENCE", "FRAME_EDGE"))
        self.assertEqual(len(guidance), 4)
        self.assertTrue(any("ANH SANG" in item for item in guidance))
        self.assertEqual(quality_guidance(("SMALL_FACE",), insufficient_context=True),
                         ["LUI RA XA; GIU DAU O GIUA KHUNG"])

    def test_retry_failure_rejects_entire_frame_instead_of_returning_partial_faces(self):
        small = face((75., 55., 115., 95.), quality_status="UNCERTAIN", quality_reasons=("SMALL_FACE",))
        self.detector.detect.side_effect = [[small], RuntimeError("retry backend failed")]
        adapter = self.adapter(AdaptiveQualityConfig(True))
        with self.assertRaisesRegex(VisionError, "retry backend failed"):
            adapter.detect(self.image)
        self.assertEqual(adapter.diagnostics()["detection"]["faces"], [])

    def test_invalid_frame_and_detection_fail_closed(self):
        adapter = self.adapter()
        for image in (None, self.image.astype(np.float32), np.zeros((2, 2), np.uint8)):
            with self.subTest(image=type(image).__name__), self.assertRaises(VisionError):
                adapter.detect(image)
        for malformed in ([None], [face(confidence=float("nan"))], [face(bbox=(-1, 0, 10, 10))],
                          [face(landmarks=((1, 2),))]):
            self.detector.detect.return_value = malformed
            with self.subTest(malformed=malformed), self.assertRaises(VisionError):
                adapter.detect(self.image)

    def test_invalid_pad_results_cannot_bypass_quality_context_or_thresholds(self):
        adapter = self.adapter()
        for output in (None, PADResult("LIVE", float("nan"), "bad"), PADResult("LIVE", .5, "bad"),
                       PADResult("UNCERTAIN", .99, "bad"), PADResult("LIVE", True, "bad")):
            self.pad.check.return_value = output
            with self.subTest(output=output), self.assertRaises(VisionError):
                adapter.check(self.image, face())
        self.pad.check.return_value = PADResult("LIVE", .99, "bad")
        with self.assertRaises(VisionError):
            adapter.check(self.image, face(quality_status="UNCERTAIN", quality_reasons=("BLUR",)))
        with self.assertRaises(VisionError):
            adapter.check(self.image, face((30., 20., 170., 140.)))

    def test_standalone_check_rejects_contradictory_good_quality_on_original_pixels(self):
        def quality_aware_pad(image, candidate):
            return PADResult(reason="LOW_QUALITY") if candidate.quality_reasons else PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")

        self.pad.check.side_effect = quality_aware_pad
        adapter = self.adapter()
        for image, candidate, expected in (
            (self.image, face(confidence=.85), "LOW_CONFIDENCE"),
            (np.full_like(self.image, 100), face(), "BLUR"),
            (self.image, face((75., 55., 115., 95.)), "SMALL_FACE"),
        ):
            with self.subTest(expected=expected):
                result = adapter.check(image, candidate)
                self.assertEqual(result.status, "UNCERTAIN")
                self.assertIsNone(result.live_score)
                self.assertIn(expected, self.pad.check.call_args.args[1].quality_reasons)
                self.assertIn(expected, adapter.diagnostics()["check"]["quality_reasons"])
                self.assertEqual(candidate.quality_status, "GOOD")

    def test_invalid_options_rejected_before_inference(self):
        for options in (AdaptiveQualityConfig(multiscale_retry=1), AdaptiveQualityConfig(retry_scales=(1.,)),
                        AdaptiveQualityConfig(retry_scales=(2., 2.)), AdaptiveQualityConfig(merge_iou=.1),
                        AdaptiveQualityConfig(max_retry_pixels=True)):
            with self.subTest(options=options), self.assertRaises((ValueError, VisionError)):
                self.adapter(options)

    def test_default_adapter_preserves_actual_minifasnet_input_tensor_exactly(self):
        class Net:
            def __init__(self):
                self.inputs = []
            def setPreferableBackend(self, value): pass
            def setPreferableTarget(self, value): pass
            def setInput(self, blob): self.inputs.append(blob.copy())
            def forward(self): return np.asarray([[3., 0., 0.]], np.float32)

        with tempfile.TemporaryDirectory() as temporary:
            model = Path(temporary) / "EXAMPLE_ONLY.onnx"
            model.write_bytes(b"EXAMPLE_ONLY injected network; not a trained model")
            pad_config = replace(self.config.pad, model_path=model, model_sha256=hashlib.sha256(model.read_bytes()).hexdigest())
            net = Net()
            pad = PassivePAD(pad_config, engine_factory=lambda _: net)
            config = replace(self.config, pad=pad_config)
            direct = pad.check(self.image, face())
            adapter = AdaptiveQuality(config, detector=self.detector, pad=pad)
            wrapped = adapter.check(self.image, face())
            self.assertEqual(direct, wrapped)
            np.testing.assert_array_equal(net.inputs[0], net.inputs[1])
            self.assertEqual(net.inputs[1].shape, (1, 3, 80, 80))
            self.assertEqual(net.inputs[1].dtype, np.float32)
            self.assertGreater(net.inputs[1].max(), 1)


if __name__ == "__main__":
    unittest.main()
