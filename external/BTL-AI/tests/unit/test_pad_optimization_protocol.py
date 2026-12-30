"""EXAMPLE_ONLY persistence fixtures for explicitly frozen PAD candidates."""

from copy import deepcopy
import csv
from dataclasses import asdict
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.cli import main, recover_pending
from evaluation.pad_metrics import load_trials
from evaluation.pad_protocol import (check_run, freeze_pilot, plan_run, read_json, save_trial, write_json)
from evaluation.pad_runner import DIAGNOSTIC_FRAME_COLUMNS
from src.config import DEFAULT_LIVENESS_CONFIG, ROOT
from src.core.types import FaceTrack
from src.vision.temporal_decision import TemporalConfig, TemporalDecision
from tests.unit.test_pad_protocol import trial_example


def fingerprint_example(_):
    return {"config_path": str(DEFAULT_LIVENESS_CONFIG), "decision_policy": "last_frame_v1",
            "version": "EXAMPLE_ONLY", "pad": {"live_threshold": .9, "spoof_threshold": .2}}


class PADOptimizationProtocolTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.path = self.directory / "pilot"
        self.optimization = self.directory / "EXAMPLE_ONLY-optimization.yaml"
        self.optimization.write_bytes((ROOT / "config/pad_optimization.yaml").read_bytes())
        patcher = patch("evaluation.pad_protocol.fingerprint", side_effect=fingerprint_example)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.profile = "temporal_fresh"
        plan_run(self.path, DEFAULT_LIVENESS_CONFIG, optimization=self.optimization, profile=self.profile)

    def error_trial(self, spec):
        row = trial_example(spec, "ERROR")
        final = TemporalDecision(TemporalConfig()).finish(error=True)
        row["camera_metadata_json"] = json.dumps({"optimization_profile": self.profile,
                                                  "decision_finish_timestamp_ms": None,
                                                  "temporal_final": asdict(final)})
        return row

    def frame(self, spec):
        engine = TemporalDecision(TemporalConfig(hold_spoof=False))
        result = engine.update(120, "LIVE", score=.99, face_count=1, track_key=(1, 0), quality_good=True)
        track = FaceTrack(1, (70., 50., 120., 100.), .99, "GOOD", (), 100)
        diagnostic = {"quality": {"detection": {"faces": []}}, "tracks": [asdict(track)],
                      "selected_tracking_status": "ACTIVE", "frame_age_ms": 20,
                      "temporal_input": {"label": "LIVE", "score": .99, "quality_good": True,
                                         "track_key": [1, 0], "invalidate_reason": None, "spoof_veto_only": False}}
        return dict(run_id=spec["run_id"], trial_id=spec["trial_id"], frame_idx=0, timestamp_ms=100,
                    face_detected=True, pad_score=.99, pad_label="LIVE", inference_ms=1, pipeline_ms=3,
                    face_count=1, reason="LIVE_THRESHOLD_MET", decision_label=result.status,
                    decision_reason=result.reason, ever_accepted_live=False, face_track_id=1,
                    continuity_epoch=0, quality_json=json.dumps(diagnostic), decision_ms=.1, decision_timestamp_ms=120)

    def test_cli_plan_freezes_schema_two_explicit_profile_and_diagnostic_header(self):
        target = self.directory / "cli-pilot"
        with patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(main(["plan", "--output", str(target), "--optimization", str(self.optimization),
                                   "--profile", self.profile]), 0)
        config, manifest = check_run(target)
        self.assertEqual(config["schema_version"], 2)
        self.assertEqual(config["optimization"]["profile"], self.profile)
        self.assertEqual(config["fingerprint"]["decision_policy"], "temporal_v2")
        self.assertEqual(config["optimization"], config["fingerprint"]["optimization"])
        self.assertEqual(len(manifest), 20)
        self.assertEqual(load_trials(target / "trials.csv"), [])
        with (target / "frame_predictions.csv").open(newline="") as stream:
            self.assertEqual(tuple(next(csv.reader(stream))), DIAGNOSTIC_FRAME_COLUMNS)

    def test_optimization_and_profile_must_be_selected_together(self):
        for arguments in ({"optimization": self.optimization}, {"profile": self.profile}):
            with self.subTest(arguments=arguments), self.assertRaisesRegex(ValueError, "together"):
                plan_run(self.directory / "invalid", DEFAULT_LIVENESS_CONFIG, **arguments)

    def test_runtime_rejects_yaml_changes_even_when_effective_profile_is_same(self):
        self.optimization.write_text(self.optimization.read_text() + "\n# changed after planning\n")
        with self.assertRaisesRegex(ValueError, "settings changed"):
            check_run(self.path)
        self.assertEqual(load_trials(self.path / "trials.csv"), [])

    def test_stored_effective_settings_cannot_diverge_from_fingerprint(self):
        config = read_json(self.path / "config.json")
        config["optimization"]["settings"]["temporal"]["min_live_frames"] = 1
        write_json(self.path / "config.json", config)
        with self.assertRaisesRegex(ValueError, "does not match"):
            check_run(self.path)

    def test_save_trial_preserves_raw_live_and_unaccepted_temporal_diagnostic_fields(self):
        _, manifest = check_run(self.path)
        frame = self.frame(manifest[0])
        result = self.error_trial(manifest[0])
        result["frames_processed"] = 1
        save_trial(self.path, result, [frame])
        with (self.path / "frame_predictions.csv").open(newline="") as stream:
            recorded = list(csv.DictReader(stream))
        self.assertEqual(len(recorded), 1)
        self.assertEqual(set(recorded[0]), set(DIAGNOSTIC_FRAME_COLUMNS))
        self.assertEqual(recorded[0]["pad_label"], "LIVE")
        self.assertEqual(recorded[0]["decision_label"], "UNKNOWN")
        self.assertEqual(recorded[0]["ever_accepted_live"], "false")
        self.assertEqual(json.loads(recorded[0]["quality_json"]), json.loads(frame["quality_json"]))
        self.assertFalse(load_trials(self.path / "trials.csv")[0]["ever_accepted_live"])

    def test_cli_trial_passes_effective_settings_to_runner_without_model_reinitialization(self):
        config, manifest = check_run(self.path)
        result = self.error_trial(manifest[0])
        with patch("evaluation.cli.run_trial", return_value=(result, [])) as runner, \
                patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(main(["trial", "--run-dir", str(self.path)]), 0)
        self.assertEqual(runner.call_args.kwargs["optimization"], config["optimization"]["settings"])
        self.assertFalse((self.path / "pending_trial.json").exists())

    def test_recovery_uses_temporal_sticky_false_despite_raw_live(self):
        _, manifest = check_run(self.path)
        spec = manifest[0]
        frame = self.frame(spec)
        write_json(self.path / "pending_trial.json", {
            "spec": spec, "started_at": "2026-11-04T00:00:00+00:00", "frames": [frame]})
        recover_pending(self.path)
        trial = load_trials(self.path / "trials.csv")[0]
        self.assertEqual(trial["final_decision"], "ERROR")
        self.assertFalse(trial["ever_accepted_live"])
        self.assertFalse(trial["valid_processed"])
        self.assertIsNone(trial["avg_fps"])
        self.assertIsNone(json.loads(trial["camera_metadata_json"])["decision_finish_timestamp_ms"])
        self.assertFalse((self.path / "pending_trial.json").exists())

    def test_recovery_rejects_nonboolean_sticky_and_keeps_journal(self):
        _, manifest = check_run(self.path)
        for invalid in ("false", "true", 0, 1, None):
            frame = self.frame(manifest[0])
            frame["ever_accepted_live"] = invalid
            write_json(self.path / "pending_trial.json", {
                "spec": manifest[0], "started_at": "2026-11-04T00:00:00+00:00", "frames": [frame]})
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "boolean"):
                recover_pending(self.path)
            self.assertTrue((self.path / "pending_trial.json").exists())
            self.assertEqual(load_trials(self.path / "trials.csv"), [])

    def test_official_inherits_frozen_optimization_but_requires_new_sources(self):
        pilot_config, manifest = check_run(self.path)
        for spec in manifest:
            save_trial(self.path, self.error_trial(spec), [])
        freeze_pilot(self.path, "EXAMPLE_ONLY: validated schema/logs, all errors retained; no accuracy pass")
        target = self.directory / "official"
        pilot_sources = {spec["attack_type"]: spec["source_id"] for spec in manifest}
        with self.assertRaisesRegex(ValueError, "separate"):
            plan_run(target, DEFAULT_LIVENESS_CONFIG, phase="test", validation=self.path, sources=pilot_sources)
        plan_run(target, DEFAULT_LIVENESS_CONFIG, phase="test", validation=self.path)
        config, official = check_run(target)
        self.assertEqual(config["optimization"], pilot_config["optimization"])
        self.assertEqual(config["fingerprint_sha256"], pilot_config["fingerprint_sha256"])
        self.assertEqual(config["schema_version"], 2)
        self.assertEqual(len(official), 80)
        self.assertEqual(load_trials(target / "trials.csv"), [])
        self.assertTrue({row["source_id"] for row in official}.isdisjoint({row["source_id"] for row in manifest}))

    def test_official_cannot_switch_frozen_profile(self):
        _, manifest = check_run(self.path)
        for spec in manifest:
            save_trial(self.path, self.error_trial(spec), [])
        freeze_pilot(self.path, "EXAMPLE_ONLY protocol review")
        with self.assertRaisesRegex(ValueError, "exactly"):
            plan_run(self.directory / "official", DEFAULT_LIVENESS_CONFIG, phase="test", validation=self.path,
                     optimization=self.optimization, profile="temporal_hold")


if __name__ == "__main__":
    unittest.main()
