"""Offline PAD uses synthetic PNG pixels and injected models, never a camera."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import asdict
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from src.config import DEFAULT_LIVENESS_CONFIG, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, PADResult, TrackIdentity, TrackLiveness
from src.private_capture import PrivateFrameCapture
from tools import evaluate_pad_capture as tool


def record(ordinal=0, *, case="replay_video"):
    detection = {"bbox": [40., 30., 60., 50.], "confidence": .97,
                 "quality_status": "GOOD", "quality_reasons": [], "blur_score": 100.}
    return {
        "schema_version": 1, "image": f"frame-{ordinal:06d}.png", "frame_id": ordinal + 10,
        "timestamp_ms": 1000 + ordinal * 500, "test_case": case, "detections": [detection],
        "tracks": [{"track_id": 1, "continuity_epoch": 2, "bbox": detection["bbox"], "tracking_status": "ACTIVE"}],
        "identities": [asdict(TrackIdentity(1, 2, "member_001", .8, "MATCHED", 5))],
        "liveness": [asdict(TrackLiveness(1, 2, passive_status="LIVE", live_score=.98,
                                          challenge_status="ACTIVE", reason="WAITING_FOR_POSE"))],
    }


class EvaluateCaptureTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.directory = self.base / "capture"
        self.directory.mkdir(mode=0o700)
        self.config = load_config(DEFAULT_LIVENESS_CONFIG)
        self.pixels = np.arange(96 * 128 * 3, dtype=np.uint32).reshape(96, 128, 3).astype(np.uint8)

    def write(self, records):
        for row in records:
            # Only fixture basenames are created; traversal scenarios change the
            # index afterward and never write through an untrusted path.
            name = row.get("image")
            if isinstance(name, str) and name.startswith("frame-") and Path(name).name == name:
                cv2.imwrite(str(self.directory / name), self.pixels)
        self.index = self.directory / "index.jsonl"
        self.index.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")

    def checker(self, *results):
        return Mock(check=Mock(side_effect=results or (PADResult("SPOOF", .01, "SPOOF_THRESHOLD_MET"),)))

    def test_fresh_scores_override_recorded_scores_without_forcing_operator_case(self):
        rows = [record(case="live"), record(1, case="phone_photo")]
        rows[1]["liveness"][0].update(passive_status="SPOOF", live_score=.01, status="SPOOF")
        self.write(rows)
        pad = self.checker(PADResult("SPOOF", .02, "NEW_SPOOF"), PADResult("LIVE", .99, "NEW_LIVE"))
        report = tool.evaluate_capture(self.directory, self.config, pad=pad)
        self.assertEqual(report["image_count"], 2)
        self.assertEqual(report["prediction_count"], 2)
        self.assertEqual(report["recorded_passive_status_counts"], {"LIVE": 1, "SPOOF": 1, "UNCERTAIN": 0})
        self.assertEqual(report["reevaluated_passive_status_counts"], {"LIVE": 1, "SPOOF": 1, "UNCERTAIN": 0})
        self.assertEqual(report["images"][0]["predictions"][0]["reevaluated_passive_status"], "SPOOF")
        self.assertEqual(report["images"][1]["predictions"][0]["reevaluated_passive_status"], "LIVE")
        self.assertEqual(report["case_prediction_counts"]["phone_photo"]["LIVE"], 1)
        self.assertEqual(report["reevaluated_live_score_range"], {"min": .02, "max": .99})
        self.assertEqual(report["source_index_sha256"], hashlib.sha256(self.index.read_bytes()).hexdigest())
        self.assertEqual(report["pad_config"]["model_sha256"], self.config.pad.model_sha256)
        self.assertTrue(report["injected_pad"])
        self.assertIn("not independent trials", report["interpretation"])
        self.assertEqual(report["decision"], "DENY")

    def test_only_scored_entries_are_checked_and_input_pixels_and_files_stay_unchanged(self):
        row = record()
        other = deepcopy(row["detections"][0])
        other["bbox"] = [70., 30., 90., 50.]
        row["detections"].append(other)
        row["tracks"].append({"track_id": 2, "continuity_epoch": 0, "bbox": other["bbox"], "tracking_status": "ACTIVE"})
        row["identities"].append(asdict(TrackIdentity(2, 0)))
        row["liveness"].append(asdict(TrackLiveness(2, 0)))
        self.write([row])
        before = {path.name: path.read_bytes() for path in self.directory.iterdir()}
        pad = self.checker()
        report = tool.evaluate_capture(self.directory, self.config, pad=pad)
        pad.check.assert_called_once()
        pixels, detection = pad.check.call_args.args
        np.testing.assert_array_equal(pixels, self.pixels)
        self.assertEqual(detection.landmarks, ())
        self.assertEqual(detection.bbox, tuple(row["detections"][0]["bbox"]))
        self.assertEqual(report["prediction_count"], 1)
        self.assertEqual(before, {path.name: path.read_bytes() for path in self.directory.iterdir()})

    def test_each_selected_face_gets_an_independent_copy_of_original_full_pixels(self):
        row = record()
        row["detections"].append({**row["detections"][0], "bbox": [70., 30., 90., 50.]})
        row["tracks"].append({"track_id": 2, "continuity_epoch": 0,
                               "bbox": row["detections"][1]["bbox"], "tracking_status": "ACTIVE"})
        row["liveness"].append(asdict(TrackLiveness(2, 0, passive_status="SPOOF", live_score=.1)))
        self.write([row])

        def mutate_private_copy(image, detection):
            np.testing.assert_array_equal(image, self.pixels)
            image[:] = 0
            return PADResult("UNCERTAIN", .5, "NEW_UNCERTAIN")

        pad = Mock(check=Mock(side_effect=mutate_private_copy))
        report = tool.evaluate_capture(self.directory, self.config, pad=pad)
        self.assertEqual(pad.check.call_count, 2)
        self.assertEqual(report["reevaluated_passive_status_counts"]["UNCERTAIN"], 2)
        np.testing.assert_array_equal(cv2.imread(str(self.directory / row["image"])), self.pixels)

    def test_actual_private_capture_producer_is_compatible(self):
        directory = self.base / "producer-capture"
        face = FaceDetection((40., 30., 60., 50.), .97, blur_score=100.)
        track = FaceTrack(1, face.bbox, .97, "GOOD", (), 1000)
        analysis = FaceAnalysis((face,), (track,), stage=3, liveness=(
            TrackLiveness(1, 0, passive_status="LIVE", live_score=.98),))
        recorder = PrivateFrameCapture(directory, test_case="replay_video")
        try:
            self.assertTrue(recorder.consider(Frame(10, 1000, self.pixels), analysis))
        finally:
            recorder.close()
        report = tool.evaluate_capture(directory, self.config, pad=self.checker())
        self.assertEqual(report["image_count"], 1)
        self.assertEqual(report["images"][0]["predictions"][0]["recorded_passive_status"], "LIVE")

    def test_rejects_traversal_absolute_windows_or_non_png_names(self):
        self.write([record()])
        for image in ("../outside.png", "/tmp/outside.png", "sub/frame.png", "..\\outside.png",
                      "C:frame.png", "frame.jpg", "frame.png\x00"):
            with self.subTest(image=image):
                row = record()
                row["image"] = image
                self.index.write_text(json.dumps(row) + "\n")
                with self.assertRaises(tool.CaptureEvaluationError):
                    tool.evaluate_capture(self.directory, self.config, pad=self.checker())

    def test_rejects_missing_file_and_symlink_images_index_or_directory(self):
        self.write([record()])
        image = self.directory / record()["image"]
        image.unlink()
        with self.assertRaises(tool.CaptureEvaluationError):
            tool.evaluate_capture(self.directory, self.config, pad=self.checker())
        external = self.base / "external.png"
        cv2.imwrite(str(external), self.pixels)
        image.symlink_to(external)
        with self.assertRaises(tool.CaptureEvaluationError):
            tool.evaluate_capture(self.directory, self.config, pad=self.checker())
        image.unlink()
        cv2.imwrite(str(image), self.pixels)
        external_index = self.base / "outside.jsonl"
        self.index.rename(external_index)
        self.index.symlink_to(external_index)
        with self.assertRaises(tool.CaptureEvaluationError):
            tool.evaluate_capture(self.directory, self.config, pad=self.checker())
        self.index.unlink()
        external_index.rename(self.index)
        linked_directory = self.base / "linked-capture"
        linked_directory.symlink_to(self.directory, target_is_directory=True)
        with self.assertRaises(tool.CaptureEvaluationError):
            tool.evaluate_capture(linked_directory, self.config, pad=self.checker())

    def test_rejects_unsupported_missing_schema_and_nonfinite_metadata(self):
        original = record()
        modifications = [
            lambda r: r.update(schema_version=2), lambda r: r.update(schema_version=True),
            lambda r: r.pop("detections"), lambda r: r.update(test_case="SPOOF"),
            lambda r: r["detections"][0].update(confidence=float("nan")),
            lambda r: r["detections"][0].update(blur_score=-1),
            lambda r: r["detections"][0].update(bbox=[1, 2, float("inf"), 5]),
            lambda r: r["detections"][0].update(bbox=[1, 2, 1, 5]),
            lambda r: r["liveness"][0].update(live_score=1.01),
            lambda r: r["identities"][0].update(score=float("inf")),
        ]
        for change in modifications:
            row = deepcopy(original)
            change(row)
            with self.subTest(row=row):
                self.write([row])
                with self.assertRaises(tool.CaptureEvaluationError):
                    tool.evaluate_capture(self.directory, self.config, pad=self.checker())

    def test_rejects_empty_malformed_or_duplicate_key_json(self):
        self.write([record()])
        for text in ("", "[]\n", "{broken\n", '{"schema_version":1,"schema_version":2}\n'):
            with self.subTest(text=text):
                self.index.write_text(text)
                with self.assertRaises(tool.CaptureEvaluationError):
                    tool.evaluate_capture(self.directory, self.config, pad=self.checker())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO validation requires POSIX")
    def test_nonregular_index_is_rejected_without_waiting_for_a_writer(self):
        os.mkfifo(self.directory / "index.jsonl", 0o600)
        with self.assertRaises(tool.CaptureEvaluationError):
            tool.evaluate_capture(self.directory, self.config, pad=self.checker())

    def test_duplicate_frames_images_or_nonincreasing_timestamps_are_rejected(self):
        for field, value in (("frame_id", 10), ("timestamp_ms", 1000), ("timestamp_ms", 999),
                             ("timestamp_ms", True), ("image", "frame-000000.png")):
            with self.subTest(field=field, value=value):
                rows = [record(), record(1)]
                rows[1][field] = value
                self.write(rows)
                pad = self.checker()
                with self.assertRaises(tool.CaptureEvaluationError):
                    tool.evaluate_capture(self.directory, self.config, pad=pad)
                pad.check.assert_not_called()

    def test_ambiguous_missing_or_occluded_association_is_rejected(self):
        modifications = [
            lambda r: r["detections"].append(deepcopy(r["detections"][0])),
            lambda r: r["tracks"][0].update(bbox=[1, 2, 3, 4]),
            lambda r: r["tracks"][0].update(tracking_status="OCCLUDED"),
            lambda r: r["tracks"].append(deepcopy(r["tracks"][0])),
            lambda r: r["liveness"].append(deepcopy(r["liveness"][0])),
            lambda r: r["liveness"][0].update(continuity_epoch=3),
            lambda r: r["liveness"][0].update(live_score=None),
        ]
        for change in modifications:
            row = record()
            change(row)
            with self.subTest(row=row):
                self.write([row])
                with self.assertRaises(tool.CaptureEvaluationError):
                    tool.evaluate_capture(self.directory, self.config, pad=self.checker())

    def test_invalid_png_format_or_out_of_image_detection_is_rejected(self):
        self.write([record()])
        image = self.directory / record()["image"]
        for invalid in (np.zeros((96, 128), np.uint8), np.zeros((96, 128, 4), np.uint8),
                        np.zeros((96, 128, 3), np.uint16)):
            with self.subTest(shape=invalid.shape, dtype=invalid.dtype):
                cv2.imwrite(str(image), invalid)
                with self.assertRaises(tool.CaptureEvaluationError):
                    tool.evaluate_capture(self.directory, self.config, pad=self.checker())
        image.write_bytes(b"not a PNG")
        with self.assertRaises(tool.CaptureEvaluationError):
            tool.evaluate_capture(self.directory, self.config, pad=self.checker())
        row = record()
        row["detections"][0]["bbox"] = [40., 30., 200., 50.]
        row["tracks"][0]["bbox"] = row["detections"][0]["bbox"]
        self.write([row])
        with self.assertRaises(tool.CaptureEvaluationError):
            tool.evaluate_capture(self.directory, self.config, pad=self.checker())

    def test_malformed_new_pad_results_are_rejected_and_uncertain_can_be_unscored(self):
        self.write([record()])
        for result in (PADResult("LIVE", None, "BAD"), PADResult("SPOOF", float("nan"), "BAD"),
                       PADResult("LIVE", 1.1, "BAD"), PADResult("PASSED", .9, "BAD"), object()):
            with self.subTest(result=result), self.assertRaises(tool.CaptureEvaluationError):
                tool.evaluate_capture(self.directory, self.config, pad=self.checker(result))
        report = tool.evaluate_capture(self.directory, self.config,
                                       pad=self.checker(PADResult("UNCERTAIN", None, "INSUFFICIENT_CONTEXT")))
        self.assertEqual(report["reevaluated_scored_count"], 0)
        self.assertIsNone(report["reevaluated_live_score_range"])

    def test_cli_writes_new_private_report_and_refuses_overwrite_before_evaluation(self):
        self.write([record()])
        report = tool.evaluate_capture(self.directory, self.config, pad=self.checker())
        with (patch.object(tool, "load_config", return_value=self.config),
              patch.object(tool, "evaluate_capture", return_value=report),
              redirect_stdout(io.StringIO()) as output):
            self.assertEqual(tool.main([str(self.directory)]), 0)
        destination = Path(json.loads(output.getvalue())["output"])
        self.assertEqual(destination.parent, self.directory)
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
        self.assertEqual(json.loads(destination.read_text()), report)
        before = destination.read_bytes()
        with (patch.object(tool, "load_config", return_value=self.config),
              patch.object(tool, "evaluate_capture") as evaluate,
              redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO())):
            self.assertEqual(tool.main([str(self.directory), "--output", str(destination)]), 1)
        evaluate.assert_not_called()
        self.assertEqual(destination.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
