"""Exact CPU PAD input wiring on public/synthetic fixtures, never PAD accuracy."""

from dataclasses import asdict, replace
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from evaluation.pad_crop_capture import CropCapture
from evaluation.pad_runner import run_trial
from src.config import DEFAULT_LIVENESS_CONFIG, ROOT, load_config
from src.core.types import FaceDetection, Frame, PADResult
from src.vision.adaptive_quality import AdaptiveQualityConfig
from src.vision.face_detector import FaceDetector
from src.vision.passive_pad import PassivePAD
from src.vision.temporal_decision import TemporalConfig
from tests.integration.test_face_pipeline import composed_assignment_faces


class Clock:
    def __init__(self):
        self.value = 0.

    def __call__(self):
        self.value += .001
        return self.value


class RepeatedSource:
    def __init__(self, clock, image):
        self.clock, self.image = clock, image
        self.frames = 0
        self.opened = False
        self.closed = False

    def open(self):
        self.opened = True

    def read(self):
        self.clock.value += .1
        self.frames += 1
        return Frame(self.frames, round(self.clock.value * 1000), self.image)

    def close(self):
        self.closed = True


class LiveNet:
    def setInput(self, blob):
        self.blob = blob.copy()

    def forward(self):
        return .99


class SyntheticLivePAD(PassivePAD):
    """Fixed synthetic evidence for failure paths; no model or accuracy claim."""

    def __init__(self):
        self._net = LiveNet()
        self.blob = np.arange(3 * 80 * 80, dtype=np.uint8).reshape(1, 3, 80, 80).astype(np.float32)

    def check(self, image, detection):
        self._net.setInput(self.blob)
        return PADResult("LIVE", self._net.forward(), "LIVE_THRESHOLD_MET")


class InputCaptureFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = replace(load_config(DEFAULT_LIVENESS_CONFIG), warmup_frames=0)
        quality = asdict(AdaptiveQualityConfig())
        quality["retry_scales"] = list(quality["retry_scales"])
        self.settings = dict(profile="EXAMPLE_ONLY_INPUT_AUDIT", decision_policy="temporal_v2",
                             temporal=asdict(TemporalConfig()), quality=quality, tracking=True)
        self.spec = dict(run_id="EXAMPLE_RUN", trial_id="EXAMPLE_TRIAL", person_id="P01",
                         ground_truth="LIVE", attack_type="NONE", lighting="EXAMPLE_ONLY",
                         distance_cm=60, angle_deg=0, display_device="EXAMPLE_ONLY",
                         source_id="PUBLIC_OR_SYNTHETIC_FIXTURE_NOT_GROUND_TRUTH", phase="pilot",
                         duration_seconds=5, notes="EXAMPLE_ONLY: no PAD accuracy or timing claim", repeat_of="")

    def recorder(self, directory, **kwargs):
        directory.mkdir()
        capture = CropCapture(directory, run_id=self.spec["run_id"], trial_id=self.spec["trial_id"],
                              consent=True, max_frames=3, **kwargs)
        self.addCleanup(capture.close)
        return capture

    def callback(self, path, capture=None):
        # Flush the numeric prefix before any private-image operation can fail.
        def record(row):
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, allow_nan=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            if capture is not None:
                capture.consider(row)
        return record

    @staticmethod
    def numeric_rows(path):
        return [json.loads(line) for line in path.read_text().splitlines()]

    def synthetic_dependencies(self):
        clock = Clock()
        image = np.random.default_rng(13).integers(0, 256, (160, 200, 3), dtype=np.uint8)
        source = RepeatedSource(clock, image)
        detector = Mock(spec=["detect"])
        detector.detect.return_value = [FaceDetection((60, 40, 120, 110), .99, blur_score=100.)]
        return clock, source, detector


_MODELS = (ROOT / "models/public_models/face_detection_yunet_2023mar.onnx",
           ROOT / "models/public_models/MiniFASNetV2.onnx")


