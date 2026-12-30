"""Synthetic validation replay tests; never new empirical presentation trials."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.pad_ablation import analyze_run, main, replay_trial, write_ablation
from evaluation.pad_metrics import TRIAL_COLUMNS
from evaluation.pad_protocol import append_csv, digest, file_hash, write_json
from evaluation.pad_runner import EXTRA_TRIAL_COLUMNS, FRAME_COLUMNS
from src.vision.temporal_decision import TemporalConfig


class PADAblationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "pilot"
        self.source.mkdir()
        self.manifest = []
        for group, truth, attack in (("T01", "LIVE", "NONE"), ("T02", "SPOOF", "PRINT"),
                                     ("T03", "SPOOF", "PHONE_PHOTO"), ("T04", "SPOOF", "REPLAY_VIDEO")):
            for index in range(5):
                self.manifest.append(dict(
                    run_id="SYNTHETIC_ABLATION", trial_id=f"{group}_P01_{index+1:03d}",
                    person_id="P01", ground_truth=truth, attack_type=attack, lighting="normal",
                    distance_cm=60, angle_deg=0, display_device="NONE", source_id=f"UNIT_{attack}",
                    phase="pilot", duration_seconds=8, repeat_of="", notes="EXAMPLE_ONLY",
                ))
        fingerprint = {"decision_policy": "last_frame_v1", "commit": "SYNTHETIC",
                       "pad": {"live_threshold": .9, "spoof_threshold": .2}}
        self.config = {"run_id": "SYNTHETIC_ABLATION", "phase": "pilot", "planned_per_group": 5,
                       "fingerprint": fingerprint, "fingerprint_sha256": digest(fingerprint),
                       "manifest_sha256": digest(self.manifest)}
        self.save([], [])

    def frames(self, labels, trial_id=None, timestamps=None):
        frames = []
        for index, label in enumerate(labels):
            score = .95 if label == "LIVE" else .1 if label == "SPOOF" else None
            frames.append(dict(
                run_id="SYNTHETIC_ABLATION", trial_id=trial_id or self.manifest[0]["trial_id"],
                frame_idx=index, timestamp_ms=timestamps[index] if timestamps else index * 100,
                face_detected=label != "NO_FACE", pad_score=score, pad_label=label,
                inference_ms=1 if score is not None else None, pipeline_ms=4,
                face_count=0 if label == "NO_FACE" else 1,
                reason="LOW_QUALITY" if label == "UNKNOWN" else label,
            ))
        return frames

    def trial(self, index, frames, final=None, **changes):
        row = dict(self.manifest[index])
        row.pop("duration_seconds")
        row.update(
            start_time="2026-11-04T08:00:00+07:00", end_time="2026-11-04T08:00:08+07:00",
            final_decision=final or (frames[-1]["pad_label"] if frames else "NO_FACE"),
            ever_accepted_live=any(frame["pad_label"] == "LIVE" for frame in frames),
            decision_latency_ms=8000, avg_fps=len(frames) / 8, frames_processed=len(frames),
            measured_seconds=8, camera_metadata_json="",
        )
        row["valid_processed"] = row["final_decision"] in ("LIVE", "SPOOF")
        row.update(changes)
        return row

    def save(self, trials, frames):
        write_json(self.source / "config.json", self.config)
        write_json(self.source / "manifest.json", self.manifest)
        for name in ("trials.csv", "frame_predictions.csv"):
            (self.source / name).unlink(missing_ok=True)
        append_csv(self.source / "trials.csv", tuple(TRIAL_COLUMNS) + EXTRA_TRIAL_COLUMNS, trials)
        append_csv(self.source / "frame_predictions.csv", FRAME_COLUMNS, frames)

    def test_negative_hold_is_only_variable_and_improves_only_final_negative_tail(self):
        trial_id = self.manifest[15]["trial_id"]
        frames = self.frames(["SPOOF"] * 4 + ["UNKNOWN"], trial_id)
        self.save([self.trial(15, frames)], frames)
        document, decisions, prefixes = analyze_run(self.source)
        no_hold = document["variants"]["strict_fresh"]
        hold = document["variants"]["strict_hold"]
        self.assertEqual(no_hold["all_attempts"]["counts"]["nonresponse_trials"], 1)
        self.assertEqual(hold["all_attempts"]["counts"]["binary_trials"], 1)
        self.assertEqual(hold["all_attempts"]["metrics"]["attack_accept_rate_percent"], 0)
        left, right = dict(no_hold["config"]), dict(hold["config"])
        self.assertFalse(left.pop("hold_spoof"))
        self.assertTrue(right.pop("hold_spoof"))
        self.assertEqual(left, right)
        self.assertEqual(len(decisions), 4)
        self.assertEqual(len(prefixes), 20)
        rolling = dict(document["variants"]["rolling_hold"]["config"])
        latched = dict(document["variants"]["rolling_negative_latch"]["config"])
        held = dict(hold["config"])
        self.assertFalse(held.pop("keep_scored_gray"))
        self.assertTrue(rolling.pop("keep_scored_gray"))
        self.assertEqual(held, rolling)
        rolling = dict(document["variants"]["rolling_hold"]["config"])
        self.assertFalse(rolling.pop("final_negative_latch"))
        self.assertTrue(latched.pop("final_negative_latch"))
        self.assertEqual(rolling, latched)

    def test_prefix_is_causal_and_ground_truth_cannot_change_decisions(self):
        frames = self.frames(["LIVE"] * 4 + ["SPOOF"] * 4)
        trial = self.trial(0, frames)
        _, _, full = replay_trial(trial, frames, TemporalConfig())
        _, _, short = replay_trial(self.trial(0, frames[:4]), frames[:4], TemporalConfig())
        for left, right in zip(full[:4], short):
            for key in ("status", "reason", "ever_accepted_live", "current_live_allowed"):
                self.assertEqual(left[key], right[key])
        changed_truth = dict(trial, ground_truth="SPOOF", attack_type="REPLAY_VIDEO", person_id="P02")
        _, _, alternate = replay_trial(changed_truth, frames, TemporalConfig())
        self.assertEqual([row["status"] for row in full], [row["status"] for row in alternate])
        self.assertEqual(full[3]["status"], "LIVE")
        self.assertEqual(full[-1]["status"], "UNKNOWN")

    def test_temporal_sticky_is_not_copied_from_any_raw_frame_live(self):
        frames = self.frames(["LIVE", "UNKNOWN", "SPOOF", "SPOOF", "SPOOF", "SPOOF"])
        trial = self.trial(0, frames)
        self.assertTrue(trial["ever_accepted_live"])
        updated, detail, _ = replay_trial(trial, frames, TemporalConfig())
        self.assertEqual(updated["final_decision"], "UNKNOWN")
        self.assertFalse(updated["ever_accepted_live"])
        self.assertTrue(detail["source_ever_any_frame_live"])

    def test_error_preserves_causal_earlier_acceptance_but_final_is_error(self):
        frames = self.frames(["LIVE"] * 4)
        updated, _, prefixes = replay_trial(self.trial(0, frames, "ERROR"), frames, TemporalConfig())
        self.assertEqual(updated["final_decision"], "ERROR")
        self.assertFalse(updated["valid_processed"])
        self.assertTrue(updated["ever_accepted_live"])
        self.assertTrue(prefixes[-1]["current_live_allowed"])

    def test_unscored_samples_never_gain_scores_or_live(self):
        frames = self.frames(["UNKNOWN"] * 8)
        updated, detail, prefixes = replay_trial(self.trial(0, frames), frames, TemporalConfig())
        self.assertEqual(updated["final_decision"], "UNKNOWN")
        self.assertFalse(updated["ever_accepted_live"])
        self.assertIsNone(detail["first_live_observation_ms"])
        self.assertTrue(all(row["source_score"] is None for row in prefixes))

    def test_rolling_gray_retains_history_but_current_gray_or_unscored_never_live(self):
        frames = self.frames(["LIVE", "LIVE", "UNKNOWN", "LIVE"])
        frames[2].update(pad_score=.5, inference_ms=1, reason="INCONCLUSIVE_SCORE")
        trial = self.trial(0, frames)
        strict, _, _ = replay_trial(trial, frames, TemporalConfig())
        rolling, _, prefixes = replay_trial(trial, frames, TemporalConfig(keep_scored_gray=True))
        self.assertEqual(strict["final_decision"], "UNKNOWN")
        self.assertEqual(rolling["final_decision"], "LIVE")
        self.assertFalse(prefixes[2]["current_live_allowed"])
        self.assertTrue(prefixes[3]["current_live_allowed"])
        frames[2].update(pad_score=None, inference_ms=None, reason="LOW_QUALITY")
        unscored, _, _ = replay_trial(trial, frames, TemporalConfig(keep_scored_gray=True))
        self.assertEqual(unscored["final_decision"], "UNKNOWN")
        self.assertFalse(unscored["ever_accepted_live"])

    def test_final_negative_latch_changes_only_finish_and_never_creates_live(self):
        frames = self.frames(["SPOOF"] * 4 + ["UNKNOWN"] * 6)
        trial = self.trial(15, frames)
        held, _, history = replay_trial(trial, frames, TemporalConfig(keep_scored_gray=True))
        latched, _, latched_history = replay_trial(
            trial, frames, TemporalConfig(keep_scored_gray=True, final_negative_latch=True))
        self.assertEqual(held["final_decision"], "UNKNOWN")
        self.assertEqual(latched["final_decision"], "SPOOF")
        self.assertEqual(history[-1]["status"], "UNKNOWN")
        self.assertEqual(latched_history[-1]["status"], "UNKNOWN")
        self.assertFalse(latched["ever_accepted_live"])
        frames.append(self.frames(["NO_FACE"])[0])
        frames[-1].update(frame_idx=10, timestamp_ms=1000)
        missing, _, _ = replay_trial(self.trial(15, frames), frames,
                                     TemporalConfig(keep_scored_gray=True, final_negative_latch=True))
        self.assertEqual(missing["final_decision"], "NO_FACE")

    def test_no_face_gap_and_multi_face_do_not_inherit_live_or_negative_hold(self):
        for labels, times in ((["SPOOF"] * 4 + ["NO_FACE"], None),
                              (["SPOOF"] * 4 + ["UNKNOWN"], [0, 100, 200, 300, 900])):
            frames = self.frames(labels, timestamps=times)
            updated, _, _ = replay_trial(self.trial(0, frames), frames, TemporalConfig())
            self.assertEqual(updated["final_decision"], "NO_FACE" if labels[-1] == "NO_FACE" else "UNKNOWN")
            self.assertFalse(updated["ever_accepted_live"])
        frames = self.frames(["UNKNOWN"] + ["LIVE"] * 4)
        frames[0]["face_count"] = 2
        updated, _, _ = replay_trial(self.trial(0, frames, "UNKNOWN"), frames, TemporalConfig())
        self.assertEqual(updated["final_decision"], "UNKNOWN")
        self.assertFalse(updated["ever_accepted_live"])

    def test_fresh_engine_per_trial_and_planned_only_separate_from_retained_retry(self):
        first_frames = self.frames(["SPOOF"] * 4)
        first = self.trial(0, first_frames)
        retry_id = first["trial_id"] + "_R001"
        retry_frames = self.frames(["LIVE"] * 4, retry_id)
        retry = self.trial(0, retry_frames, trial_id=retry_id, repeat_of=first["trial_id"])
        self.save([first, retry], first_frames + retry_frames)
        document, _, _ = analyze_run(self.source)
        for variant in document["variants"].values():
            self.assertEqual(variant["all_attempts"]["trials_completed"], 2)
            self.assertEqual(variant["planned_only"]["trials_completed"], 1)
            self.assertEqual(variant["all_attempts"]["counts"]["by_ground_truth"]["LIVE"]["ever_accepted_live"], 1)
        self.assertEqual(document["completion"]["retry_attempts"], 1)

    def test_empty_pilot_reports_null_metrics_not_success(self):
        document, details, prefixes = analyze_run(self.source)
        self.assertEqual(document["status"], "NOT_EVALUATED")
        self.assertEqual(details, [])
        self.assertEqual(prefixes, [])
        for variant in document["variants"].values():
            self.assertTrue(all(value is None for value in variant["all_attempts"]["metrics"].values()))
            self.assertIsNone(variant["decision_compute_ms"]["mean"])

    def test_source_and_cached_metrics_immutable_and_outputs_private(self):
        frames = self.frames(["LIVE"] * 4)
        self.save([self.trial(0, frames)], frames)
        write_json(self.source / "metrics.json", {"STALE_FAKE_METRIC": 100})
        before = {path.name: file_hash(path) for path in self.source.iterdir()}
        output = self.root / "ablation"
        result = write_ablation(self.source, output)
        after = {path.name: file_hash(path) for path in self.source.iterdir()}
        self.assertEqual(before, after)
        self.assertTrue(result["example_only"])
        self.assertEqual(result["baseline"]["all_attempts"]["trials_completed"], 1)
        self.assertEqual(output.stat().st_mode & 0o777, 0o700)
        for name in ("ablation.json", "REPORT.md", "trial_decisions.csv", "prefix_decisions.csv"):
            self.assertEqual((output / name).stat().st_mode & 0o777, 0o600)
        self.assertIn("EXAMPLE_ONLY", (output / "REPORT.md").read_text())
        self.assertTrue(all(value.startswith("NOT_EVALUABLE") for value in result["not_evaluable"].values()))
        with self.assertRaisesRegex(ValueError, "already exists"):
            write_ablation(self.source, output)
        with self.assertRaisesRegex(ValueError, "separate"):
            write_ablation(self.source, self.source / "nested")

    def test_refuses_official_test_and_incomplete_or_corrupt_frame_evidence(self):
        frames = self.frames(["LIVE"] * 4)
        self.save([self.trial(0, frames)], frames)
        self.config["phase"] = "test"
        write_json(self.source / "config.json", self.config)
        with self.assertRaisesRegex(ValueError, "official"):
            analyze_run(self.source)
        self.config["phase"] = "pilot"
        self.save([self.trial(0, frames, frames_processed=None)], frames)
        with self.assertRaisesRegex(ValueError, "complete"):
            analyze_run(self.source)
        frames[0]["pad_score"] = .1  # Deliberately contradict the unchanged LIVE threshold.
        self.save([self.trial(0, frames)], frames)
        with self.assertRaisesRegex(ValueError, "threshold"):
            analyze_run(self.source)

    def test_timing_is_real_decision_only_not_invented_inference_or_fps(self):
        frames = self.frames(["LIVE"] * 4)
        self.save([self.trial(0, frames)], frames)
        document, _, _ = analyze_run(self.source)
        for variant in document["variants"].values():
            self.assertEqual(variant["decision_compute_ms"]["samples"], 4)
            self.assertGreaterEqual(variant["decision_compute_ms"]["mean"], 0)
            self.assertIsNone(variant["all_attempts"]["metrics"]["fps_processed"])
            self.assertIsNone(variant["all_attempts"]["metrics"]["latency_p95_ms"])

    def test_cli_rejects_invalid_source_without_creating_output(self):
        output = self.root / "absent_output"
        with patch("sys.stderr"):
            self.assertEqual(main(["--run-dir", str(self.root / "missing"), "--output", str(output)]), 2)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
