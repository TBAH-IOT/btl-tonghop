"""EXAMPLE_ONLY metadata verifies distance diagnostics, never PAD accuracy."""

from copy import deepcopy
from dataclasses import asdict
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.pad_distance_audit import (check_distance, plan_distance,
                                          report_distance, save_distance_trial)
from evaluation.pad_protocol import (choose_trial, digest, file_hash, freeze_pilot,
                                     read_json, write_json)
from src.vision.adaptive_quality import AdaptiveQualityConfig


class PADDistanceAuditTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.directory = self.root / "distance"
        quality = asdict(AdaptiveQualityConfig())
        quality["retry_scales"] = list(quality["retry_scales"])
        self.optimization = {
            "path": "SYNTHETIC_PROFILE", "sha256": "f" * 64, "profile": "baseline_diagnostics",
            "settings": {"profile": "baseline_diagnostics", "decision_policy": "last_frame_v1",
                         "temporal": None, "quality": quality, "tracking": True},
        }
        self.fingerprint = {"decision_policy": "last_frame_v1", "optimization": self.optimization,
                            "pad": {"live_threshold": .9, "spoof_threshold": .2},
                            "commit": "SYNTHETIC_UNIT_TEST", "config_path": "SYNTHETIC_CONFIG"}
        with patch("evaluation.pad_distance_audit.load_optimization", return_value=deepcopy(self.optimization)), \
                patch("evaluation.pad_distance_audit.configured_fingerprint", return_value=deepcopy(self.fingerprint)):
            self.run_id = plan_distance(self.directory, "SYNTHETIC_CONFIG", "SYNTHETIC_PROFILE",
                                        profile="baseline_diagnostics")
        self.config, self.manifest = check_distance(self.directory, runtime=False)

    def trial(self, index=0, decision="LIVE", frames=1, **changes):
        row = dict(self.manifest[index])
        row.pop("duration_seconds")
        row.update(start_time="2026-11-04T08:00:00+07:00", end_time="2026-11-04T08:00:08+07:00",
                   final_decision=decision, ever_accepted_live=decision == "LIVE",
                   valid_processed=decision in ("LIVE", "SPOOF"), decision_latency_ms=8000,
                   avg_fps=frames / 8, frames_processed=frames, measured_seconds=8,
                   notes="EXAMPLE_ONLY", camera_metadata_json="{}")
        row.update(changes)
        return row

    def frame(self, trial, index=0, **changes):
        label = trial["final_decision"]
        score = .95 if label == "LIVE" else .1 if label == "SPOOF" else None
        face_count = 0 if label == "NO_FACE" else 1
        face = {
            "confidence": .99, "blur_score": 120., "face_size_original": [80., 100.],
            "quality_status": "GOOD" if score is not None else "UNCERTAIN",
            "quality_reasons": [] if score is not None else ["BLUR"],
            "context_status": "AVAILABLE", "effective_crop_scale": [2.7, 2.7],
        }
        diagnostics = {"quality": {"detection": {"faces": [face] if face_count else [], "retries": []},
                                   "check": None}, "tracks": [], "selected_tracking_status": None,
                       "frame_age_ms": 2, "temporal_input": None}
        row = {
            "run_id": trial["run_id"], "trial_id": trial["trial_id"], "frame_idx": index,
            "timestamp_ms": index * 40, "face_detected": face_count > 0, "pad_score": score,
            "pad_label": label, "inference_ms": 2 if score is not None else None,
            "pipeline_ms": 4, "face_count": face_count,
            "reason": "LOW_QUALITY" if label == "UNKNOWN" else label,
            "decision_label": label, "decision_reason": "EXAMPLE_ONLY",
            "ever_accepted_live": score is not None and label == "LIVE", "face_track_id": None,
            "continuity_epoch": None, "quality_json": json.dumps(diagnostics),
            "decision_ms": .1, "decision_timestamp_ms": index * 40 + 2,
        }
        row.update(changes)
        return row

    def test_default_manifest_has36_fixed_conditions_and_private_artifacts(self):
        self.assertEqual(len(self.manifest), 36)
        self.assertEqual(self.config["phase"], "audit")
        self.assertEqual(self.config["scope"], "VALIDATION_NOT_OFFICIAL")
        self.assertEqual({row["distance_cm"] for row in self.manifest}, {60, 80, 100})
        for distance in (60, 80, 100):
            self.assertEqual(sum(row["distance_cm"] == distance for row in self.manifest), 12)
        for attack in ("NONE", "PRINT", "PHONE_PHOTO", "REPLAY_VIDEO"):
            group = [row for row in self.manifest if row["attack_type"] == attack]
            self.assertEqual(len(group), 9)
            self.assertEqual(len({row["source_id"] for row in group}), 1)
        self.assertTrue(all(row["angle_deg"] == 0 and row["lighting"] == "normal" for row in self.manifest))
        for repeat, expected in ((1, [60, 80, 100]), (2, [80, 100, 60]), (3, [100, 60, 80])):
            live = [row["distance_cm"] for row in self.manifest[:9] if row["trial_id"].endswith(f"_{repeat:03d}")]
            self.assertEqual(live, expected)
        self.assertEqual(self.directory.stat().st_mode & 0o777, 0o700)
        for name in ("config.json", "manifest.json", "trials.csv", "frame_predictions.csv"):
            self.assertEqual((self.directory / name).stat().st_mode & 0o777, 0o600)

    def test_empty_report_has_nulls_not_fake_accuracy_or_completed_status(self):
        document = report_distance(self.directory)
        self.assertEqual(document["status"], "NOT_EVALUATED")
        self.assertEqual(document["completion"]["completed_planned"], 0)
        self.assertFalse(document["official_test"]["promotable"])
        self.assertTrue(all(value is None for value in document["overall"]["all_attempts"]["metrics"].values()))
        for group in document["by_distance_type"].values():
            self.assertEqual(len(group), 4)
            for summary in group.values():
                self.assertIsNone(summary["frames"]["live_score"]["mean"])
        self.assertIn("NOT OFFICIAL ACCURACY", (self.directory / "DISTANCE_REPORT.md").read_text())

    def test_report_groups_distances_types_and_keeps_frames_distinct_from_trials(self):
        first = self.trial(0, "LIVE", frames=1)
        second = self.trial(19, "SPOOF", frames=3)  # 80cm PHONE_PHOTO.
        save_distance_trial(self.directory, first, [self.frame(first)])
        save_distance_trial(self.directory, second, [self.frame(second, index) for index in range(3)])
        document = report_distance(self.directory)
        self.assertEqual(document["status"], "PARTIAL")
        self.assertEqual(document["completion"]["completed_planned"], 2)
        phone = document["by_distance_type"]["80"]["PHONE_PHOTO"]
        self.assertEqual(phone["all_attempts"]["counts"]["trials_total"], 1)
        self.assertEqual(phone["frames"]["pad_scored_frames"], 3)
        self.assertEqual(phone["all_attempts"]["denominators"]["apcer_phone_photo_percent"]["denominator"], 1)
        self.assertAlmostEqual(phone["frames"]["live_score"]["mean"], .1)
        self.assertAlmostEqual(phone["frames"]["confidence_per_detection"]["mean"], .99)
        self.assertAlmostEqual(phone["frames"]["effective_crop_scale_x"]["mean"], 2.7)
        self.assertEqual(document["overall"]["timing"]["decision_ms"]["samples"], 4)

    def test_retry_preserves_error_and_does_not_complete_another_planned_id(self):
        original = self.trial(0, "ERROR", frames=0, measured_seconds=None, avg_fps=None,
                              decision_latency_ms=None)
        save_distance_trial(self.directory, original, [])
        retry_spec = choose_trial(self.config, self.manifest, [original], repeat_of=original["trial_id"])
        retry = self.trial(0, trial_id=retry_spec["trial_id"], repeat_of=original["trial_id"])
        save_distance_trial(self.directory, retry, [self.frame(retry)])
        result = report_distance(self.directory)
        self.assertEqual(result["completion"]["completed_planned"], 1)
        self.assertEqual(result["completion"]["retry_attempts"], 1)
        self.assertEqual(result["overall"]["all_attempts"]["trials_completed"], 2)
        self.assertEqual(result["overall"]["planned_only"]["counts"]["final_decisions"]["ERROR"], 1)

    def test_changed_trial_condition_is_rejected_before_source_mutation(self):
        before = file_hash(self.directory / "trials.csv")
        for changes in ({"distance_cm": 80}, {"lighting": "bright"}, {"angle_deg": 15},
                        {"phase": "test"}, {"source_id": "RENAMED_AS_HELDOUT"}):
            row = self.trial(**changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                save_distance_trial(self.directory, row, [self.frame(row)])
            self.assertEqual(file_hash(self.directory / "trials.csv"), before)

    def test_fixed_manifest_conditions_checked_even_with_recomputed_checksum(self):
        self.manifest[0]["angle_deg"] = 15
        self.config["manifest_sha256"] = digest(self.manifest)
        write_json(self.directory / "manifest.json", self.manifest)
        write_json(self.directory / "config.json", self.config)
        with self.assertRaisesRegex(ValueError, "fixed planned"):
            check_distance(self.directory, runtime=False)

    def test_audit_cannot_be_frozen_and_runtime_mismatch_is_detected(self):
        with patch("evaluation.pad_protocol.configured_fingerprint", return_value=deepcopy(self.fingerprint)):
            with self.assertRaisesRegex(ValueError, "Only a pilot"):
                freeze_pilot(self.directory, "EXAMPLE_ONLY operator note")
            check_distance(self.directory, runtime=True)
        with patch("evaluation.pad_protocol.configured_fingerprint", return_value={"CHANGED": True}):
            with self.assertRaisesRegex(ValueError, "changed"):
                check_distance(self.directory, runtime=True)
            check_distance(self.directory, runtime=False)

    def test_report_recomputes_csv_and_does_not_mutate_source_or_read_images(self):
        trial = self.trial()
        save_distance_trial(self.directory, trial, [self.frame(trial)])
        source_files = ("config.json", "manifest.json", "trials.csv", "frame_predictions.csv")
        before = {name: file_hash(self.directory / name) for name in source_files}
        write_json(self.directory / "distance_report.json", {"FAKE_CACHED_ACCURACY": 100})
        with patch("cv2.imread", side_effect=AssertionError("Report must never open face images")):
            result = report_distance(self.directory)
        self.assertEqual(result["overall"]["all_attempts"]["counts"]["trials_total"], 1)
        self.assertEqual(before, {name: file_hash(self.directory / name) for name in source_files})
        for name in ("distance_report.json", "DISTANCE_REPORT.md"):
            self.assertEqual((self.directory / name).stat().st_mode & 0o777, 0o600)

    def test_unscored_quality_reject_is_not_a_zero_score_or_correct_spoof(self):
        trial = self.trial(9, "UNKNOWN")
        save_distance_trial(self.directory, trial, [self.frame(trial)])
        summary = report_distance(self.directory)["by_distance_type"]["60"]["PRINT"]
        self.assertIsNone(summary["frames"]["live_score"]["mean"])
        self.assertEqual(summary["frames"]["unscored_reasons"], {"LOW_QUALITY": 1})
        self.assertEqual(summary["frames"]["quality_reasons_per_detection"], {"BLUR": 1})
        self.assertIsNone(summary["all_attempts"]["metrics"]["apcer_print_percent"])
        self.assertEqual(summary["all_attempts"]["metrics"]["apnrr_percent"], 100)

    def test_invalid_diagnostic_measurement_and_pending_journal_rejected(self):
        trial = self.trial()
        frame = self.frame(trial)
        quality = json.loads(frame["quality_json"])
        quality["quality"]["detection"]["faces"][0]["confidence"] = 1.5
        frame["quality_json"] = json.dumps(quality)
        save_distance_trial(self.directory, trial, [frame])
        with self.assertRaisesRegex(ValueError, "confidence"):
            report_distance(self.directory)
        write_json(self.directory / "pending_trial.json", {})
        with self.assertRaisesRegex(ValueError, "Recover"):
            report_distance(self.directory)

    def test_capture_counts_are_historical_with_explicit_consent_and_never_follow_png_path(self):
        capture = {"enabled": True, "consent": "EXPLICIT_THIS_TRIAL_ONLY", "capture_id": "crop_" + "a" * 32,
                   "frames_saved": 2, "max_frames": 20, "min_interval_ms": 500,
                   "manifest_path": "/outside/DO_NOT_READ/private.png", "closed": True}
        trial = self.trial(camera_metadata_json=json.dumps({"score_crop_capture": capture}))
        save_distance_trial(self.directory, trial, [self.frame(trial)])
        result = report_distance(self.directory)
        summary = result["overall"]["score_crop_capture"]
        self.assertEqual(summary["explicit_enabled_trials"], 1)
        self.assertEqual(summary["frames_saved_historical"], 2)
        self.assertIn("NOT_INSPECTED", summary["current_storage_status"])
        self.assertNotIn("/outside/", json.dumps(summary))

    def test_invalid_repeat_or_duration_never_creates_a_plan(self):
        for index, changes in enumerate(({"repeats": True}, {"repeats": 0}, {"seconds": float("nan")}, {"seconds": 11})):
            destination = self.root / f"invalid_{index}"
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan_distance(destination, "UNUSED", "UNUSED", **changes)
            self.assertFalse(destination.exists())

    def test_mixed_capture_modes_keep_nonresponse_and_separate_timing(self):
        capture = {"enabled": True, "consent": "EXPLICIT_THIS_TRIAL_ONLY", "capture_id": "crop_" + "b" * 32,
                   "frames_saved": 1, "max_frames": 20, "min_interval_ms": 500}
        enabled = self.trial(0, "LIVE", frames=1, measured_seconds=2,
                             camera_metadata_json=json.dumps({"score_crop_capture": capture}))
        # The next repeat of LIVE at 60 cm, rather than a retry replacing enabled.
        disabled_index = next(index for index, row in enumerate(self.manifest)
                              if row["distance_cm"] == 60 and row["attack_type"] == "NONE"
                              and row["trial_id"] != enabled["trial_id"])
        disabled = self.trial(disabled_index, "UNKNOWN", frames=1, measured_seconds=8)
        save_distance_trial(self.directory, enabled, [self.frame(enabled)])
        save_distance_trial(self.directory, disabled, [self.frame(disabled)])
        document = report_distance(self.directory)
        modes = document["by_distance_type_capture"]["60"]["NONE"]
        self.assertEqual(modes["enabled"]["timing"]["fps_processed"], .5)
        self.assertEqual(modes["disabled"]["timing"]["fps_processed"], .125)
        self.assertEqual(modes["disabled"]["all_attempts"]["counts"]["nonresponse_trials"], 1)
        self.assertEqual(modes["enabled"]["score_crop_capture"]["frames_saved_historical"], 1)
        self.assertEqual(len(document["capture_mode_warnings"]), 1)
        self.assertIn("MIXED_CAPTURE_MODE", (self.directory / "DISTANCE_REPORT.md").read_text())
        empty = document["by_distance_type_capture"]["100"]["PRINT"]["enabled"]
        self.assertEqual(empty["all_attempts"]["counts"]["trials_total"], 0)
        self.assertIsNone(empty["timing"]["fps_processed"])
        self.assertIsNone(empty["all_attempts"]["metrics"]["apcer_print_percent"])

    def test_derived_report_symlinks_cannot_truncate_original_csv(self):
        trial = self.trial()
        save_distance_trial(self.directory, trial, [self.frame(trial)])
        before = {name: (self.directory / name).read_bytes() for name in ("trials.csv", "frame_predictions.csv")}
        for target in ("distance_report.json", "DISTANCE_REPORT.md"):
            for source in before:
                destination = self.directory / target
                destination.symlink_to(self.directory / source)
                try:
                    with self.subTest(target=target, source=source), self.assertRaisesRegex(ValueError, "symlink"):
                        report_distance(self.directory)
                    for name, original in before.items():
                        self.assertEqual((self.directory / name).read_bytes(), original)
                finally:
                    destination.unlink()

    def test_derived_report_hardlinks_cannot_truncate_original_csv(self):
        trial = self.trial()
        save_distance_trial(self.directory, trial, [self.frame(trial)])
        before = {name: (self.directory / name).read_bytes() for name in ("trials.csv", "frame_predictions.csv")}
        for target in ("distance_report.json", "DISTANCE_REPORT.md"):
            for source in before:
                destination = self.directory / target
                os.link(self.directory / source, destination)
                try:
                    with self.subTest(target=target, source=source), self.assertRaisesRegex(ValueError, "hardlink"):
                        report_distance(self.directory)
                    for name, original in before.items():
                        self.assertEqual((self.directory / name).read_bytes(), original)
                finally:
                    destination.unlink()

    def test_run_directory_alias_and_mid_report_redirection_are_rejected(self):
        alias = self.root / "directory_alias"
        alias.symlink_to(self.directory, target_is_directory=True)
        with self.assertRaises((OSError, ValueError)):
            report_distance(alias)
        trial = self.trial()
        save_distance_trial(self.directory, trial, [self.frame(trial)])
        original = (self.directory / "trials.csv").read_bytes()
        original_frames = (self.directory / "frame_predictions.csv").read_bytes()
        other = self.root / "other"
        other.mkdir()
        sentinel = other / "distance_report.json"
        sentinel.write_bytes(b"UNRELATED_DO_NOT_TOUCH")
        retained = self.root / "retained_original_run"
        from evaluation.pad_distance_audit import _frame_diagnostics
        redirected = False

        def redirect(frames):
            nonlocal redirected
            if not redirected:
                redirected = True
                self.directory.rename(retained)
                self.directory.symlink_to(other, target_is_directory=True)
            return _frame_diagnostics(frames)

        with patch("evaluation.pad_distance_audit._frame_diagnostics", side_effect=redirect):
            with self.assertRaisesRegex(ValueError, "redirected"):
                report_distance(self.directory)
        self.assertEqual((retained / "trials.csv").read_bytes(), original)
        self.assertEqual((retained / "frame_predictions.csv").read_bytes(), original_frames)
        self.assertEqual(sentinel.read_bytes(), b"UNRELATED_DO_NOT_TOUCH")

    def test_atomic_derived_publication_failure_cleans_temp_without_source_changes(self):
        before = {name: (self.directory / name).read_bytes() for name in ("trials.csv", "frame_predictions.csv")}
        with patch("evaluation.pad_distance_audit.os.replace", side_effect=OSError("EXAMPLE_ONLY publication failure")):
            with self.assertRaisesRegex(OSError, "publication failure"):
                report_distance(self.directory)
        self.assertEqual(list(self.directory.glob(".*.tmp")), [])
        for name, original in before.items():
            self.assertEqual((self.directory / name).read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
