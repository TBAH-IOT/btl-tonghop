"""EXAMPLE_ONLY trial fixtures; no measured PAD performance or camera access."""

from copy import deepcopy
import csv
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.cli import main, recover_pending
from evaluation.pad_metrics import load_trials
from evaluation.pad_protocol import (check_run, choose_trial, freeze_pilot, plan_run,
                                     read_json, replace_csv, save_trial, validate_run_trials, write_json)
from evaluation.pad_runner import FRAME_COLUMNS
from src.config import DEFAULT_LIVENESS_CONFIG


def fingerprint_example(_):
    return {"config_path": str(DEFAULT_LIVENESS_CONFIG), "decision_policy": "last_frame_v1",
            "version": "EXAMPLE_ONLY"}


def trial_example(spec, decision="SPOOF"):
    row = {k: v for k, v in spec.items() if k != "duration_seconds"}
    row.update(start_time="2026-11-04T00:00:00+00:00", end_time="2026-11-04T00:00:08+00:00",
               final_decision=decision, ever_accepted_live=decision == "LIVE",
               valid_processed=decision in ("LIVE", "SPOOF"), decision_latency_ms=8000,
               avg_fps=0, frames_processed=0, measured_seconds=8, notes="EXAMPLE_ONLY")
    return row


class PADProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "pilot"
        patcher = patch("evaluation.pad_protocol.fingerprint", side_effect=fingerprint_example)
        patcher.start()
        self.addCleanup(patcher.stop)
        plan_run(self.path, DEFAULT_LIVENESS_CONFIG)

    def test_plan_has_exactly_twenty_trials_no_fabricated_measurements(self):
        config, manifest = check_run(self.path)
        self.assertEqual(config["phase"], "pilot")
        self.assertEqual(len(manifest), 20)
        self.assertEqual(load_trials(self.path / "trials.csv"), [])
        self.assertEqual(len({m["trial_id"] for m in manifest}), 20)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.path / "trials.csv").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            plan_run(self.path, DEFAULT_LIVENESS_CONFIG)

    def test_duplicate_is_rejected_and_retry_retains_original(self):
        config, manifest = check_run(self.path)
        spec = manifest[0]
        save_trial(self.path, trial_example(spec), [])
        rows = load_trials(self.path / "trials.csv")
        with self.assertRaisesRegex(ValueError, "already exists"):
            choose_trial(config, manifest, rows, spec["trial_id"])
        retry = choose_trial(config, manifest, rows, repeat_of=spec["trial_id"])
        self.assertEqual(retry["repeat_of"], spec["trial_id"])
        self.assertNotEqual(retry["trial_id"], spec["trial_id"])
        save_trial(self.path, trial_example(retry), [])
        self.assertEqual(len(load_trials(self.path / "trials.csv")), 2)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            save_trial(self.path, trial_example(spec), [])

    def test_immutable_manifest_and_fingerprint(self):
        original = read_json(self.path / "manifest.json")
        altered = deepcopy(original)
        altered[0]["lighting"] = "changed_after_results"
        write_json(self.path / "manifest.json", altered)
        with self.assertRaisesRegex(ValueError, "Manifest changed"):
            check_run(self.path)
        write_json(self.path / "manifest.json", original)
        with patch("evaluation.pad_protocol.fingerprint", return_value={"changed": True}):
            with self.assertRaisesRegex(ValueError, "changed"):
                check_run(self.path)

    def test_official_run_requires_completed_reviewed_pilot_not_pretty_results(self):
        target = Path(self.temp.name) / "official"
        with self.assertRaisesRegex(ValueError, "validation"):
            plan_run(target, DEFAULT_LIVENESS_CONFIG, phase="test")
        with self.assertRaisesRegex(ValueError, "20 planned"):
            freeze_pilot(self.path, "EXAMPLE_ONLY reviewed policy")
        _, manifest = check_run(self.path)
        for spec in manifest:
            save_trial(self.path, trial_example(spec, "ERROR"), [])
        freeze_pilot(self.path, "EXAMPLE_ONLY reviewed: retain all errors, no accuracy gate")
        plan_run(target, DEFAULT_LIVENESS_CONFIG, phase="test", validation=self.path)
        self.assertEqual(len(read_json(target / "manifest.json")), 80)
        self.assertEqual(load_trials(target / "trials.csv"), [])

    def test_pending_recovery_retains_sticky_live_without_fabricating_elapsed(self):
        _, manifest = check_run(self.path)
        spec = manifest[0]
        frame = dict(run_id=spec["run_id"], trial_id=spec["trial_id"], frame_idx=0,
                     timestamp_ms=123, face_detected=True, pad_score=.99,
                     pad_label="LIVE", inference_ms=1, pipeline_ms=3, face_count=1, reason="EXAMPLE_ONLY")
        write_json(self.path / "pending_trial.json", {
            "spec": spec, "started_at": "2026-11-04T00:00:00+00:00", "frames": [frame]})
        recover_pending(self.path)
        row = load_trials(self.path / "trials.csv")[0]
        self.assertEqual(row["final_decision"], "ERROR")
        self.assertTrue(row["ever_accepted_live"])
        self.assertFalse(row["valid_processed"])
        self.assertIsNone(row["decision_latency_ms"])
        self.assertFalse((self.path / "pending_trial.json").exists())

    def test_cli_passes_real_adapter_result_to_csv_and_records_failure(self):
        _, manifest = check_run(self.path)
        example = trial_example(manifest[0], "ERROR")
        with patch("evaluation.cli.run_trial", return_value=(example, [])) as runner, patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(main(["trial", "--run-dir", str(self.path)]), 0)
            runner.assert_called_once()
        self.assertEqual(load_trials(self.path / "trials.csv")[0]["final_decision"], "ERROR")
        self.assertFalse((self.path / "pending_trial.json").exists())

    def test_manifest_label_source_condition_and_run_cannot_be_rewritten(self):
        config, manifest = check_run(self.path)
        row = trial_example(manifest[0])
        for name, value in (("run_id", "copied_other_run"), ("lighting", "changed"),
                            ("source_id", "different"), ("distance_cm", 999),
                            ("person_id", "P02"), ("phase", "test")):
            with self.subTest(name=name):
                altered = dict(row, **{name: value})
                with self.assertRaises(ValueError):
                    validate_run_trials(config, manifest, [altered])

    def test_recovery_replaces_published_prefix_with_complete_journal(self):
        _, manifest = check_run(self.path)
        spec = manifest[0]
        frame = dict(run_id=spec["run_id"], trial_id=spec["trial_id"], frame_idx=0,
                     timestamp_ms=100, face_detected=True, pad_score=.99,
                     pad_label="LIVE", inference_ms=1, pipeline_ms=3, face_count=1, reason="EXAMPLE_ONLY")
        frames = [frame, dict(frame, frame_idx=1, timestamp_ms=200)]
        result = trial_example(spec, "LIVE")
        result.update(frames_processed=2)
        replace_csv(self.path / "frame_predictions.csv", FRAME_COLUMNS, [frame])
        write_json(self.path / "pending_trial.json", {
            "spec": spec, "started_at": result["start_time"], "frames": frames, "result": result})
        recover_pending(self.path)
        with (self.path / "frame_predictions.csv").open(newline="") as stream:
            recorded = list(csv.DictReader(stream))
        self.assertEqual(len(recorded), 2)
        self.assertEqual([int(f["frame_idx"]) for f in recorded], [0, 1])
        self.assertEqual(len(load_trials(self.path / "trials.csv")), 1)

    def test_official_duration_and_sources_match_validated_protocol(self):
        _, manifest = check_run(self.path)
        for spec in manifest:
            save_trial(self.path, trial_example(spec, "ERROR"), [])
        freeze_pilot(self.path, "EXAMPLE_ONLY review")
        target = Path(self.temp.name) / "official"
        with self.assertRaisesRegex(ValueError, "duration"):
            plan_run(target, DEFAULT_LIVENESS_CONFIG, phase="test", validation=self.path, seconds=5)
        pilot_sources = {m["attack_type"]: m["source_id"] for m in manifest}
        with self.assertRaisesRegex(ValueError, "separate"):
            plan_run(target, DEFAULT_LIVENESS_CONFIG, phase="test", validation=self.path, sources=pilot_sources)

    def test_freeze_rejects_unrecovered_attempt(self):
        _, manifest = check_run(self.path)
        for spec in manifest:
            save_trial(self.path, trial_example(spec, "ERROR"), [])
        write_json(self.path / "pending_trial.json", {"spec": manifest[0]})
        with self.assertRaisesRegex(ValueError, "Recover"):
            freeze_pilot(self.path, "EXAMPLE_ONLY review")


if __name__ == "__main__":
    unittest.main()
