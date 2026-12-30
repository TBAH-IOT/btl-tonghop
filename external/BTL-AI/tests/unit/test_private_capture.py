"""Private capture uses synthetic images and temporary directories only."""

from dataclasses import replace
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, TrackIdentity, TrackLiveness
from src.private_capture import PrivateCaptureError, PrivateFrameCapture


class PrivateFrameCaptureTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "private/session-frames"
        self.image = np.arange(30 * 40 * 3, dtype=np.uint8).reshape((30, 40, 3))
        self.face = FaceDetection((5, 5, 20, 25), .95, landmarks=((1, 2),) * 5, blur_score=123)
        self.track = FaceTrack(1, self.face.bbox, .95, "GOOD", (), 0)
        self.identity = TrackIdentity(1, 0, "member_001", .8, "MATCHED", 5)
        self.live = TrackLiveness(1, 0, passive_status="LIVE", live_score=.95)
        self.analysis = FaceAnalysis((self.face,), (self.track,), (self.identity,), stage=3, liveness=(self.live,))

    def capture(self, **kwargs):
        result = PrivateFrameCapture(self.directory, test_case="synthetic_test", **kwargs)
        self.addCleanup(result.close)
        return result

    def records(self):
        return [json.loads(line) for line in (self.directory / "index.jsonl").read_text().splitlines()]

    def test_saves_original_full_bgr_png_and_only_required_metadata(self):
        capture = self.capture()
        before = self.image.copy()
        self.assertTrue(capture.consider(Frame(17, 1000, self.image), self.analysis))
        capture.close()
        [record] = self.records()
        self.assertEqual(record["schema_version"], 1)
        self.assertEqual((record["image"], record["frame_id"], record["timestamp_ms"]), ("frame-000000.png", 17, 1000))
        saved = cv2.imread(str(self.directory / record["image"]))
        np.testing.assert_array_equal(saved, before)
        np.testing.assert_array_equal(self.image, before)
        self.assertEqual(record["detections"][0]["bbox"], list(self.face.bbox))
        self.assertEqual(set(record["detections"][0]), {"bbox", "confidence", "quality_status", "quality_reasons", "blur_score"})
        self.assertEqual(set(record["tracks"][0]), {"track_id", "continuity_epoch", "bbox", "tracking_status"})
        self.assertEqual(record["identities"][0]["identity"], "member_001")
        self.assertEqual(record["liveness"][0]["live_score"], .95)
        self.assertNotIn("landmarks", json.dumps(record))
        self.assertNotIn("embedding", json.dumps(record))
        self.assertEqual(capture.info()["frames_saved"], 1)

    def test_any_pad_outcome_is_selected_independently_of_test_label(self):
        capture = self.capture()
        for index, status in enumerate(("LIVE", "SPOOF", "UNCERTAIN")):
            analysis = replace(self.analysis, liveness=(replace(self.live, passive_status=status, live_score=.1 * index),))
            self.assertTrue(capture.consider(Frame(index, index * 500, self.image), analysis))
        self.assertEqual(capture.info()["frames_saved"], 3)

    def test_no_pad_score_does_not_write_png_or_consume_sampling_interval(self):
        capture = self.capture()
        analysis = replace(self.analysis, liveness=(replace(self.live, live_score=None),))
        self.assertFalse(capture.consider(Frame(0, 0, self.image), analysis))
        self.assertTrue(capture.consider(Frame(1, 1, self.image), self.analysis))
        self.assertEqual(capture.info()["frames_saved"], 1)
        self.assertEqual(len(list(self.directory.glob("frame-*.png"))), 1)

    def test_limits_maximum_samples_and_timestamp_interval(self):
        capture = self.capture(max_frames=2)
        self.assertTrue(capture.consider(Frame(0, 0, self.image), self.analysis))
        self.assertFalse(capture.consider(Frame(1, 499, self.image), self.analysis))
        self.assertTrue(capture.consider(Frame(2, 500, self.image), self.analysis))
        self.assertFalse(capture.consider(Frame(3, 1000, self.image), self.analysis))
        self.assertEqual(capture.info()["frames_saved"], 2)
        self.assertEqual([row["timestamp_ms"] for row in self.records()], [0, 500])

    def test_private_permissions_and_unique_directory_refuse_overwrite(self):
        capture = self.capture()
        capture.consider(Frame(0, 0, self.image), self.analysis)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.directory.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(capture.index_path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((self.directory / "frame-000000.png").stat().st_mode), 0o600)
        with self.assertRaisesRegex(PrivateCaptureError, "new private capture"):
            PrivateFrameCapture(self.directory, test_case="another")
        self.assertEqual(capture.info()["frames_saved"], 1)

    def test_false_or_empty_writer_fails_closes_and_cleans_images(self):
        for writer in (Mock(return_value=False), Mock(return_value=True)):
            with self.subTest(writer_result=writer.return_value):
                target = self.directory / str(id(writer))
                capture = PrivateFrameCapture(target, test_case="synthetic", writer=writer)
                with self.assertRaisesRegex(PrivateCaptureError, "writer"):
                    capture.consider(Frame(0, 0, self.image), self.analysis)
                self.assertEqual(list(target.glob("*.png")), [])
                self.assertEqual(capture.info()["frames_saved"], 0)
                with self.assertRaisesRegex(PrivateCaptureError, "closed"):
                    capture.consider(Frame(1, 500, self.image), self.analysis)
                capture.close()

    def test_writer_receives_private_temporary_png_and_cannot_modify_source_frame(self):
        def writer(path, image):
            self.assertTrue(path.endswith(".png"))
            self.assertEqual(stat.S_IMODE(Path(path).stat().st_mode), 0o600)
            self.assertFalse(np.shares_memory(image, self.image))
            result = cv2.imwrite(path, image)
            image[:] = 0
            return result

        capture = self.capture(writer=writer)
        original = self.image.copy()
        capture.consider(Frame(0, 0, self.image), self.analysis)
        np.testing.assert_array_equal(self.image, original)
        np.testing.assert_array_equal(cv2.imread(str(self.directory / "frame-000000.png")), original)

    def test_index_io_failure_removes_published_png_and_preserves_previous_rows(self):
        capture = self.capture()
        capture.consider(Frame(0, 0, self.image), self.analysis)
        previous = capture.index_path.read_text()
        real_index = capture._index
        capture._index = Mock(wraps=real_index)
        capture._index.write.side_effect = OSError("disk full")
        with self.assertRaisesRegex(PrivateCaptureError, "recording failed"):
            capture.consider(Frame(1, 500, self.image), self.analysis)
        self.assertEqual(capture.index_path.read_text(), previous)
        self.assertEqual([path.name for path in self.directory.glob("*.png")], ["frame-000000.png"])
        self.assertEqual(capture.info()["frames_saved"], 1)
        self.assertTrue(real_index.closed)

    def test_invalid_frame_metadata_or_backwards_timestamp_fails_closed(self):
        cases = [
            (Frame(0, 0, np.zeros((10, 10), np.uint8)), self.analysis),
            (Frame(0, 0, self.image.astype(np.float32)), self.analysis),
            (Frame(0, -1, self.image), self.analysis),
            (Frame(0, 0, self.image), replace(self.analysis, liveness=(replace(self.live, live_score=float("nan")),))),
            (Frame(0, 0, self.image), replace(self.analysis, detections=(replace(self.face, blur_score=float("inf")),))),
            (Frame(0, 0, self.image), replace(self.analysis, identities=(replace(self.identity, score=np.ones(128)),))),
        ]
        for index, (frame, analysis) in enumerate(cases):
            with self.subTest(index=index):
                capture = PrivateFrameCapture(self.directory / str(index), test_case="synthetic")
                with self.assertRaises(PrivateCaptureError):
                    capture.consider(frame, analysis)
                self.assertEqual(capture.info()["frames_saved"], 0)
                capture.close()
        capture = PrivateFrameCapture(self.directory / "backwards", test_case="synthetic")
        self.addCleanup(capture.close)
        capture.consider(Frame(0, 1000, self.image), self.analysis)
        with self.assertRaisesRegex(PrivateCaptureError, "backwards"):
            capture.consider(Frame(1, 999, self.image), self.analysis)

    def test_close_is_idempotent_and_rejects_later_consider(self):
        capture = self.capture()
        capture.close()
        capture.close()
        self.assertTrue(capture.info()["enabled"])
        with self.assertRaisesRegex(PrivateCaptureError, "closed"):
            capture.consider(Frame(0, 0, self.image), self.analysis)

    def test_duplicate_frame_id_at_a_later_timestamp_cannot_be_recorded_twice(self):
        capture = self.capture()
        capture.consider(Frame(7, 0, self.image), self.analysis)
        with self.assertRaisesRegex(PrivateCaptureError, "frame IDs must strictly increase"):
            capture.consider(Frame(7, 500, self.image), self.analysis)
        self.assertEqual(capture.info()["frames_saved"], 1)
        self.assertEqual([row["frame_id"] for row in self.records()], [7])

    def test_image_publish_io_failure_cleans_temporary_and_closes_index(self):
        capture = self.capture()
        with patch("src.private_capture.os.link", side_effect=OSError("publish denied")):
            with self.assertRaisesRegex(PrivateCaptureError, "recording failed"):
                capture.consider(Frame(0, 0, self.image), self.analysis)
        self.assertEqual(list(self.directory.glob("*.png")), [])
        self.assertEqual(self.records(), [])
        self.assertTrue(capture._index.closed)

    def test_directory_creation_io_failure_is_readable(self):
        with patch.object(Path, "mkdir", side_effect=PermissionError("permission denied")):
            with self.assertRaisesRegex(PrivateCaptureError, "new private capture"):
                PrivateFrameCapture(self.directory, test_case="synthetic")
        self.assertFalse(self.directory.exists())

    def test_invalid_capture_bounds_do_not_create_directory(self):
        for kwargs in ({"max_frames": 0}, {"max_frames": 61}, {"max_frames": True}, {"min_interval_ms": 499}, {"writer": 7}):
            with self.subTest(kwargs=kwargs), self.assertRaises(PrivateCaptureError):
                PrivateFrameCapture(self.directory, test_case="synthetic", **kwargs)
            self.assertFalse(self.directory.exists())


if __name__ == "__main__":
    unittest.main()
