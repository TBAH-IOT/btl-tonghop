"""PAD input capture uses synthetic tensors and isolated temporary stores only."""

import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from evaluation.pad_crop_capture import CropCapture, CropCaptureError, delete_capture
from src.core.types import FaceDetection, PADResult
from src.vision.passive_pad import PassivePAD


class FakeNet:
    def __init__(self):
        self.score = .97
        self.inputs = []
        self.fail = False
        self.mutate_input = False

    def setInput(self, blob):
        self.inputs.append(blob.copy())
        if self.mutate_input:
            blob[:] = 0

    def forward(self):
        if self.fail:
            raise RuntimeError("EXAMPLE_ONLY inference failure")
        return self.score


class FakePAD(PassivePAD):
    def __init__(self):
        self._net = FakeNet()
        self.blob = np.arange(3 * 80 * 80, dtype=np.uint8).reshape(1, 3, 80, 80).astype(np.float32)
        self.skip = False
        self.live_threshold = .9
        self.spoof_threshold = .2
        self.crop_scale = 2.7
        self.min_crop_scale = 2.0

    def check(self, image, detection):
        if self.skip:
            return PADResult(reason="LOW_QUALITY")
        self._net.setInput(self.blob)
        score = float(self._net.forward())
        label = "LIVE" if score >= .9 else "SPOOF" if score <= .2 else "UNCERTAIN"
        return PADResult(label, score, "EXAMPLE_ONLY")


class PADCropCaptureTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run = self.root / "run"
        self.run.mkdir()
        self.numeric = self.run / "frame_predictions.csv"
        self.numeric.write_text("EXAMPLE_ONLY numeric journal\n", encoding="utf-8")
        self.face = FaceDetection((20, 20, 60, 70), .99, blur_score=100.)
        self.image = np.zeros((120, 160, 3), np.uint8)

    def capture(self, **kwargs):
        capture = CropCapture(self.run, run_id="EXAMPLE_RUN", trial_id="EXAMPLE_TRIAL",
                              consent=kwargs.pop("consent", True), **kwargs)
        self.addCleanup(capture.close)
        return capture

    def row(self, index=0, timestamp=1000, score=.97, **fields):
        label = None if score is None else "LIVE" if score >= .9 else "SPOOF" if score <= .2 else "UNKNOWN"
        row = dict(run_id="EXAMPLE_RUN", trial_id="EXAMPLE_TRIAL", frame_idx=index,
                   timestamp_ms=timestamp, pad_score=score, pad_label=label or "UNKNOWN",
                   reason="EXAMPLE_ONLY", decision_label="UNKNOWN", decision_reason="EXAMPLE_ONLY")
        row.update(fields)
        return row

    def sample(self, capture, pad, *, index=0, timestamp=1000, score=.97):
        # The real runner calls the original check before its numeric on_frame callback.
        self.engine.score = score
        result = pad.check(self.image, self.face)
        self.assertEqual(result.live_score, score)
        return capture.consider(self.row(index, timestamp, score))

    def pair(self, **kwargs):
        self.original_pad = FakePAD()
        self.engine = self.original_pad._net
        capture = self.capture(**kwargs)
        return capture, capture.attach(self.original_pad)

    def manifest(self):
        paths = list((self.run / "crop-captures").glob("crop_*/capture.json"))
        self.assertEqual(len(paths), 1)
        return paths[0], json.loads(paths[0].read_text())

    def assert_no_pngs(self):
        self.assertEqual(list(self.run.rglob("*.png")), [])

    def test_no_consent_leaves_no_capture_files_or_model_side_effects(self):
        before = sorted(str(path.relative_to(self.run)) for path in self.run.rglob("*"))
        pad = FakePAD()
        engine = pad._net
        with self.assertRaises(CropCaptureError):
            self.capture(consent=False)
        result = pad.check(self.image, self.face)
        self.assertEqual(result.live_score, .97)
        self.assertIs(pad._net, engine)
        self.assertEqual(sorted(str(path.relative_to(self.run)) for path in self.run.rglob("*")), before)
        self.assertEqual(self.numeric.read_text(), "EXAMPLE_ONLY numeric journal\n")

    def test_lossless_png_is_exact_input_tensor_not_full_frame(self):
        capture, pad = self.pair()
        original = self.original_pad.blob.copy()
        self.assertTrue(self.sample(capture, pad))
        path, document = self.manifest()
        [record] = document["files"]
        png = path.parent / record["name"]
        decoded = cv2.imread(str(png), cv2.IMREAD_UNCHANGED)
        self.assertEqual(decoded.shape, (80, 80, 3))
        restored = np.ascontiguousarray(decoded.transpose(2, 0, 1)[None], dtype=np.float32)
        np.testing.assert_array_equal(restored, original)
        np.testing.assert_array_equal(self.engine.inputs[0], original)
        np.testing.assert_array_equal(self.original_pad.blob, original)
        self.assertEqual(record["png_sha256"], hashlib.sha256(png.read_bytes()).hexdigest())
        self.assertEqual(record["tensor_sha256"], hashlib.sha256(original.tobytes()).hexdigest())
        self.assertEqual((record["frame_idx"], record["timestamp_ms"], record["live_score"], record["pad_label"]),
                         (0, 1000, .97, "LIVE"))
        self.assertNotIn("embedding", path.read_text())
        self.assertNotIn("base64", path.read_text())
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(png.stat().st_mode), 0o600)

    def test_copy_precedes_engine_mutation_and_predictions_are_unchanged(self):
        capture, pad = self.pair()
        original = self.original_pad.blob.copy()
        self.engine.mutate_input = True
        self.assertTrue(self.sample(capture, pad))
        path, document = self.manifest()
        decoded = cv2.imread(str(path.parent / document["files"][0]["name"]))
        np.testing.assert_array_equal(decoded.transpose(2, 0, 1)[None].astype(np.float32), original)
        self.assertEqual(document["files"][0]["live_score"], .97)

    def test_sampling_limit_and_interval_are_independent_of_score_or_decision(self):
        capture, pad = self.pair(max_frames=3)
        self.assertTrue(self.sample(capture, pad, index=0, timestamp=0, score=.97))
        self.assertFalse(self.sample(capture, pad, index=1, timestamp=499, score=.01))
        self.assertTrue(self.sample(capture, pad, index=2, timestamp=500, score=.01))
        self.assertTrue(self.sample(capture, pad, index=3, timestamp=1000, score=.5))
        self.assertFalse(self.sample(capture, pad, index=4, timestamp=1500, score=.99))
        _, document = self.manifest()
        self.assertEqual([record["live_score"] for record in document["files"]], [.97, .01, .5])
        self.assertEqual([record["timestamp_ms"] for record in document["files"]], [0, 500, 1000])

    def test_unscored_next_check_discards_previous_pending_tensor(self):
        capture, pad = self.pair()
        pad.check(self.image, self.face)
        self.original_pad.skip = True
        self.assertIsNone(pad.check(self.image, self.face).live_score)
        self.assertFalse(capture.consider(self.row(score=None)))
        self.assert_no_pngs()

    def test_failed_forward_cannot_leave_a_phantom_scored_crop(self):
        capture, pad = self.pair()
        self.engine.fail = True
        with self.assertRaises(RuntimeError):
            pad.check(self.image, self.face)
        try:
            saved = capture.consider(self.row())
        except CropCaptureError:
            pass
        else:
            self.assertFalse(saved)
        self.assert_no_pngs()

    def test_explicit_discard_prevents_later_row_using_old_input(self):
        capture, pad = self.pair()
        pad.check(self.image, self.face)
        capture.discard_pending()
        try:
            saved = capture.consider(self.row())
        except CropCaptureError:
            pass
        else:
            self.assertFalse(saved)
        self.assert_no_pngs()

    def test_invalid_tensor_is_never_rounded_normalized_or_saved(self):
        examples = [np.zeros((1, 3, 79, 80), np.float32), np.zeros((1, 3, 80, 80), np.float64)]
        for value in (float("nan"), float("inf"), -.1, 255.1, .5):
            blob = np.zeros((1, 3, 80, 80), np.float32)
            blob[0, 0, 0, 0] = value
            examples.append(blob)
        for index, blob in enumerate(examples):
            with self.subTest(index=index):
                target = self.root / str(index)
                target.mkdir()
                capture = CropCapture(target, run_id="EXAMPLE_RUN", trial_id="EXAMPLE_TRIAL", consent=True)
                self.addCleanup(capture.close)
                original_pad = FakePAD()
                original_pad.blob = blob
                pad = capture.attach(original_pad)
                with self.assertRaises(CropCaptureError):
                    pad.check(self.image, self.face)
                self.assertEqual(list(target.rglob("*.png")), [])

    def test_numeric_row_must_match_current_trial_and_actual_inference_score(self):
        cases = ({"run_id": "OTHER_RUN"}, {"trial_id": "OTHER_TRIAL"},
                 {"pad_score": .01, "pad_label": "SPOOF"}, {"pad_label": "SPOOF"},
                 {"pad_score": float("nan")})
        for index, fields in enumerate(cases):
            with self.subTest(fields=fields):
                target = self.root / ("row-" + str(index))
                target.mkdir()
                capture = CropCapture(target, run_id="EXAMPLE_RUN", trial_id="EXAMPLE_TRIAL", consent=True)
                self.addCleanup(capture.close)
                pad = capture.attach(FakePAD())
                pad.check(self.image, self.face)
                with self.assertRaises(CropCaptureError):
                    capture.consider(self.row(**fields))
                self.assertEqual(list(target.rglob("*.png")), [])

    def test_bounds_are_rejected_before_creating_capture_store(self):
        for options in ({"max_frames": 0}, {"max_frames": 61}, {"max_frames": True},
                        {"min_interval_ms": 499}, {"min_interval_ms": True}, {"consent": "yes"}):
            with self.subTest(options=options), self.assertRaises(CropCaptureError):
                self.capture(**options)
            self.assertFalse((self.run / "crop-captures").exists())

    def saved(self):
        capture, pad = self.pair()
        self.sample(capture, pad)
        capture.close()
        path, document = self.manifest()
        return capture.info()["capture_id"], path, document

    def test_delete_is_idempotent_preserves_numeric_logs_and_manifest(self):
        capture_id, manifest, _ = self.saved()
        before = self.numeric.read_bytes()
        self.assertIsInstance(delete_capture(self.run, capture_id, run_id="EXAMPLE_RUN"), dict)
        self.assert_no_pngs()
        self.assertTrue(manifest.exists())
        self.assertEqual(self.numeric.read_bytes(), before)
        self.assertIsInstance(delete_capture(self.run, capture_id, run_id="EXAMPLE_RUN"), dict)
        self.assertEqual(self.numeric.read_bytes(), before)

    def test_delete_rejects_invalid_capture_ids_and_wrong_run_owner(self):
        capture_id, manifest, document = self.saved()
        for value in ("../other", "/tmp/other", "", ".", "crop_" + "g" * 32):
            with self.subTest(value=value), self.assertRaises(CropCaptureError):
                delete_capture(self.run, value, run_id="EXAMPLE_RUN")
        with self.assertRaises(CropCaptureError):
            delete_capture(self.run, capture_id, run_id="WRONG_RUN")
        self.assertTrue((manifest.parent / document["files"][0]["name"]).exists())

    def test_delete_rejects_manifest_path_traversal_without_touching_outside_file(self):
        capture_id, manifest, document = self.saved()
        outside = self.run / "outside.png"
        outside.write_bytes(b"EXAMPLE_ONLY outside file")
        document["files"][0]["name"] = "../../outside.png"
        document["files"][0]["png_sha256"] = hashlib.sha256(outside.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(document))
        with self.assertRaises(CropCaptureError):
            delete_capture(self.run, capture_id, run_id="EXAMPLE_RUN")
        self.assertEqual(outside.read_bytes(), b"EXAMPLE_ONLY outside file")

    def test_delete_rejects_modified_png(self):
        capture_id, manifest, document = self.saved()
        png = manifest.parent / document["files"][0]["name"]
        png.write_bytes(png.read_bytes() + b"EXAMPLE_ONLY tamper")
        with self.assertRaises(CropCaptureError):
            delete_capture(self.run, capture_id, run_id="EXAMPLE_RUN")
        self.assertTrue(png.exists())

    def test_delete_rejects_symlinked_manifest(self):
        capture_id, manifest, _ = self.saved()
        outside = self.root / "outside-manifest.json"
        original = manifest.read_bytes()
        outside.write_bytes(original)
        manifest.unlink()
        manifest.symlink_to(outside)
        with self.assertRaises(CropCaptureError):
            delete_capture(self.run, capture_id, run_id="EXAMPLE_RUN")
        self.assertEqual(outside.read_bytes(), original)

    def test_delete_rejects_png_symlink_and_hardlink(self):
        for link_type in ("symlink", "hardlink"):
            with self.subTest(link_type=link_type):
                temporary = tempfile.TemporaryDirectory()
                self.addCleanup(temporary.cleanup)
                old_run = self.run
                self.run = Path(temporary.name)
                try:
                    capture_id, manifest, document = self.saved()
                    png = manifest.parent / document["files"][0]["name"]
                    outside = self.root / (link_type + "-outside.png")
                    original = png.read_bytes()
                    outside.write_bytes(original)
                    png.unlink()
                    if link_type == "symlink":
                        png.symlink_to(outside)
                    else:
                        os.link(outside, png)
                    with self.assertRaises(CropCaptureError):
                        delete_capture(self.run, capture_id, run_id="EXAMPLE_RUN")
                    self.assertEqual(outside.read_bytes(), original)
                finally:
                    self.run = old_run

    def test_capture_rejects_symlinked_store_parent(self):
        outside = self.root / "outside-store"
        outside.mkdir()
        (self.run / "crop-captures").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(CropCaptureError):
            self.capture()
        self.assertEqual(list(outside.iterdir()), [])

    def test_active_capture_stays_inside_pinned_directory_if_run_path_is_replaced(self):
        capture, pad = self.pair()
        pinned = self.root / "pinned-run"
        outside = self.root / "outside-replacement"
        outside.mkdir()
        self.run.rename(pinned)
        self.run.symlink_to(outside, target_is_directory=True)
        self.assertTrue(self.sample(capture, pad))
        self.assertEqual(list(outside.iterdir()), [])
        stored = pinned / "crop-captures" / capture.info()["capture_id"]
        self.assertEqual(len(list(stored.glob("*.png"))), 1)

    def test_delete_never_follows_run_path_swapped_after_directory_open(self):
        import evaluation.pad_crop_capture as module

        capture_id, manifest, document = self.saved()
        filename = document["files"][0]["name"]
        outside = self.root / "outside-deletion"
        decoy = outside / "crop-captures" / capture_id / filename
        decoy.parent.mkdir(parents=True)
        decoy.write_bytes(b"EXAMPLE_ONLY outside file must survive")
        pinned = self.root / "pinned-delete-run"
        original_read = module._read_bytes
        switched = False

        def swap_after_read(fd, name, *args, **kwargs):
            nonlocal switched
            data = original_read(fd, name, *args, **kwargs)
            if name == "store.json" and not switched:
                switched = True
                self.run.rename(pinned)
                self.run.symlink_to(outside, target_is_directory=True)
            return data

        with patch.object(module, "_read_bytes", side_effect=swap_after_read):
            result = delete_capture(self.run, capture_id, run_id="EXAMPLE_RUN")
        self.assertTrue(switched)
        self.assertEqual(result["state"], "DELETED")
        self.assertEqual(decoy.read_bytes(), b"EXAMPLE_ONLY outside file must survive")
        self.assertFalse((pinned / "crop-captures" / capture_id / filename).exists())

    def test_delete_refuses_unknown_file_instead_of_recursively_removing_it(self):
        capture_id, manifest, document = self.saved()
        foreign = manifest.parent / "personal.png"
        foreign.write_bytes(b"EXAMPLE_ONLY unowned file")
        with self.assertRaises(CropCaptureError):
            delete_capture(self.run, capture_id, run_id="EXAMPLE_RUN")
        self.assertEqual(foreign.read_bytes(), b"EXAMPLE_ONLY unowned file")
        self.assertTrue((manifest.parent / document["files"][0]["name"]).exists())


if __name__ == "__main__":
    unittest.main()
