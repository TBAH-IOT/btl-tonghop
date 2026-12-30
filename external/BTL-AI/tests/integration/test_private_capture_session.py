"""Explicit diagnostic capture is private, optional and never authorizes control."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import cv2
import numpy as np

from src.config import DEFAULT_LIVENESS_CONFIG, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, TrackIdentity, TrackLiveness
from src.event_log import EventLog
from src.session import run_capture
from tests.integration.test_session import FakeClock, FakeSource


class ScoredPipeline:
    def process(self, frame):
        face = FaceDetection((2, 2, 18, 20), .99)
        track = FaceTrack(1, face.bbox, .99, "GOOD", (), frame.timestamp_ms)
        identity = TrackIdentity(1, 0, "member_001", .9, "MATCHED", 5)
        live = TrackLiveness(1, 0, "SPOOF", "SPOOF", .01,
                             "CANCELLED", "", "SPOOF_THRESHOLD_MET")
        return FaceAnalysis((face,), (track,), (identity,), stage=3, liveness=(live,))


class PrivateCaptureSessionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.clock = FakeClock()
        self.source = FakeSource(self.clock)
        self.config = replace(load_config(DEFAULT_LIVENESS_CONFIG), warmup_frames=0)

    def run_session(self, directory=None, factory=None):
        with EventLog(self.root / "session.jsonl", stage=3) as log:
            return run_capture(self.config, 1, False, log,
                               source_factory=lambda **_: self.source, clock=self.clock,
                               pipeline_factory=lambda _: ScoredPipeline(), test_case="replay_video",
                               capture_directory=directory, capture_factory=factory)

    def test_capture_is_disabled_by_default(self):
        factory = Mock(side_effect=AssertionError("must not create a recorder"))
        report = self.run_session(factory=factory)
        self.assertEqual(report["status"], "completed")
        self.assertNotIn("private_capture", report)
        factory.assert_not_called()
        self.assertEqual(list(self.root.glob("*.png")), [])

    def test_explicit_capture_saves_bounded_original_frames_and_no_authority(self):
        directory = self.root / "capture"
        report = self.run_session(directory)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["private_capture"]["frames_saved"], 2)
        pictures = sorted(directory.glob("*.png"))
        self.assertEqual(len(pictures), 2)
        for path in pictures:
            np.testing.assert_array_equal(cv2.imread(str(path)), np.zeros((24, 32, 3), np.uint8))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        rows = [json.loads(line) for line in (directory / "index.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["test_case"] == "replay_video" for row in rows))
        self.assertTrue(self.source.closed)
        self.assertEqual(report["auth_status"], "LOCKED")
        self.assertEqual(report["commands_emitted"], 0)

    def test_capture_failure_stops_and_releases_camera_and_recorder(self):
        capture = Mock()
        capture.info.return_value = {"enabled": True, "frames_saved": 0}
        capture.consider.side_effect = OSError("disk full")
        report = self.run_session(self.root / "capture", lambda *args, **kwargs: capture)
        self.assertEqual(report["status"], "failed")
        self.assertTrue(any("disk full" in error for error in report["errors"]))
        self.assertTrue(self.source.closed)
        capture.close.assert_called_once()
        self.assertEqual(report["commands_emitted"], 0)

    def test_capture_cleanup_failure_does_not_claim_completed(self):
        capture = Mock()
        capture.info.return_value = {"enabled": True, "frames_saved": 0}
        capture.consider.return_value = False
        capture.close.side_effect = OSError("flush failed")
        report = self.run_session(self.root / "capture", lambda *args, **kwargs: capture)
        self.assertEqual(report["status"], "failed")
        self.assertTrue(any("flush failed" in error for error in report["errors"]))
        self.assertTrue(self.source.closed)
        self.assertEqual(report["commands_emitted"], 0)


if __name__ == "__main__":
    unittest.main()