@unittest.skipUnless(all(path.is_file() for path in _MODELS), "Optional pinned CPU models are not installed")
class ActualPADInputCaptureTests(InputCaptureFixture):
    def test_capture_on_and_off_preserve_real_scores_prefixes_final_and_source_pixels(self):
        image = composed_assignment_faces()
        image[:, 320:] = 210  # One public illustration; not a presentation ground-truth sample.
        original = image.copy()
        reports = []
        all_rows = []
        enabled_capture = None
        for enabled in (False, True):
            directory = self.root / ("enabled" if enabled else "default-disabled")
            if enabled:
                capture = enabled_capture = self.recorder(directory)
                factory = Mock(side_effect=lambda options: capture.attach(PassivePAD(options)))
            else:
                directory.mkdir()
                capture = factory = None
            clock = Clock()
            source = RepeatedSource(clock, image)
            journal = directory / "numeric.jsonl"
            report, rows = run_trial(
                self.config, self.spec, source=source, detector=FaceDetector(self.config.face_detector),
                clock=clock, display_factory=None, countdown_seconds=0, optimization=self.settings,
                pad_factory=factory, audit_capture=capture, on_frame=self.callback(journal, capture),
            )
            self.assertNotEqual(report["final_decision"], "ERROR", report["notes"])
            self.assertTrue(source.closed)
            self.assertGreater(len(rows), 3)
            self.assertTrue(all(row["pad_score"] is not None for row in rows))
            self.assertEqual(self.numeric_rows(journal), rows)
            np.testing.assert_array_equal(image, original)
            if enabled:
                factory.assert_called_once_with(self.config.pad)
                metadata = json.loads(report["camera_metadata_json"])["score_crop_capture"]
                self.assertTrue(metadata["closed"])
                self.assertEqual(metadata["frames_saved"], 3)
            else:
                self.assertNotIn("score_crop_capture", json.loads(report["camera_metadata_json"]))
                self.assertFalse((directory / "crop-captures").exists())
                self.assertEqual(list(directory.rglob("*.png")), [])
            reports.append(report)
            all_rows.append(rows)

        # The fake measurement clock follows identical call paths; image I/O
        # cannot alter a model score or any causal prefix decision.
        self.assertEqual(all_rows[0], all_rows[1])
        self.assertEqual(reports[0]["final_decision"], reports[1]["final_decision"])
        self.assertEqual(reports[0]["ever_accepted_live"], reports[1]["ever_accepted_live"])
        for field in ("temporal_final", "decision_finish_timestamp_ms"):
            self.assertEqual(json.loads(reports[0]["camera_metadata_json"])[field],
                             json.loads(reports[1]["camera_metadata_json"])[field])

        # Run the saved 80x80 tensor directly through a fresh pinned CPU model;
        # rerunning the face cropper on an already resized crop would be wrong.
        info = enabled_capture.info()
        manifest_path = Path(info["manifest_path"])
        manifest = json.loads(manifest_path.read_text())
        network = PassivePAD(self.config.pad)._net
        for record in manifest["files"]:
            png = manifest_path.parent / record["name"]
            pixels = cv2.imread(str(png), cv2.IMREAD_UNCHANGED)
            self.assertEqual(pixels.shape, (80, 80, 3))
            blob = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None], dtype=np.float32)
            self.assertEqual(hashlib.sha256(blob.tobytes()).hexdigest(), record["tensor_sha256"])
            self.assertEqual(hashlib.sha256(png.read_bytes()).hexdigest(), record["png_sha256"])
            network.setInput(blob)
            logits = network.forward().astype(np.float64)
            exponentials = np.exp(logits - logits.max(axis=1, keepdims=True))
            score = float((exponentials / exponentials.sum(axis=1, keepdims=True))[0, 1])
            self.assertAlmostEqual(score, record["live_score"], places=12)
            row = all_rows[1][record["frame_idx"]]
            self.assertEqual(row["timestamp_ms"], record["timestamp_ms"])
            self.assertEqual(row["pad_score"], record["live_score"])
            self.assertEqual(row["pad_label"], record["pad_label"])


