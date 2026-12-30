from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from src.camera.base import CameraError
from src.config import load_config
from src.core.types import Frame
from src.event_log import EventLog, write_json
from src.session import run_capture


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class FakeSource:
    def __init__(self, clock, fail_at=None, open_error=False):
        self.clock = clock
        self.fail_at = fail_at
        self.open_error = open_error
        self.reads = 0
        self.closed = False

    def open(self):
        if self.open_error:
            raise CameraError("no camera")

    def info(self):
        return {"source": "SYNTHETIC_TEST_ONLY"}

    def read(self):
        if self.reads == self.fail_at:
            raise CameraError("camera disconnected")
        self.clock.now += .125
        self.reads += 1
        return Frame(self.reads - 1, int(self.clock.now * 1000), np.zeros((24, 32, 3), dtype=np.uint8))

    def close(self):
        self.closed = True


class SessionTests(unittest.TestCase):
    def run_session(self, *, source_options=None, ui_factory=None):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.log_path = Path(self.temp.name) / "session.jsonl"
        self.clock = FakeClock()
        self.source = FakeSource(self.clock, **(source_options or {}))
        config = replace(load_config(), warmup_frames=2)
        with EventLog(self.log_path) as log:
            return run_capture(config, 1, ui_factory is not None, log,
                               source_factory=lambda **_: self.source,
                               ui_factory=ui_factory, clock=self.clock)

    def test_warmup_excluded_and_measured_values_have_correct_denominators(self):
        report = self.run_session()
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["warmup_frames_read"], 2)
        self.assertEqual(report["frames_read"], 8)
        self.assertEqual(report["measured_seconds"], 1)
        self.assertEqual(report["measured_fps"], 8)
        self.assertEqual(report["actual_frame_sizes"], [[32, 24]])
        self.assertEqual(report["read_latency_ms"], {"p50": 125, "p95": 125})
        self.assertTrue(self.source.closed)
        records = [json.loads(line) for line in self.log_path.read_text().splitlines()]
        self.assertEqual(records[-1]["event"], "session_end")
        self.assertTrue(all(record["decision"] == "DENY" for record in records))
        self.assertEqual(report["commands_emitted"], 0)

    def test_missing_camera_has_null_metrics_and_failed_audit(self):
        report = self.run_session(source_options={"open_error": True})
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["frames_read"], 0)
        self.assertIsNone(report["measured_fps"])
        self.assertIsNone(report["read_latency_ms"]["p95"])
        self.assertTrue(self.source.closed)
        self.assertIn("no camera", report["errors"][0])

    def test_disconnect_does_not_reuse_frame_or_claim_success(self):
        report = self.run_session(source_options={"fail_at": 4})
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["frames_read"], 2)
        self.assertEqual(self.source.reads, 4)
        self.assertTrue(self.source.closed)

    def test_ui_error_releases_both_resources(self):
        class FailingUI:
            closed = False

            def __init__(self, *_):
                pass

            def show(self, *_):
                raise RuntimeError("display failed")

            def close(self):
                FailingUI.closed = True

        report = self.run_session(ui_factory=FailingUI)
        self.assertEqual(report["status"], "failed")
        self.assertTrue(self.source.closed)
        self.assertTrue(FailingUI.closed)

    def test_closed_window_stops_as_user_exit_and_releases_camera(self):
        class ClosedUI:
            closed = False

            def __init__(self, *_):
                pass

            def show(self, *_):
                return False

            def close(self):
                ClosedUI.closed = True

        report = self.run_session(ui_factory=ClosedUI)
        self.assertEqual(report["status"], "stopped_by_user")
        self.assertEqual(report["frames_read"], 1)
        self.assertEqual(report["errors"], [])
        self.assertTrue(self.source.closed)
        self.assertTrue(ClosedUI.closed)
        self.assertEqual(report["auth_status"], "LOCKED")
        self.assertEqual(report["commands_emitted"], 0)

    def test_keyboard_interrupt_closes_resources_and_keeps_locked(self):
        class InterruptedUI:
            def __init__(self, *_):
                pass

            def show(self, *_):
                raise KeyboardInterrupt

            def close(self):
                pass

        report = self.run_session(ui_factory=InterruptedUI)
        self.assertEqual(report["status"], "interrupted")
        self.assertEqual(report["auth_status"], "LOCKED")
        self.assertTrue(self.source.closed)

    def test_output_does_not_overwrite_previous_experiment(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            write_json(path, {"status": "failed"})
            with self.assertRaises(FileExistsError):
                write_json(path, {"status": "completed"})
            self.assertEqual(json.loads(path.read_text())["status"], "failed")


if __name__ == "__main__":
    unittest.main()
