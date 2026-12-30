"""Aggregate tracker diagnostics from synthetic log files, without images."""

import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from src.config import TrackerConfig
from src.vision.tracker import FaceTracker
from tools import replay_tracks


def logged_track(track_id=17, bbox=None, reasons=None, status="ACTIVE"):
    return {
        "track_id": track_id,
        "bbox": [10, 10, 40, 40] if bbox is None else bbox,
        "confidence": 0.95,
        "quality_status": "UNCERTAIN",
        "quality_reasons": [] if reasons is None else reasons,
        "tracking_status": status,
    }


def face_frame(timestamp=100, tracks=None, detected_faces=1):
    return {
        "event": "face_frame", "timestamp_ms": timestamp,
        "detected_faces": detected_faces,
        "tracks": [logged_track()] if tracks is None else tracks,
    }


class ReplayTracksTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.source = self.directory / "synthetic-session.jsonl"
        self.config = TrackerConfig(min_iou=0.3, ambiguity_margin=0.1, max_missing_ms=200)

    def write_records(self, records):
        self.source.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")

    def test_reconstructs_observations_and_reports_aggregate_ids_without_geometry(self):
        self.write_records([
            {"event": "session_start"},
            face_frame(tracks=[
                logged_track(reasons=["AMBIGUOUS_ASSOCIATION", "REAUTH_REQUIRED"]),
                {"track_id": 99, "tracking_status": "OCCLUDED"},
            ]),
            face_frame(timestamp=120, tracks=[logged_track(
                track_id=18, bbox=[11, 10, 41, 40],
                reasons=["LOW_CONFIDENCE", "TRACK_RECOVERED", "TRACK_MISSING"], status="REACQUIRED",
            )]),
            {"event": "session_end"},
        ])
        recording_tracker = Mock(wraps=FaceTracker(self.config))
        with patch("tools.replay_tracks.FaceTracker", return_value=recording_tracker):
            report = replay_tracks.replay_log(self.source, self.config)
        first, second = recording_tracker.update.call_args_list
        self.assertEqual(first.args[1], 100)
        self.assertEqual(second.args[1], 120)
        self.assertEqual(len(first.args[0]), 1)
        self.assertEqual(first.args[0][0].bbox, (10, 10, 40, 40))
        self.assertEqual(first.args[0][0].confidence, 0.95)
        self.assertEqual(first.args[0][0].quality_status, "GOOD")
        self.assertEqual(first.args[0][0].quality_reasons, ())
        self.assertEqual(second.args[0][0].quality_status, "UNCERTAIN")
        self.assertEqual(second.args[0][0].quality_reasons, ("LOW_CONFIDENCE",))
        self.assertTrue(report["is_replay"])
        self.assertEqual(report["face_frame_count"], 2)
        self.assertEqual(report["total_detections"], 2)
        self.assertEqual(report["logged_unique_visible_ids"], [17, 18])
        self.assertEqual(report["logged_unique_visible_id_count"], 2)
        self.assertEqual(report["replay_unique_visible_ids"], [1])
        self.assertEqual(report["replay_unique_visible_id_count"], 1)
        self.assertEqual(report["max_observed_faces"], 1)
        self.assertEqual(report["reacquired_events"], 0)
        serialized = json.dumps(report)
        for raw_field in ("bbox", "landmarks", "confidence", "quality_reasons", "timestamp_ms"):
            self.assertNotIn(raw_field, serialized)
        self.assertIn("no ground truth", report["interpretation"])

    def test_counts_reacquired_visible_tracks_and_excludes_retained_ids(self):
        self.write_records([face_frame(), face_frame(timestamp=120)])
        tracker = Mock()
        tracker.update.side_effect = [
            [SimpleNamespace(track_id=1, tracking_status="ACTIVE")],
            [SimpleNamespace(track_id=1, tracking_status="REACQUIRED"),
             SimpleNamespace(track_id=2, tracking_status="OCCLUDED")],
        ]
        with patch("tools.replay_tracks.FaceTracker", return_value=tracker):
            report = replay_tracks.replay_log(self.source, self.config)
        self.assertEqual(report["reacquired_events"], 1)
        self.assertEqual(report["replay_unique_visible_ids"], [1])

    def test_observed_count_must_equal_logged_detection_count(self):
        self.write_records([face_frame(tracks=[logged_track(), logged_track(99, status="OCCLUDED")], detected_faces=2)])
        with self.assertRaisesRegex(replay_tracks.ReplayError, "không khớp detected_faces"):
            replay_tracks.replay_log(self.source, self.config)

    def test_rejects_missing_or_malformed_observed_geometry(self):
        malformed = []
        missing = logged_track()
        del missing["bbox"]
        malformed.append(missing)
        for bbox in ([1, 2, 3], [1, 2, 1, 4], [1, 2, float("nan"), 4], [1, 2, True, 4]):
            malformed.append(logged_track(bbox=bbox))
        bad_confidence = logged_track()
        bad_confidence["confidence"] = 1.2
        malformed.append(bad_confidence)
        for track in malformed:
            with self.subTest(track=track):
                self.write_records([face_frame(tracks=[track])])
                with self.assertRaises(replay_tracks.ReplayError):
                    replay_tracks.replay_log(self.source, self.config)

    def test_rejects_empty_log_and_log_without_face_frames(self):
        for records in ([], [{"event": "session_start"}, {"event": "session_end"}]):
            with self.subTest(records=records):
                self.write_records(records)
                with self.assertRaisesRegex(replay_tracks.ReplayError, "không có bản ghi face_frame"):
                    replay_tracks.replay_log(self.source, self.config)

    def test_rejects_malformed_json_and_backwards_timestamps(self):
        self.source.write_text('{"event":\n', encoding="utf-8")
        with self.assertRaisesRegex(replay_tracks.ReplayError, "Dòng 1: JSON không hợp lệ"):
            replay_tracks.replay_log(self.source, self.config)
        self.write_records([face_frame(timestamp=100), face_frame(timestamp=99)])
        with self.assertRaisesRegex(replay_tracks.ReplayError, "Dòng 2:.*backwards"):
            replay_tracks.replay_log(self.source, self.config)

    def test_cli_prints_json_and_writes_new_report(self):
        self.write_records([face_frame()])
        destination = self.directory / "reports/replay.json"
        app_config = SimpleNamespace(stage=1, tracker=self.config)
        with patch("tools.replay_tracks.load_config", return_value=app_config), patch("sys.stdout", new_callable=io.StringIO) as output:
            status = replay_tracks.main([str(self.source), "--output", str(destination)])
        self.assertEqual(status, 0)
        report = json.loads(output.getvalue())
        self.assertTrue(report["is_replay"])
        self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), report)

    def test_cli_refuses_output_overwrite_and_preserves_existing_file(self):
        self.write_records([face_frame()])
        destination = self.directory / "existing.json"
        destination.write_text("previous report", encoding="utf-8")
        app_config = SimpleNamespace(stage=1, tracker=self.config)
        with patch("tools.replay_tracks.load_config", return_value=app_config), patch("sys.stderr", new_callable=io.StringIO) as error, patch("sys.stdout", new_callable=io.StringIO) as output:
            status = replay_tracks.main([str(self.source), "--output", str(destination)])
        self.assertEqual(status, 1)
        self.assertIn("Lỗi replay", error.getvalue())
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(destination.read_text(encoding="utf-8"), "previous report")


if __name__ == "__main__":
    unittest.main()