class PADInputCaptureFailureTests(InputCaptureFixture):
    def test_writer_error_preserves_numeric_accepted_prefix_and_reports_error(self):
        import evaluation.pad_crop_capture as module

        directory = self.root / "writer-failure"
        capture = self.recorder(directory)
        clock, source, detector = self.synthetic_dependencies()
        journal = directory / "numeric.jsonl"
        real_write = module._new_bytes
        failed = False

        def fail_image_after_accept(fd, name, data):
            nonlocal failed
            if name.endswith(".png") and any(row["ever_accepted_live"] for row in self.numeric_rows(journal)):
                failed = True
                raise OSError("EXAMPLE_ONLY disk full after classifier acceptance")
            return real_write(fd, name, data)

        with patch.object(module, "_new_bytes", side_effect=fail_image_after_accept):
            report, rows = run_trial(
                self.config, self.spec, source=source, detector=detector, clock=clock,
                display_factory=None, countdown_seconds=0, optimization=self.settings,
                pad_factory=lambda options: capture.attach(SyntheticLivePAD()), audit_capture=capture,
                on_frame=self.callback(journal, capture),
            )
        self.assertTrue(failed)
        self.assertEqual(report["final_decision"], "ERROR")
        self.assertFalse(report["valid_processed"])
        self.assertTrue(report["ever_accepted_live"])
        self.assertTrue(any(row["decision_label"] == "LIVE" for row in rows))
        self.assertEqual(self.numeric_rows(journal), rows)
        self.assertIn("disk full", report["notes"])
        self.assertTrue(source.closed)
        metadata = json.loads(report["camera_metadata_json"])
        self.assertEqual(metadata["temporal_final"]["status"], "ERROR")
        self.assertTrue(metadata["temporal_final"]["ever_accepted_live"])
        self.assertTrue(metadata["score_crop_capture"]["closed"])
        self.assertEqual(metadata["score_crop_capture"]["frames_saved"], 1)

    def test_capture_close_error_is_visible_to_temporal_finish_without_losing_acceptance(self):
        directory = self.root / "close-failure"
        capture = self.recorder(directory)
        clock, source, detector = self.synthetic_dependencies()
        journal = directory / "numeric.jsonl"
        close = capture.close

        def failing_close():
            close()
            raise OSError("EXAMPLE_ONLY capture close failed")

        with patch.object(capture, "close", side_effect=failing_close) as closer:
            report, rows = run_trial(
                self.config, self.spec, source=source, detector=detector, clock=clock,
                display_factory=None, countdown_seconds=0, optimization=self.settings,
                pad_factory=lambda options: capture.attach(SyntheticLivePAD()), audit_capture=capture,
                on_frame=self.callback(journal, capture),
            )
        closer.assert_called_once_with()
        self.assertEqual(report["final_decision"], "ERROR")
        self.assertTrue(report["ever_accepted_live"])
        self.assertTrue(source.closed)
        self.assertEqual(self.numeric_rows(journal), rows)
        self.assertIn("capture close failed", report["notes"])
        metadata = json.loads(report["camera_metadata_json"])
        self.assertEqual(metadata["temporal_final"]["status"], "ERROR")
        self.assertTrue(metadata["temporal_final"]["ever_accepted_live"])
        self.assertTrue(metadata["score_crop_capture"]["closed"])

    def test_factory_failure_closes_recorder_and_source_before_any_acquisition(self):
        directory = self.root / "factory-failure"
        capture = self.recorder(directory)
        clock, source, detector = self.synthetic_dependencies()
        factory = Mock(side_effect=RuntimeError("EXAMPLE_ONLY model unavailable"))
        report, rows = run_trial(
            self.config, self.spec, source=source, detector=detector, clock=clock,
            display_factory=None, countdown_seconds=0, optimization=self.settings,
            pad_factory=factory, audit_capture=capture,
        )
        factory.assert_called_once_with(self.config.pad)
        self.assertEqual(report["final_decision"], "ERROR")
        self.assertFalse(report["ever_accepted_live"])
        self.assertEqual(rows, [])
        self.assertFalse(source.opened)
        self.assertEqual(source.frames, 0)
        self.assertTrue(source.closed)
        metadata = json.loads(report["camera_metadata_json"])
        self.assertTrue(metadata["score_crop_capture"]["closed"])
        self.assertEqual(metadata["score_crop_capture"]["frames_saved"], 0)
        self.assertEqual(metadata["temporal_final"]["status"], "ERROR")
        self.assertEqual(list(directory.rglob("*.png")), [])

    def test_injected_pad_and_factory_conflict_fails_without_calling_factory(self):
        clock, source, detector = self.synthetic_dependencies()
        factory = Mock()
        report, rows = run_trial(
            self.config, self.spec, source=source, detector=detector, clock=clock,
            display_factory=None, countdown_seconds=0, optimization=self.settings,
            pad=SyntheticLivePAD(), pad_factory=factory,
        )
        factory.assert_not_called()
        self.assertEqual(report["final_decision"], "ERROR")
        self.assertEqual(rows, [])
        self.assertFalse(source.opened)
        self.assertTrue(source.closed)
        self.assertFalse(report["ever_accepted_live"])


if __name__ == "__main__":
    unittest.main()
