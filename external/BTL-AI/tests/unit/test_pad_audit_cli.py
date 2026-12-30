"""EXAMPLE_ONLY CLI routing/persistence with no model load or physical camera."""

from dataclasses import asdict
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from evaluation.pad_audit_cli import main
from evaluation.pad_crop_capture import CropCapture, inspect_capture
from evaluation.pad_distance_audit import check_distance
from evaluation.pad_metrics import load_trials
from evaluation.pad_protocol import plan_run, read_json, write_json
from src.config import DEFAULT_LIVENESS_CONFIG, ROOT
from src.core.types import FaceDetection, FaceTrack
from src.vision.temporal_decision import TemporalConfig, TemporalDecision
from tests.unit.test_pad_crop_capture import FakePAD


def fingerprint_example(_):
    return dict(config_path=str(DEFAULT_LIVENESS_CONFIG), decision_policy="last_frame_v1",
                version="EXAMPLE_ONLY_CLI", pad=dict(live_threshold=.9, spoof_threshold=.2))


class PADAuditCLITests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run = self.root / "distance"
        patcher = patch("evaluation.pad_protocol.fingerprint", side_effect=fingerprint_example)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.face = FaceDetection((60, 40, 120, 110), .99, blur_score=120.)
        self.image = np.zeros((160, 200, 3), np.uint8)

    def cli(self, *arguments):
        with patch("sys.stdout", new_callable=io.StringIO) as output, \
                patch("sys.stderr", new_callable=io.StringIO) as errors:
            result = main(list(arguments))
        self.output, self.errors = output.getvalue(), errors.getvalue()
        return result

    def plan(self, directory=None):
        directory = directory or self.run
        self.assertEqual(self.cli("plan-distance", "--output", str(directory)), 0, self.errors)
        return check_distance(directory)

    def fixture(self, spec, count=5):
        config, _ = check_distance(self.run, runtime=False)
        settings = config["optimization"]["settings"]
        engine = TemporalDecision(TemporalConfig(**settings["temporal"]))
        rows = []
        for index, timestamp in enumerate((100, 225, 350, 600, 850)[:count]):
            decision_time = timestamp + 20
            result = engine.update(decision_time, "LIVE", score=.97, face_count=1,
                                   track_key=(1, 0), quality_good=True, reason="LIVE_THRESHOLD_MET")
            track = FaceTrack(1, self.face.bbox, .99, "GOOD", (), timestamp)
            face_info = dict(bbox_original=list(self.face.bbox), confidence=.99, blur_score=120.,
                             quality_status="GOOD", quality_reasons=[], face_size_original=[60., 70.],
                             context_status="AVAILABLE", effective_crop_scale=[2.2, 2.2],
                             effective_crop_xyxy=[24., 0., 156., 154.], guidance=[])
            diagnostics = dict(
                quality=dict(detection=dict(faces=[face_info], retries=[]), check=face_info),
                tracks=[asdict(track)], selected_tracking_status="ACTIVE", frame_age_ms=20,
                temporal_input=dict(label="LIVE", score=.97, quality_good=True, track_key=[1, 0],
                                    invalidate_reason=None, spoof_veto_only=False),
            )
            rows.append(dict(
                run_id=spec["run_id"], trial_id=spec["trial_id"], frame_idx=index,
                timestamp_ms=timestamp, face_detected=True, pad_score=.97, pad_label="LIVE",
                inference_ms=1., pipeline_ms=3., face_count=1, reason="LIVE_THRESHOLD_MET",
                decision_label=result.status, decision_reason=result.reason,
                ever_accepted_live=result.ever_accepted_live, face_track_id=1, continuity_epoch=0,
                quality_json=json.dumps(diagnostics), decision_ms=.1, decision_timestamp_ms=decision_time,
            ))
        finish_ms = rows[-1]["decision_timestamp_ms"] + 20
        final = engine.finish(finish_ms)
        trial = {key: value for key, value in spec.items() if key != "duration_seconds"}
        trial.update(start_time="2026-11-04T00:00:00+00:00", end_time="2026-11-04T00:00:08+00:00",
                     final_decision=final.status, ever_accepted_live=final.ever_accepted_live,
                     valid_processed=final.status in ("LIVE", "SPOOF"), decision_latency_ms=8000,
                     avg_fps=len(rows) / 8, frames_processed=len(rows), measured_seconds=8,
                     notes="EXAMPLE_ONLY", camera_metadata_json=json.dumps(dict(
                         optimization_profile=settings["profile"], decision_finish_timestamp_ms=finish_ms,
                         temporal_final=asdict(final))))
        return trial, rows

    def runner(self, config, spec, **kwargs):
        trial, rows = self.fixture(spec)
        adapter = kwargs["pad_factory"](config.pad) if "pad_factory" in kwargs else None
        for row in rows:
            if adapter is not None:
                result = adapter.check(self.image, self.face)
                self.assertEqual(result.live_score, row["pad_score"])
            kwargs["on_frame"](row)
        if kwargs.get("audit_capture") is not None:
            capture = kwargs["audit_capture"]
            capture.close()  # Mirrors runner cleanup before the CLI publishes the trial.
            metadata = json.loads(trial["camera_metadata_json"])
            metadata["score_crop_capture"] = capture.info()
            trial["camera_metadata_json"] = json.dumps(metadata)
        return trial, rows

    def test_plan_and_empty_report_do_not_load_model_capture_or_camera(self):
        with patch("evaluation.pad_audit_cli.PassivePAD", side_effect=AssertionError("no model")) as model, \
                patch("evaluation.pad_audit_cli.CropCapture", side_effect=AssertionError("no capture")) as capture, \
                patch("evaluation.pad_audit_cli.run_trial", side_effect=AssertionError("no camera")) as runner:
            config, manifest = self.plan()
            self.assertEqual(config["optimization"]["profile"], "temporal_negative_latch")
            self.assertEqual(len(manifest), 36)
            self.assertEqual(load_trials(self.run / "trials.csv"), [])
            self.assertEqual(self.cli("report", "--run-dir", str(self.run)), 0, self.errors)
        model.assert_not_called()
        capture.assert_not_called()
        runner.assert_not_called()
        self.assertFalse((self.run / "crop-captures").exists())
        document = read_json(self.run / "distance_report.json")
        self.assertEqual(document["status"], "NOT_EVALUATED")
        self.assertFalse(document["official_test"]["promotable"])
        self.assertTrue(all(value is None for value in document["overall"]["all_attempts"]["metrics"].values()))

    def test_correlate_routes_paths_and_errors_without_opening_model_or_camera(self):
        target = self.root / "score-output"
        with patch("evaluation.pad_audit_cli.write_score_audit", return_value={"frame_count": 7}) as writer, \
                patch("evaluation.pad_audit_cli.run_trial") as runner, \
                patch("evaluation.pad_audit_cli.PassivePAD") as model:
            self.assertEqual(self.cli("correlate", "--run-dir", str(self.run), "--trial-id", "EXAMPLE_TRIAL",
                                      "--output", str(target)), 0)
            writer.assert_called_once_with(self.run, "EXAMPLE_TRIAL", target)
            writer.side_effect = ValueError("unknown trial")
            self.assertEqual(self.cli("correlate", "--run-dir", str(self.run), "--trial-id", "INVALID",
                                      "--output", str(target)), 2)
        runner.assert_not_called()
        model.assert_not_called()
        self.assertIn("unknown trial", self.errors)
        self.assertFalse(target.exists())

    def test_default_trial_has_no_capture_factory_and_retains_numeric_results(self):
        self.plan()
        with patch("evaluation.pad_audit_cli.run_trial", side_effect=self.runner) as runner, \
                patch("evaluation.pad_audit_cli.CropCapture", side_effect=AssertionError("no consent")) as capture, \
                patch("evaluation.pad_audit_cli.PassivePAD", side_effect=AssertionError("no factory")) as model:
            self.assertEqual(self.cli("trial", "--run-dir", str(self.run), "--countdown", "0"), 0, self.errors)
        capture.assert_not_called()
        model.assert_not_called()
        self.assertNotIn("pad_factory", runner.call_args.kwargs)
        self.assertNotIn("audit_capture", runner.call_args.kwargs)
        self.assertFalse((self.run / "crop-captures").exists())
        self.assertFalse((self.run / "pending_trial.json").exists())
        [trial] = load_trials(self.run / "trials.csv")
        self.assertTrue(trial["ever_accepted_live"])
        self.assertEqual(int(trial["frames_processed"]), 5)
        self.assertNotIn("score_crop_capture", json.loads(trial["camera_metadata_json"]))

    def test_explicit_capture_is_this_trial_only_and_journal_precedes_each_crop_write(self):
        config, manifest = self.plan()
        test = self
        observed = []

        class ObservedCapture(CropCapture):
            def consider(self, row):
                durable = read_json(test.run / "pending_trial.json")
                test.assertEqual(durable["frames"][-1], row)
                test.assertEqual(durable["spec"]["trial_id"], row["trial_id"])
                observed.append(row["frame_idx"])
                return super().consider(row)

        with patch("evaluation.pad_audit_cli.CropCapture", side_effect=ObservedCapture) as constructor, \
                patch("evaluation.pad_audit_cli.PassivePAD", side_effect=lambda _: FakePAD()) as model, \
                patch("evaluation.pad_audit_cli.run_trial", side_effect=self.runner) as runner:
            self.assertEqual(self.cli("trial", "--run-dir", str(self.run), "--save-input-crops"), 0, self.errors)
            self.assertEqual(self.cli("trial", "--run-dir", str(self.run)), 0, self.errors)
        constructor.assert_called_once_with(self.run, run_id=config["run_id"],
                                            trial_id=manifest[0]["trial_id"], consent=True)
        model.assert_called_once()
        self.assertEqual(observed, list(range(5)))
        self.assertIn("pad_factory", runner.call_args_list[0].kwargs)
        self.assertNotIn("pad_factory", runner.call_args_list[1].kwargs)
        captures = list((self.run / "crop-captures").glob("crop_*/capture.json"))
        self.assertEqual(len(captures), 1)
        document = read_json(captures[0])
        self.assertEqual(document["trial_id"], manifest[0]["trial_id"])
        self.assertEqual(document["consent"], "EXPLICIT_THIS_TRIAL_ONLY")
        self.assertEqual(document["state"], "CLOSED")
        self.assertEqual(len(document["files"]), 2)
        trials = load_trials(self.run / "trials.csv")
        self.assertEqual(len(trials), 2)
        self.assertEqual(json.loads(trials[0]["camera_metadata_json"])["score_crop_capture"]["frames_saved"], 2)
        self.assertNotIn("score_crop_capture", json.loads(trials[1]["camera_metadata_json"]))
        self.assertEqual(self.cli("report", "--run-dir", str(self.run)), 0, self.errors)

    def test_recovery_distinguishes_unaccepted_raw_live_from_real_temporal_acceptance(self):
        _, manifest = self.plan()
        for index, count in enumerate((1, 3)):
            _, rows = self.fixture(manifest[index], count=count)
            write_json(self.run / "pending_trial.json", dict(spec=manifest[index],
                started_at="2026-11-04T00:00:00+00:00", frames=rows))
            self.assertEqual(self.cli("recover", "--run-dir", str(self.run)), 0, self.errors)
            trial = load_trials(self.run / "trials.csv")[-1]
            self.assertEqual(trial["final_decision"], "ERROR")
            self.assertEqual(trial["ever_accepted_live"], count == 3)
            self.assertFalse(trial["valid_processed"])
            self.assertIsNone(trial["decision_latency_ms"])
            self.assertIsNone(trial["avg_fps"])
            self.assertEqual(int(trial["frames_processed"]), count)
            self.assertFalse((self.run / "pending_trial.json").exists())
        self.assertEqual(self.cli("report", "--run-dir", str(self.run)), 0, self.errors)
        report = read_json(self.run / "distance_report.json")
        self.assertEqual(report["overall"]["all_attempts"]["counts"]["final_decisions"], {"ERROR": 2})

    def test_recovery_refuses_nonboolean_durable_acceptance_without_losing_pending(self):
        _, manifest = self.plan()
        for invalid in ("false", "true", 0, 1, None):
            with self.subTest(invalid=invalid):
                _, rows = self.fixture(manifest[0], count=1)
                rows[0]["ever_accepted_live"] = invalid
                pending = self.run / "pending_trial.json"
                write_json(pending, dict(spec=manifest[0], started_at="2026-11-04T00:00:00+00:00", frames=rows))
                before = pending.read_bytes()
                self.assertEqual(self.cli("recover", "--run-dir", str(self.run)), 2)
                self.assertEqual(pending.read_bytes(), before)
                self.assertEqual(load_trials(self.run / "trials.csv"), [])

    def test_inspection_and_recovery_read_owned_metadata_without_reading_crop_pixels(self):
        import evaluation.pad_crop_capture as module

        config, manifest = self.plan()
        capture = CropCapture(self.run, run_id=config["run_id"], trial_id=manifest[0]["trial_id"], consent=True)
        self.addCleanup(capture.close)
        adapter = capture.attach(FakePAD())
        _, rows = self.fixture(manifest[0], count=1)
        adapter.check(self.image, self.face)
        self.assertTrue(capture.consider(rows[0]))
        capture.close()
        journal_info = capture.info()
        journal_info["frames_saved"] = 0  # Recovery must inspect the durable manifest, not trust this stale count.
        write_json(self.run / "pending_trial.json", dict(spec=manifest[0],
            started_at="2026-11-04T00:00:00+00:00", frames=rows, capture=journal_info))
        original_read = module._read_bytes

        def metadata_only(fd, name, *args, **kwargs):
            self.assertFalse(name.endswith(".png"), "Metadata-only inspection must not read biometric pixels")
            return original_read(fd, name, *args, **kwargs)

        with patch.object(module, "_read_bytes", side_effect=metadata_only):
            info = inspect_capture(self.run, capture.capture_id, run_id=config["run_id"])
            self.assertEqual(info["frames_saved"], 1)
            self.assertTrue(info["closed"])
            self.assertEqual(self.cli("recover", "--run-dir", str(self.run)), 0, self.errors)
        [trial] = load_trials(self.run / "trials.csv")
        stored = json.loads(trial["camera_metadata_json"])["score_crop_capture"]
        self.assertEqual(stored["frames_saved"], 1)
        self.assertEqual(stored["capture_id"], capture.capture_id)
        self.assertEqual(trial["final_decision"], "ERROR")
        self.assertFalse(trial["ever_accepted_live"])

    def test_delete_cli_removes_owned_pngs_idempotently_and_preserves_both_csvs(self):
        self.plan()
        with patch("evaluation.pad_audit_cli.run_trial", side_effect=self.runner), \
                patch("evaluation.pad_audit_cli.PassivePAD", side_effect=lambda _: FakePAD()):
            self.assertEqual(self.cli("trial", "--run-dir", str(self.run), "--save-input-crops"), 0, self.errors)
        [manifest] = list((self.run / "crop-captures").glob("crop_*/capture.json"))
        capture_id = manifest.parent.name
        paths = [self.run / name for name in ("trials.csv", "frame_predictions.csv")]
        before = {path: path.read_bytes() for path in paths}
        self.assertTrue(list(manifest.parent.glob("*.png")))
        for _ in range(2):
            self.assertEqual(self.cli("delete-crops", "--run-dir", str(self.run), "--capture-id", capture_id), 0, self.errors)
            self.assertEqual(list(manifest.parent.glob("*.png")), [])
            self.assertEqual(read_json(manifest)["state"], "DELETED")
            self.assertEqual({path: path.read_bytes() for path in paths}, before)
        self.assertEqual(self.cli("delete-crops", "--run-dir", str(self.run), "--capture-id", "../outside"), 2)
        self.assertEqual({path: path.read_bytes() for path in paths}, before)

    def test_invalid_trial_or_repeat_ids_do_not_start_runner_or_create_pending(self):
        self.plan()
        with patch("evaluation.pad_audit_cli.run_trial") as runner, patch("evaluation.pad_audit_cli.CropCapture") as capture:
            for option in ("--trial-id", "--repeat-of"):
                self.assertEqual(self.cli("trial", "--run-dir", str(self.run), option, "INVALID",
                                          "--save-input-crops"), 2)
        runner.assert_not_called()
        capture.assert_not_called()
        self.assertFalse((self.run / "pending_trial.json").exists())
        self.assertEqual(load_trials(self.run / "trials.csv"), [])

    def test_report_refuses_pending_attempt_and_preserves_all_source_files(self):
        _, manifest = self.plan()
        pending = self.run / "pending_trial.json"
        write_json(pending, dict(spec=manifest[0], started_at="EXAMPLE_ONLY", frames=[]))
        sources = [self.run / name for name in ("config.json", "manifest.json", "trials.csv", "frame_predictions.csv", "pending_trial.json")]
        before = {path: path.read_bytes() for path in sources}
        self.assertEqual(self.cli("report", "--run-dir", str(self.run)), 2)
        self.assertEqual({path: path.read_bytes() for path in sources}, before)
        self.assertFalse((self.run / "distance_report.json").exists())

    def test_audit_commands_reject_old_pilot_without_modifying_its_evidence(self):
        old = self.root / "old-pilot"
        plan_run(old, DEFAULT_LIVENESS_CONFIG, optimization=ROOT / "config/pad_optimization.yaml",
                 profile="temporal_negative_latch")
        paths = [old / name for name in ("config.json", "manifest.json", "trials.csv", "frame_predictions.csv")]
        before = {path: path.read_bytes() for path in paths}
        with patch("evaluation.pad_audit_cli.run_trial") as runner, patch("evaluation.pad_audit_cli.CropCapture") as capture:
            for command in ("trial", "report", "recover", "delete-crops"):
                arguments = [command, "--run-dir", str(old)]
                if command == "delete-crops":
                    arguments += ["--capture-id", "crop_" + "0" * 32]
                self.assertEqual(self.cli(*arguments), 2, command)
        runner.assert_not_called()
        capture.assert_not_called()
        self.assertEqual({path: path.read_bytes() for path in paths}, before)
        self.assertFalse((old / "pending_trial.json").exists())
        self.assertFalse((old / "crop-captures").exists())


if __name__ == "__main__":
    unittest.main()
