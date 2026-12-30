"""Synthetic metadata tests only; no camera or empirical PAD accuracy evidence."""

import csv
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from dataclasses import asdict

from evaluation.pad_metrics import TRIAL_COLUMNS
from evaluation.pad_protocol import append_csv, digest, write_json
from evaluation.pad_report import report_run
from evaluation.pad_runner import DIAGNOSTIC_FRAME_COLUMNS, EXTRA_TRIAL_COLUMNS, FRAME_COLUMNS
from src.vision.adaptive_quality import AdaptiveQualityConfig
from src.vision.temporal_decision import TemporalConfig, TemporalDecision


class PADReportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.manifest = []
        for group, truth, attack in (("T01", "LIVE", "NONE"), ("T02", "SPOOF", "PRINT"),
                                     ("T03", "SPOOF", "PHONE_PHOTO"), ("T04", "SPOOF", "REPLAY_VIDEO")):
            for index in range(5):
                self.manifest.append(dict(
                    run_id="SYNTHETIC_REPORT_UNIT", trial_id=f"{group}_P01_{index+1:03d}",
                    person_id="P01", ground_truth=truth, attack_type=attack,
                    lighting="normal", distance_cm=60, angle_deg=0,
                    display_device="NONE", source_id=f"UNIT_{attack}", phase="pilot",
                    duration_seconds=8, repeat_of="", notes="EXAMPLE_ONLY",
                ))
        fingerprint = {"decision_policy": "last_frame_v1", "commit": "SYNTHETIC_UNIT_TEST",
                       "pad": {"live_threshold": .9, "spoof_threshold": .2},
                       "models": {"pad": {"sha256": "synthetic_hash"}}, "config_sha256": "synthetic_config"}
        self.config = {"run_id": "SYNTHETIC_REPORT_UNIT", "phase": "pilot", "planned_per_group": 5,
                       "duration_seconds": 8, "fingerprint": fingerprint,
                       "fingerprint_sha256": digest(fingerprint), "manifest_sha256": digest(self.manifest)}
        write_json(self.directory / "config.json", self.config)
        write_json(self.directory / "manifest.json", self.manifest)
        self.save([], [])

    def trial(self, index=0, decision=None, **changes):
        row = dict(self.manifest[index])
        row.pop("duration_seconds")
        decision = decision or ("LIVE" if row["ground_truth"] == "LIVE" else "SPOOF")
        row.update(start_time="2026-11-04T08:00:00+07:00", end_time="2026-11-04T08:00:08+07:00",
                   final_decision=decision, ever_accepted_live=decision == "LIVE",
                   valid_processed=decision in ("LIVE", "SPOOF"), decision_latency_ms=8000,
                   avg_fps=999, frames_processed=None, measured_seconds=8)
        row.update(changes)
        return row

    def frame(self, trial, index=0, **changes):
        row = dict(run_id=trial["run_id"], trial_id=trial["trial_id"], frame_idx=index,
                   timestamp_ms=index * 40, face_detected=True, pad_score=.95, pad_label="LIVE",
                   inference_ms=2, pipeline_ms=4, face_count=1, reason="SYNTHETIC")
        row.update(changes)
        return row

    def save(self, trials, frames):
        for name in ("trials.csv", "frame_predictions.csv"):
            (self.directory / name).unlink(missing_ok=True)
        append_csv(self.directory / "trials.csv", tuple(TRIAL_COLUMNS) + EXTRA_TRIAL_COLUMNS, trials)
        append_csv(self.directory / "frame_predictions.csv", FRAME_COLUMNS, frames)

    def temporal_profile(self, **changes):
        parameters = asdict(TemporalConfig(keep_scored_gray=True, final_negative_latch=True))
        parameters.update(changes)
        quality = asdict(AdaptiveQualityConfig())
        quality["retry_scales"] = list(quality["retry_scales"])
        settings = {"profile": "temporal_negative_latch", "decision_policy": "temporal_v2",
                    "temporal": parameters, "quality": quality, "tracking": True}
        optimization = {"path": "SYNTHETIC_PROFILE", "sha256": "f" * 64,
                        "profile": settings["profile"], "settings": settings}
        self.config["optimization"] = optimization
        self.config["fingerprint"].update(optimization=optimization, decision_policy="temporal_v2")
        self.config["fingerprint_sha256"] = digest(self.config["fingerprint"])
        write_json(self.directory / "config.json", self.config)
        return settings

    def temporal_fixture(self, labels, *, index=0, epochs=None, invalidations=None,
                         finish_ms=None, error=False, face_counts=None):
        settings = self.config["optimization"]["settings"]
        engine = TemporalDecision(TemporalConfig(**settings["temporal"]))
        base = self.trial(index)
        frames = []
        for frame_index, label in enumerate(labels):
            decision_time = 1000 + frame_index * 100
            invalidate = invalidations[frame_index] if invalidations else None
            age = 501 if invalidate == "STALE_FRAME" else -1 if invalidate == "FUTURE_FRAME" else 5
            raw_time = decision_time - age
            face_count = face_counts[frame_index] if face_counts else 0 if label == "NO_FACE" else 1
            key = [1, epochs[frame_index] if epochs else 0] if face_count == 1 else None
            status = "REACQUIRED" if invalidate == "TRACK_REACQUIRED" else "ACTIVE" if face_count == 1 else None
            if invalidate == "TRACK_ASSOCIATION_UNCERTAIN":
                key, status = None, None
            score = .95 if label == "LIVE" else .1 if label == "SPOOF" else None
            reason = "LOW_QUALITY" if label == "UNKNOWN" else label
            payload = {"label": "UNKNOWN" if invalidate else label,
                       "score": None if invalidate else score,
                       "quality_good": score is not None and not bool(invalidate),
                       "track_key": key, "invalidate_reason": invalidate,
                       "spoof_veto_only": bool(invalidate and label == "SPOOF")}
            result = engine.update(decision_time, payload["label"], score=payload["score"],
                                   face_count=face_count, track_key=tuple(key) if key else None,
                                   quality_good=payload["quality_good"], reason=invalidate or reason)
            if invalidate:
                result = engine.invalidate_current(invalidate, spoof_evidence=payload["spoof_veto_only"])
            track = {"track_id": key[0], "continuity_epoch": key[1], "tracking_status": status,
                     "quality_status": "GOOD" if score is not None else "UNCERTAIN", "last_seen_ms": raw_time} if key else None
            diagnostics = {"quality": {}, "tracks": [track] if track else [],
                           "selected_tracking_status": status, "frame_age_ms": age, "temporal_input": payload}
            frames.append(self.frame(base, frame_index, timestamp_ms=raw_time, face_detected=face_count > 0,
                                     face_count=face_count, pad_label=label, pad_score=score,
                                     inference_ms=2 if score is not None else None, reason=reason,
                                     decision_label=result.status, decision_reason=result.reason,
                                     ever_accepted_live=result.ever_accepted_live,
                                     face_track_id=key[0] if key else None,
                                     continuity_epoch=key[1] if key else None,
                                     quality_json=json.dumps(diagnostics), decision_ms=.1,
                                     decision_timestamp_ms=decision_time))
        actual_finish = finish_ms if finish_ms is not None else 1000 + max(0, len(frames)-1) * 100 + 5
        result = engine.finish(actual_finish, error=error)
        metadata = {"decision_finish_timestamp_ms": actual_finish, "temporal_final": asdict(result),
                    "optimization_profile": settings["profile"]}
        trial = self.trial(index, result.status, ever_accepted_live=result.ever_accepted_live,
                           frames_processed=len(frames), camera_metadata_json=json.dumps(metadata))
        return trial, frames

    def save_temporal(self, trials, frames):
        for name in ("trials.csv", "frame_predictions.csv"):
            (self.directory / name).unlink(missing_ok=True)
        append_csv(self.directory / "trials.csv", tuple(TRIAL_COLUMNS) + EXTRA_TRIAL_COLUMNS, trials)
        append_csv(self.directory / "frame_predictions.csv", DIAGNOSTIC_FRAME_COLUMNS, frames)

    def test_empty_run_has_null_metrics_and_no_fake_charts(self):
        result = report_run(self.directory)
        self.assertEqual(result["status"], "NOT_EVALUATED")
        self.assertEqual(result["completion"]["completed_planned"], 0)
        self.assertEqual(result["completion"]["planned"], 20)
        self.assertTrue(all(value is None for value in result["metrics"].values()))
        self.assertEqual(result["plots"], {"status": "NOT_EVALUATED", "files": []})
        self.assertIn("NOT_EVALUATED", (self.directory / "REPORT.md").read_text())

    def test_recomputes_from_csv_instead_of_cached_metrics(self):
        self.save([self.trial(5, "SPOOF")], [])
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["metrics"]["apcer_print_percent"], 0)
        write_json(self.directory / "metrics.json", {"metrics": {"apcer_print_percent": 999}})
        self.save([self.trial(5, "LIVE")], [])
        fresh = report_run(self.directory, plots=False)
        self.assertEqual(fresh["metrics"]["apcer_print_percent"], 100)
        self.assertEqual(json.loads((self.directory / "metrics.json").read_text())["metrics"], fresh["metrics"])

    def test_retry_count_cannot_replace_missing_planned_ids(self):
        original = self.trial(5)
        rows = [original]
        for index in range(79):
            rows.append(self.trial(5, trial_id=f"{original['trial_id']}_R{index+1:03d}",
                                   repeat_of=original["trial_id"]))
        self.save(rows, [])
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["completion"]["total_attempts"], 80)
        self.assertEqual(result["completion"]["completed_planned"], 1)
        self.assertEqual(result["completion"]["retry_attempts"], 79)
        self.assertEqual(result["planned_only"]["trials_completed"], 1)
        self.assertEqual(result["scope"], "PILOT_VALIDATION_NOT_OFFICIAL")

    def test_completion_means_attempted_including_error_not_accuracy_pass(self):
        self.save([self.trial(index, "ERROR") for index in range(20)], [])
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["counts"]["nonresponse_trials"], 20)
        self.assertIsNone(result["metrics"]["acer_report_percent"])
        self.assertIn("not an accuracy pass", (self.directory / "REPORT.md").read_text())

    def test_timing_uses_scored_inference_and_weighted_actual_fps(self):
        first = self.trial(0, frames_processed=20, measured_seconds=2)
        second = self.trial(1, "UNKNOWN", frames_processed=100, measured_seconds=10)
        frames = [self.frame(first, index, inference_ms=index, pipeline_ms=index + 10) for index in range(20)]
        frames += [self.frame(second, index, inference_ms=None, pad_score=None, pad_label="UNKNOWN",
                              pipeline_ms=10, reason="LOW_QUALITY") for index in range(100)]
        self.save([first, second], frames)
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["metrics"]["fps_processed"], 10)
        self.assertEqual(result["timing"]["inference_ms"]["samples"], 20)
        self.assertAlmostEqual(result["metrics"]["latency_p95_ms"], 18.05)
        self.assertIsNone(result["timing"]["inference_ms"]["p99"])
        self.assertIsNotNone(result["timing"]["pipeline_ms"]["p99"])
        self.assertEqual(result["timing"]["pipeline_ms"]["samples"], 120)

    def test_small_samples_have_mean_median_but_not_tail_percentiles(self):
        trial = self.trial(frames_processed=1)
        self.save([trial], [self.frame(trial)])
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["timing"]["inference_ms"]["mean"], 2)
        self.assertEqual(result["timing"]["inference_ms"]["p50"], 2)
        self.assertIsNone(result["metrics"]["latency_p95_ms"])
        self.assertIsNone(result["timing"]["inference_ms"]["p99"])

    def test_recovered_unknown_duration_does_not_invent_fps(self):
        trial = self.trial(decision="ERROR", frames_processed=1, measured_seconds=0,
                           decision_latency_ms=None, ever_accepted_live=True)
        self.save([trial], [self.frame(trial)])
        result = report_run(self.directory, plots=False)
        self.assertIsNone(result["metrics"]["fps_processed"])
        self.assertEqual(result["timing"]["fps_trials_without_known_duration"], 1)
        self.assertEqual(result["counts"]["by_ground_truth"]["LIVE"]["ever_accepted_live"], 1)

    def test_corrupt_nonfinite_negative_and_inconsistent_frame_samples_rejected(self):
        trial = self.trial(frames_processed=1)
        for changes in ({"inference_ms": "nan"}, {"pipeline_ms": -1}, {"pad_score": "inf"},
                        {"pad_score": 1.1}, {"inference_ms": 5}, {"inference_ms": None},
                        {"face_count": 2}, {"face_detected": False}, {"frame_idx": 1},
                        {"pad_label": "UNCERTAIN"}, {"timestamp_ms": -1}):
            with self.subTest(changes=changes):
                self.save([trial], [self.frame(trial, **changes)])
                with self.assertRaises(ValueError):
                    report_run(self.directory, plots=False)

    def test_orphan_duplicate_and_missing_frame_counts_rejected(self):
        trial = self.trial(frames_processed=1)
        examples = [[self.frame(trial, trial_id="ORPHAN")],
                    [self.frame(trial), self.frame(trial)], []]
        for frames in examples:
            with self.subTest(frames=frames):
                self.save([trial], frames)
                with self.assertRaises(ValueError):
                    report_run(self.directory, plots=False)

    def test_run_or_plan_mismatch_and_unlinked_retries_rejected(self):
        for changes in ({"run_id": "WRONG"}, {"source_id": "WRONG"},
                        {"person_id": "P02"}, {"trial_id": "UNPLANNED"},
                        {"trial_id": "RETRY", "repeat_of": "MISSING"}):
            with self.subTest(changes=changes):
                self.save([self.trial(**changes)], [])
                with self.assertRaises(ValueError):
                    report_run(self.directory, plots=False)

    def test_pending_journal_requires_recovery_before_report(self):
        write_json(self.directory / "pending_trial.json", {})
        with self.assertRaisesRegex(ValueError, "Recover"):
            report_run(self.directory, plots=False)

    def test_declared_final_sticky_and_frozen_threshold_must_match_complete_frames(self):
        trial = self.trial(frames_processed=1)
        for changed_trial, frames in (
            (self.trial(decision="UNKNOWN", frames_processed=1), [self.frame(trial)]),
            (self.trial(decision="SPOOF", frames_processed=1, ever_accepted_live=True), [self.frame(trial)]),
            (trial, [self.frame(trial, pad_score=.1)]),
        ):
            with self.subTest(trial=changed_trial, frames=frames):
                self.save([changed_trial], frames)
                with self.assertRaises(ValueError):
                    report_run(self.directory, plots=False)

    def test_synthetic_report_is_prominently_marked_example_only(self):
        self.save([self.trial()], [])
        result = report_run(self.directory, plots=False)
        self.assertTrue(result["example_only"])
        self.assertIn("EXAMPLE_ONLY — synthetic fixtures", (self.directory / "REPORT.md").read_text())

    def test_private_derived_artifacts_and_provenance_even_on_overwrite(self):
        for name in ("metrics.json", "REPORT.md"):
            (self.directory / name).write_text("STALE")
            os.chmod(self.directory / name, 0o644)
        result = report_run(self.directory, plots=False)
        for name in ("metrics.json", "REPORT.md"):
            self.assertEqual((self.directory / name).stat().st_mode & 0o777, 0o600)
        self.assertEqual(result["provenance"]["fingerprint"]["models"]["pad"]["sha256"], "synthetic_hash")
        self.assertEqual(len(result["provenance"]["trials_sha256"]), 64)

    def test_actual_camera_metadata_preserved_and_invalid_json_rejected(self):
        metadata = {"requested": {"width": 640, "height": 480, "fps": 30},
                    "source_info": {"reported": {"width": 640, "height": 480, "fps": 25}},
                    "actual_frame_sizes": [[640, 480]], "source_info_status": "REPORTED"}
        trial = self.trial(camera_metadata_json=json.dumps(metadata))
        self.save([trial], [])
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["camera_observations"][trial["trial_id"]], metadata)
        for malformed in ("bad JSON", "[]", '{"fps": NaN}'):
            self.save([self.trial(camera_metadata_json=malformed)], [])
            with self.assertRaises(ValueError):
                report_run(self.directory, plots=False)

    def test_stale_derived_plots_removed_on_no_plots_or_empty_run(self):
        (self.directory / "confusion_matrix.png").write_bytes(b"STALE")
        report_run(self.directory, plots=False)
        self.assertFalse((self.directory / "confusion_matrix.png").exists())

    def test_temporal_empty_candidate_and_raw_live_without_stable_acceptance(self):
        self.temporal_profile()
        self.save_temporal([], [])
        empty = report_run(self.directory, plots=False)
        self.assertEqual(empty["status"], "NOT_EVALUATED")
        trial, frames = self.temporal_fixture(["LIVE"])
        self.save_temporal([trial], frames)
        result = report_run(self.directory, plots=False)
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        self.assertFalse(trial["ever_accepted_live"])
        self.assertEqual(result["counts"]["nonresponse_trials"], 1)
        self.assertEqual(result["timing"]["decision_ms"]["samples"], 1)
        self.assertEqual(result["provenance"]["optimization"], self.config["optimization"])

    def test_temporal_prefix_labels_reasons_and_sticky_tampering_rejected(self):
        self.temporal_profile()
        trial, original = self.temporal_fixture(["LIVE"] * 4)
        for field, value in (("decision_label", "LIVE"), ("decision_reason", "FABRICATED"),
                             ("ever_accepted_live", True)):
            frames = [dict(row) for row in original]
            frames[0][field] = value
            self.save_temporal([trial], frames)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "prefix"):
                report_run(self.directory, plots=False)
        changed_trial = dict(trial, final_decision="UNKNOWN", valid_processed=False,
                             ever_accepted_live=False)
        self.save_temporal([changed_trial], original)
        with self.assertRaisesRegex(ValueError, "final/sticky"):
            report_run(self.directory, plots=False)

    def test_temporal_negative_latch_final_differs_from_raw_and_last_frame_decision(self):
        self.temporal_profile()
        trial, frames = self.temporal_fixture(["SPOOF"] * 4 + ["UNKNOWN"] * 6, index=15)
        self.assertEqual(frames[-1]["pad_label"], "UNKNOWN")
        self.assertEqual(frames[-1]["decision_label"], "UNKNOWN")
        self.assertEqual(trial["final_decision"], "SPOOF")
        self.save_temporal([trial], frames)
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["metrics"]["apcer_replay_video_percent"], 0)

    def test_temporal_epoch_change_clears_negative_latch_and_cannot_be_hidden(self):
        self.temporal_profile()
        trial, frames = self.temporal_fixture(["SPOOF"] * 4 + ["UNKNOWN"], index=15,
                                              epochs=[0, 0, 0, 0, 1],
                                              invalidations=[None] * 4 + ["TRACK_REACQUIRED"])
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        self.save_temporal([trial], frames)
        report_run(self.directory, plots=False)
        frames[-1]["continuity_epoch"] = 0
        self.save_temporal([trial], frames)
        with self.assertRaisesRegex(ValueError, "track key"):
            report_run(self.directory, plots=False)

    def test_temporal_post_cleanup_expiry_and_finish_clock_tampering(self):
        self.temporal_profile()
        trial, frames = self.temporal_fixture(["LIVE"] * 4, finish_ms=1800)
        self.assertTrue(trial["ever_accepted_live"])
        self.assertEqual(frames[-1]["decision_label"], "LIVE")
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        self.save_temporal([trial], frames)
        report_run(self.directory, plots=False)
        metadata = json.loads(trial["camera_metadata_json"])
        for finish in (1301, None, 1299):
            changed = dict(metadata, decision_finish_timestamp_ms=finish)
            changed_trial = dict(trial, camera_metadata_json=json.dumps(changed))
            self.save_temporal([changed_trial], frames)
            with self.subTest(finish=finish), self.assertRaises(ValueError):
                report_run(self.directory, plots=False)

    def test_temporal_stale_raw_spoof_must_be_veto_only_never_eligible_negative(self):
        self.temporal_profile()
        trial, frames = self.temporal_fixture(["SPOOF", "LIVE", "LIVE", "LIVE", "LIVE"],
                                              invalidations=["STALE_FRAME"] + [None] * 4)
        self.assertFalse(trial["ever_accepted_live"])
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        self.save_temporal([trial], frames)
        report_run(self.directory, plots=False)
        diagnostics = json.loads(frames[0]["quality_json"])
        diagnostics["temporal_input"]["spoof_veto_only"] = False
        frames[0]["quality_json"] = json.dumps(diagnostics)
        self.save_temporal([trial], frames)
        with self.assertRaisesRegex(ValueError, "veto-only"):
            report_run(self.directory, plots=False)

    def test_temporal_rejects_fabricated_score_track_age_and_missing_columns(self):
        self.temporal_profile()
        trial, original = self.temporal_fixture(["LIVE"] * 4)
        for mutate in ("score", "track", "age"):
            frames = [dict(row) for row in original]
            diagnostics = json.loads(frames[0]["quality_json"])
            if mutate == "score":
                diagnostics["temporal_input"]["score"] = .99
            elif mutate == "track":
                diagnostics["tracks"][0]["tracking_status"] = "OCCLUDED"
            else:
                diagnostics["frame_age_ms"] = -1
            frames[0]["quality_json"] = json.dumps(diagnostics)
            self.save_temporal([trial], frames)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                report_run(self.directory, plots=False)
        self.save([trial], [{key: row[key] for key in FRAME_COLUMNS} for row in original])
        with self.assertRaisesRegex(ValueError, "diagnostics"):
            report_run(self.directory, plots=False)

    def test_temporal_error_recovery_allows_missing_final_only_with_interruption_reason(self):
        self.temporal_profile()
        trial, frames = self.temporal_fixture(["LIVE"] * 4, error=True)
        metadata = json.loads(trial["camera_metadata_json"])
        metadata.pop("temporal_final")
        metadata["decision_finish_timestamp_ms"] = None
        trial.update(notes="EXAMPLE_ONLY; INTERRUPTED: recovered pending attempt",
                     camera_metadata_json=json.dumps(metadata))
        self.save_temporal([trial], frames)
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["counts"]["final_decisions"]["ERROR"], 1)
        self.assertTrue(trial["ever_accepted_live"])
        trial["notes"] = "EXAMPLE_ONLY; unrelated ERROR without recovery"
        self.save_temporal([trial], frames)
        with self.assertRaisesRegex(ValueError, "recovery"):
            report_run(self.directory, plots=False)

    def test_temporal_finish_metadata_types_and_profile_fingerprint_are_strict(self):
        self.temporal_profile()
        trial, frames = self.temporal_fixture(["LIVE"] * 4)
        metadata = json.loads(trial["camera_metadata_json"])
        metadata["temporal_final"]["ever_accepted_live"] = 1
        trial["camera_metadata_json"] = json.dumps(metadata)
        self.save_temporal([trial], frames)
        with self.assertRaisesRegex(ValueError, "boolean"):
            report_run(self.directory, plots=False)
        self.config["optimization"] = dict(self.config["optimization"], profile="WRONG")
        write_json(self.directory / "config.json", self.config)
        with self.assertRaisesRegex(ValueError, "Optimization"):
            report_run(self.directory, plots=False)

    def test_temporal_missing_face_and_multiface_preserve_sticky_but_revoke_current_live(self):
        self.temporal_profile()
        for final_label, count in (("NO_FACE", 0), ("UNKNOWN", 2)):
            trial, frames = self.temporal_fixture(["LIVE"] * 4 + [final_label],
                                                  face_counts=[1] * 4 + [count])
            self.assertTrue(trial["ever_accepted_live"])
            self.assertEqual(trial["final_decision"], final_label)
            self.save_temporal([trial], frames)
            result = report_run(self.directory, plots=False)
            self.assertEqual(result["counts"]["nonresponse_trials"], 1)

    def test_temporal_freshness_limit_comes_from_frozen_parameters(self):
        self.temporal_profile(max_gap_ms=250, spoof_hold_ms=250)
        trial, frames = self.temporal_fixture(["SPOOF"], invalidations=["STALE_FRAME"])
        frames[0]["timestamp_ms"] = frames[0]["decision_timestamp_ms"] - 300
        diagnostics = json.loads(frames[0]["quality_json"])
        diagnostics["frame_age_ms"] = 300
        diagnostics["tracks"][0]["last_seen_ms"] = frames[0]["timestamp_ms"]
        frames[0]["quality_json"] = json.dumps(diagnostics)
        self.save_temporal([trial], frames)
        report_run(self.directory, plots=False)

    def test_baseline_diagnostics_and_recovery_do_not_require_temporal_metadata(self):
        self.temporal_profile()
        optimization = self.config["optimization"]
        optimization["profile"] = optimization["settings"]["profile"] = "baseline_diagnostics"
        optimization["settings"].update(decision_policy="last_frame_v1", temporal=None)
        self.config["fingerprint"]["decision_policy"] = "last_frame_v1"
        self.config["fingerprint_sha256"] = digest(self.config["fingerprint"])
        write_json(self.directory / "config.json", self.config)
        trial = self.trial(frames_processed=1, camera_metadata_json="{}")
        frame = self.frame(trial, decision_label="LIVE", decision_reason="SYNTHETIC",
                           ever_accepted_live=True, face_track_id=1, continuity_epoch=0,
                           quality_json=json.dumps({"temporal_input": None}),
                           decision_ms=.1, decision_timestamp_ms=1000)
        self.save_temporal([trial], [frame])
        report_run(self.directory, plots=False)
        self.assertIn("diagnostics do not enable temporal", (self.directory / "REPORT.md").read_text())
        recovered = self.trial(decision="ERROR", frames_processed=0, camera_metadata_json="{}",
                               notes="EXAMPLE_ONLY; INTERRUPTED: recovered before first frame")
        self.save_temporal([recovered], [])
        result = report_run(self.directory, plots=False)
        self.assertEqual(result["counts"]["final_decisions"]["ERROR"], 1)

    @unittest.skipUnless(importlib.util.find_spec("matplotlib"), "optional matplotlib dependency absent")
    def test_actual_metadata_plots_are_generated_without_face_pixels(self):
        trial = self.trial(frames_processed=1)
        self.save([trial], [self.frame(trial)])
        result = report_run(self.directory, plots=True)
        self.assertEqual(result["plots"]["status"], "GENERATED")
        self.assertEqual(len(result["plots"]["files"]), 3)
        for name in result["plots"]["files"]:
            path = self.directory / name
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.save([], [])
        empty = report_run(self.directory, plots=True)
        self.assertEqual(empty["plots"]["files"], [])
        self.assertFalse((self.directory / "latency.png").exists())
