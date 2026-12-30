"""EXAMPLE_ONLY injected measurements; these tests establish no PAD accuracy."""

from dataclasses import asdict, replace
import json
import unittest
from unittest.mock import Mock, patch

import numpy as np

from evaluation.pad_runner import DIAGNOSTIC_FRAME_COLUMNS, FRAME_COLUMNS, run_trial
from src.config import DEFAULT_LIVENESS_CONFIG, load_config
from src.core.types import FaceDetection, Frame, PADResult
from src.vision.adaptive_quality import AdaptiveQualityConfig
from src.vision.temporal_decision import TemporalConfig


class Clock:
    def __init__(self):
        self.value = 0

    def __call__(self):
        self.value += .02
        return self.value


class Source:
    def __init__(self, clock):
        self.clock = clock
        self.frames = 0
        self.closed = False

    def open(self):
        self.closed = False

    def read(self):
        self.clock.value += .35
        self.frames += 1
        return Frame(self.frames, round(self.clock.value * 1000), np.zeros((80, 80, 3), np.uint8))

    def close(self):
        self.closed = True


class TexturedSource(Source):
    def __init__(self, clock):
        super().__init__(clock)
        self.image = np.random.default_rng(123).integers(0, 256, (160, 200, 3), dtype=np.uint8)

    def read(self):
        self.clock.value += .1
        self.frames += 1
        return Frame(self.frames, round(self.clock.value * 1000), self.image)


class PADRunnerTests(unittest.TestCase):
    def setUp(self):
        self.config = replace(load_config(DEFAULT_LIVENESS_CONFIG), warmup_frames=0)
        self.clock = Clock()
        self.source = Source(self.clock)
        self.face = FaceDetection((20, 20, 40, 40), .99)
        self.detector = Mock()
        self.detector.detect.return_value = [self.face]
        self.pad = Mock()
        self.pad.check.return_value = PADResult("SPOOF", .1, "SPOOF_THRESHOLD_MET")
        self.spec = dict(run_id="EXAMPLE_ONLY", trial_id="T03_P01_001", person_id="P01",
                         ground_truth="SPOOF", attack_type="PHONE_PHOTO", lighting="normal",
                         distance_cm=60, angle_deg=0, display_device="example_phone",
                         source_id="EXAMPLE_ONLY", phase="pilot", duration_seconds=5,
                         notes="EXAMPLE_ONLY", repeat_of="")

    def run_example(self, **kwargs):
        return run_trial(self.config, self.spec, source=self.source, detector=self.detector,
                         pad=self.pad, clock=self.clock, display_factory=None, countdown_seconds=0,
                         **kwargs)

    def test_real_adapter_contract_is_identity_independent_and_retains_final_score(self):
        trial, frames = self.run_example()
        self.assertEqual(trial["final_decision"], "SPOOF")
        self.assertTrue(trial["valid_processed"])
        self.assertFalse(trial["ever_accepted_live"])
        self.assertTrue(self.source.closed)
        self.assertGreater(len(frames), 1)
        self.assertEqual(trial["frames_processed"], len(frames))
        self.assertAlmostEqual(trial["avg_fps"], len(frames) / trial["measured_seconds"])
        self.assertTrue(all(f["pipeline_ms"] >= f["inference_ms"] >= 0 for f in frames))
        # No membership, identity or enrollment field enters the real PAD call.
        self.assertEqual(self.pad.check.call_args.args[1], self.face)

    def test_transient_live_sticky_survives_final_spoof(self):
        self.pad.check.side_effect = [PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")] + [
            PADResult("SPOOF", .01, "SPOOF_THRESHOLD_MET")] * 50
        trial, _ = self.run_example()
        self.assertEqual(trial["final_decision"], "SPOOF")
        self.assertTrue(trial["ever_accepted_live"])

    def test_no_face_is_nonresponse_never_passes(self):
        self.detector.detect.return_value = []
        trial, frames = self.run_example()
        self.assertEqual(trial["final_decision"], "NO_FACE")
        self.assertFalse(trial["valid_processed"])
        self.assertFalse(trial["ever_accepted_live"])
        self.pad.check.assert_not_called()
        self.assertTrue(all(f["inference_ms"] is None for f in frames))

    def test_uncertain_is_not_binary_even_with_score(self):
        self.pad.check.return_value = PADResult("UNCERTAIN", .5, "INCONCLUSIVE_SCORE")
        trial, frames = self.run_example()
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        self.assertFalse(trial["valid_processed"])
        self.assertFalse(trial["ever_accepted_live"])
        self.assertTrue(all(f["inference_ms"] is not None for f in frames))

    def test_unscored_context_has_no_inference_timing_sample(self):
        self.pad.check.return_value = PADResult("UNCERTAIN", None, "INSUFFICIENT_CONTEXT")
        trial, frames = self.run_example()
        self.assertFalse(trial["valid_processed"])
        self.assertTrue(all(f["inference_ms"] is None for f in frames))

    def test_any_multiface_contaminates_trial_keeps_prior_acceptance(self):
        self.detector.detect.side_effect = [[self.face], [self.face, self.face]] + [[self.face]] * 50
        self.pad.check.return_value = PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")
        trial, _ = self.run_example()
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        self.assertFalse(trial["valid_processed"])
        self.assertTrue(trial["ever_accepted_live"])
        self.assertIn("MULTI_FACE", trial["notes"])

    def test_model_error_retains_prior_live_and_closes(self):
        self.pad.check.side_effect = [PADResult("LIVE", .99, "LIVE_THRESHOLD_MET"), RuntimeError("model failed")]
        trial, frames = self.run_example()
        self.assertEqual(trial["final_decision"], "ERROR")
        self.assertFalse(trial["valid_processed"])
        self.assertTrue(trial["ever_accepted_live"])
        self.assertEqual(len(frames), 1)
        self.assertTrue(self.source.closed)
        self.assertIn("model failed", trial["notes"])

    def test_invalid_live_score_fails_closed(self):
        for score in (None, float("nan"), float("inf"), -1, 2, True):
            with self.subTest(score=score):
                self.pad.check.return_value = PADResult("LIVE", score, "malformed")
                trial, _ = self.run_example()
                self.assertEqual(trial["final_decision"], "ERROR")
                self.assertFalse(trial["ever_accepted_live"])

    def test_each_trial_resets_sticky_flag(self):
        self.pad.check.return_value = PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")
        first, _ = self.run_example()
        self.detector.detect.return_value = []
        second, _ = self.run_example()
        self.assertTrue(first["ever_accepted_live"])
        self.assertFalse(second["ever_accepted_live"])
        self.assertEqual(second["final_decision"], "NO_FACE")

    def test_countdown_does_not_score_or_accept(self):
        trial, frames = run_trial(self.config, self.spec, source=self.source,
                                  detector=self.detector, pad=self.pad, clock=self.clock,
                                  display_factory=None, countdown_seconds=3)
        self.assertGreater(self.source.frames, len(frames))
        self.assertEqual(self.pad.check.call_count, len(frames))
        self.assertGreaterEqual(frames[0]["timestamp_ms"], 3000)
        self.assertGreaterEqual(trial["measured_seconds"], 5)

    def test_ui_abort_and_cleanup_failure_both_retained(self):
        ui = Mock()
        ui.show.return_value = False
        self.source.close = Mock(side_effect=RuntimeError("release failed"))
        trial, _ = run_trial(self.config, self.spec, source=self.source,
                              detector=self.detector, pad=self.pad, clock=self.clock,
                              display_factory=lambda: ui, countdown_seconds=0)
        self.assertEqual(trial["final_decision"], "ERROR")
        self.assertIn("OPERATOR_ABORT", trial["notes"])
        self.assertIn("release failed", trial["notes"])
        ui.close.assert_called_once()

    def test_initialization_failure_is_retained_and_source_closed(self):
        self.source.open = Mock(side_effect=RuntimeError("camera unavailable"))
        trial, frames = self.run_example()
        self.assertEqual(trial["final_decision"], "ERROR")
        self.assertEqual(frames, [])
        self.assertTrue(self.source.closed)

    def test_records_reported_camera_and_observed_sizes_without_assuming_request(self):
        def info():
            return {"requested": {"width": 640, "height": 480, "fps": 30},
                    "reported": {"width": 80., "height": 80., "fps": 15.},
                    "backend": {"requested": "auto", "reported": "EXAMPLE_BACKEND"},
                    "is_open": not self.source.closed, "warnings": ["EXAMPLE_ONLY: size request rejected"]}

        self.source.info = Mock(side_effect=info)
        result, _ = self.run_example()
        metadata = json.loads(result["camera_metadata_json"])
        self.assertEqual(metadata["requested"]["width"], self.config.camera.width)
        self.assertEqual(metadata["source_info"]["reported"]["width"], 80.)
        self.assertEqual(metadata["source_info"]["reported"]["fps"], 15.)
        self.assertEqual(metadata["actual_frame_sizes"], [[80, 80]])
        self.assertFalse(metadata["source_info"]["is_open"])
        self.assertIn("size request rejected", metadata["source_info"]["warnings"][0])
        self.assertEqual(metadata["source_info_status"], "REPORTED")
        self.assertEqual(self.source.info.call_count, 2)

    def test_missing_optional_source_info_is_explicitly_unknown(self):
        result, _ = self.run_example()
        metadata = json.loads(result["camera_metadata_json"])
        self.assertEqual(metadata["source_info_status"], "NOT_EXPOSED")
        self.assertIsNone(metadata["source_info"])
        self.assertEqual(metadata["actual_frame_sizes"], [[80, 80]])
        self.assertEqual(result["final_decision"], "SPOOF")

    def test_malformed_camera_metadata_fails_closed_and_cleanup_still_runs(self):
        for snapshot in ({"fps": float("nan")}, {"image": np.zeros((2, 2))}, "not metadata"):
            with self.subTest(snapshot=type(snapshot).__name__):
                self.source.info = Mock(return_value=snapshot)
                result, frames = self.run_example()
                self.assertEqual(result["final_decision"], "ERROR")
                self.assertFalse(result["ever_accepted_live"])
                self.assertEqual(frames, [])
                self.assertTrue(self.source.closed)
                self.assertEqual(json.loads(result["camera_metadata_json"])["source_info_status"], "ERROR")

    def test_clock_rollback_at_loop_boundary_is_error_not_a_longer_trial(self):
        real_detect = self.detector.detect

        def roll_back_after_first_frame(row):
            if row["frame_idx"] == 0:
                self.clock.value -= .10

        self.pad.check.return_value = PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")
        result, frames = self.run_example(on_frame=roll_back_after_first_frame)
        self.assertEqual(result["final_decision"], "ERROR")
        self.assertTrue(result["ever_accepted_live"])
        self.assertEqual(len(frames), 1)
        self.assertIn("clock moved backwards", result["notes"])
        self.assertIsNone(result["measured_seconds"])
        self.assertIsNone(result["decision_latency_ms"])
        self.assertIsNone(result["avg_fps"])
        self.assertTrue(self.source.closed)
        self.assertEqual(real_detect.call_count, 1)

    def test_clock_failure_and_source_release_failure_still_close_ui(self):
        ui = Mock()
        ui.show.return_value = True

        def clock_failure_after_frame(row):
            self.clock.value = float("nan")

        self.source.close = Mock(side_effect=RuntimeError("release failed"))
        result, frames = run_trial(self.config, self.spec, source=self.source,
                                  detector=self.detector, pad=self.pad, clock=self.clock,
                                  display_factory=lambda: ui, countdown_seconds=0,
                                  on_frame=clock_failure_after_frame)
        self.assertEqual(result["final_decision"], "ERROR")
        self.assertEqual(len(frames), 1)
        self.assertIn("non-finite", result["notes"])
        self.assertIn("release failed", result["notes"])
        self.assertIsNone(result["measured_seconds"])
        self.assertIsNone(result["avg_fps"])
        self.source.close.assert_called_once()
        ui.close.assert_called_once()

    def test_countdown_clock_failure_records_error_and_closes_before_any_inference(self):
        self.clock.value = float("inf")
        result, frames = self.run_example()
        self.assertEqual(result["final_decision"], "ERROR")
        self.assertEqual(frames, [])
        self.assertFalse(result["ever_accepted_live"])
        self.assertIsNone(result["decision_latency_ms"])
        self.assertIsNone(result["avg_fps"])
        self.pad.check.assert_not_called()
        self.assertTrue(self.source.closed)


class OptimizedPADRunnerTests(unittest.TestCase):
    def setUp(self):
        self.config = replace(load_config(DEFAULT_LIVENESS_CONFIG), warmup_frames=0)
        self.clock = Clock()
        self.source = TexturedSource(self.clock)
        self.face = FaceDetection((70., 50., 120., 100.), .99, blur_score=500.)
        self.detector = Mock(spec=["detect"])
        self.detector.detect.return_value = [self.face]
        self.pad = Mock(spec=["check"])
        self.pad.check.return_value = PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")
        self.spec = dict(run_id="EXAMPLE_ONLY", trial_id="T01_P01_001", person_id="P01",
                         ground_truth="LIVE", attack_type="NONE", lighting="normal", distance_cm=60,
                         angle_deg=0, display_device="", source_id="EXAMPLE_ONLY", phase="pilot",
                         duration_seconds=5, notes="EXAMPLE_ONLY", repeat_of="")

    def settings(self, temporal=TemporalConfig(), policy="temporal_v2"):
        return {"profile": "EXAMPLE_ONLY", "decision_policy": policy,
                "temporal": asdict(temporal) if policy == "temporal_v2" else None,
                "quality": asdict(AdaptiveQualityConfig()), "tracking": True}

    def run_example(self, **changes):
        arguments = dict(source=self.source, detector=self.detector, pad=self.pad, clock=self.clock,
                         display_factory=None, countdown_seconds=0, optimization=self.settings())
        arguments.update(changes)
        return run_trial(self.config, self.spec, **arguments)

    def test_diagnostic_schema_is_separate_and_baseline_remains_legacy(self):
        _, baseline = self.run_example(optimization=None)
        self.assertEqual(set(baseline[0]), set(FRAME_COLUMNS))
        trial, frames = self.run_example()
        self.assertEqual(set(frames[0]), set(DIAGNOSTIC_FRAME_COLUMNS))
        self.assertTrue(all(row["pad_score"] == .99 and row["pad_label"] == "LIVE" for row in frames))
        self.assertEqual(frames[0]["decision_label"], "UNKNOWN")
        self.assertEqual(trial["final_decision"], "LIVE")
        self.assertTrue(trial["ever_accepted_live"])
        self.assertTrue(self.source.closed)

    def test_transient_raw_live_never_becomes_accepted_temporal_live(self):
        self.pad.check.side_effect = [PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")] + [
            PADResult("SPOOF", .05, "SPOOF_THRESHOLD_MET")] * 100
        trial, frames = self.run_example()
        self.assertEqual(frames[0]["pad_label"], "LIVE")
        self.assertFalse(trial["ever_accepted_live"])
        self.assertNotEqual(trial["final_decision"], "LIVE")
        self.assertTrue(all(row["decision_label"] != "LIVE" for row in frames))

    def test_any_spoof_veto_blocks_later_raw_live(self):
        self.pad.check.side_effect = [PADResult("SPOOF", .05, "SPOOF_THRESHOLD_MET")] * 4 + [
            PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")] * 100
        trial, frames = self.run_example()
        self.assertTrue(any(row["pad_label"] == "LIVE" for row in frames))
        self.assertTrue(any(row["decision_label"] == "SPOOF" for row in frames))
        self.assertFalse(trial["ever_accepted_live"])
        self.assertNotEqual(trial["final_decision"], "LIVE")
        metadata = json.loads(trial["camera_metadata_json"])
        self.assertTrue(metadata["temporal_final"]["spoof_veto"])

    def test_quality_skip_does_not_hold_positive_but_preserves_sticky_history(self):
        def result(*_):
            return PADResult("LIVE", .99, "LIVE_THRESHOLD_MET") if self.source.frames < 5 else PADResult(reason="LOW_QUALITY")

        self.pad.check.side_effect = result
        trial, frames = self.run_example()
        self.assertTrue(trial["ever_accepted_live"])
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        self.assertEqual(frames[-1]["pad_label"], "UNKNOWN")
        self.assertEqual(frames[-1]["decision_label"], "UNKNOWN")
        evidence = json.loads(frames[-1]["quality_json"])["temporal_input"]
        self.assertIsNone(evidence["score"])
        self.assertFalse(evidence["quality_good"])

    def test_negative_latch_can_finish_spoof_after_current_quality_skip(self):
        self.pad.check.side_effect = lambda *_: (PADResult("SPOOF", .05, "SPOOF_THRESHOLD_MET")
                                                 if self.source.frames < 5 else PADResult(reason="LOW_QUALITY"))
        settings = self.settings(TemporalConfig(hold_spoof=False, final_negative_latch=True))
        trial, frames = self.run_example(optimization=settings)
        self.assertEqual(frames[-1]["pad_label"], "UNKNOWN")
        self.assertEqual(frames[-1]["decision_label"], "UNKNOWN")
        self.assertEqual(trial["final_decision"], "SPOOF")
        self.assertFalse(trial["ever_accepted_live"])
        self.assertIn("SUSTAINED_NEGATIVE_TRIAL_EVIDENCE", trial["notes"])

    def test_post_inference_age_prevents_slow_raw_live_acceptance(self):
        def slow(*_):
            self.clock.value += .6
            return PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")

        self.pad.check.side_effect = slow
        trial, frames = self.run_example()
        self.assertFalse(trial["ever_accepted_live"])
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        self.assertTrue(all(row["pad_score"] == .99 for row in frames))
        for row in frames:
            diagnostic = json.loads(row["quality_json"])
            self.assertGreater(diagnostic["frame_age_ms"], 500)
            self.assertEqual(diagnostic["temporal_input"]["invalidate_reason"], "STALE_FRAME")
            self.assertIsNone(diagnostic["temporal_input"]["score"])

    def test_untrusted_spoof_sets_veto_without_classifying_stale_frame(self):
        def result(*_):
            if self.source.frames == 1:
                self.clock.value += .6
                return PADResult("SPOOF", .05, "SPOOF_THRESHOLD_MET")
            return PADResult("LIVE", .99, "LIVE_THRESHOLD_MET")

        self.pad.check.side_effect = result
        trial, frames = self.run_example()
        first = json.loads(frames[0]["quality_json"])["temporal_input"]
        self.assertEqual(frames[0]["pad_label"], "SPOOF")
        self.assertEqual(frames[0]["decision_label"], "UNKNOWN")
        self.assertTrue(first["spoof_veto_only"])
        self.assertFalse(trial["ever_accepted_live"])
        self.assertTrue(json.loads(trial["camera_metadata_json"])["temporal_final"]["spoof_veto"])

    def test_future_arrival_timestamp_cannot_accept_raw_live(self):
        original_read = self.source.read
        self.source.read = lambda: replace(original_read(), timestamp_ms=round(self.clock.value * 1000) + 300)
        trial, frames = self.run_example()
        self.assertFalse(trial["ever_accepted_live"])
        self.assertTrue(all(json.loads(row["quality_json"])["temporal_input"]["invalidate_reason"] == "FUTURE_FRAME"
                            for row in frames))

    def test_reacquired_track_is_not_fresh_positive_evidence(self):
        self.config = replace(self.config, tracker=replace(self.config.tracker, reacquire_max_ms=500))
        self.detector.detect.side_effect = lambda _: [] if self.source.frames == 2 else [self.face]
        _, frames = self.run_example()
        recovered = next(row for row in frames if json.loads(row["quality_json"])["selected_tracking_status"] == "REACQUIRED")
        self.assertEqual(recovered["pad_label"], "LIVE")
        self.assertEqual(recovered["decision_label"], "UNKNOWN")
        self.assertEqual(recovered["continuity_epoch"], 1)
        self.assertEqual(json.loads(recovered["quality_json"])["temporal_input"]["invalidate_reason"], "TRACK_REACQUIRED")

    def test_finish_rechecks_actual_clock_after_ui_and_cleanup(self):
        def delayed_close():
            self.source.closed = True
            self.clock.value += 1

        self.source.close = delayed_close
        trial, frames = self.run_example()
        self.assertEqual(frames[-1]["decision_label"], "LIVE")
        self.assertEqual(trial["final_decision"], "UNKNOWN")
        metadata = json.loads(trial["camera_metadata_json"])
        self.assertGreater(metadata["decision_finish_timestamp_ms"], frames[-1]["decision_timestamp_ms"] + 500)
        self.assertEqual(metadata["temporal_final"]["reason"], "EVIDENCE_EXPIRED")

    def test_diagnostics_record_original_geometry_scores_and_model_timing(self):
        before = self.source.image.copy()
        trial, frames = self.run_example()
        row = frames[0]
        diagnostic = json.loads(row["quality_json"])
        self.assertEqual(diagnostic["quality"]["detection"]["faces"][0]["bbox_original"], list(self.face.bbox))
        self.assertEqual(diagnostic["tracks"][0]["bbox"], list(self.face.bbox))
        self.assertEqual(diagnostic["temporal_input"]["track_key"], [row["face_track_id"], row["continuity_epoch"]])
        self.assertGreaterEqual(row["decision_timestamp_ms"], row["timestamp_ms"])
        self.assertGreater(row["decision_ms"], 0)
        self.assertGreater(row["inference_ms"], 0)
        self.assertGreaterEqual(row["pipeline_ms"], row["inference_ms"])
        self.assertEqual(self.pad.check.call_args.args[1].bbox, self.face.bbox)
        self.assertIs(self.pad.check.call_args.args[0], self.source.image)
        np.testing.assert_array_equal(self.source.image, before)

    def test_raw_diagnostic_profile_keeps_raw_decisions_and_resets_each_trial(self):
        settings = self.settings(policy="last_frame_v1")
        trial, frames = self.run_example(optimization=settings)
        self.assertEqual(trial["final_decision"], "LIVE")
        self.assertTrue(all(row["decision_label"] == row["pad_label"] for row in frames))
        self.assertTrue(all(json.loads(row["quality_json"])["temporal_input"] is None for row in frames))
        self.pad.check.return_value = PADResult(reason="INSUFFICIENT_CONTEXT")
        second, _ = self.run_example()
        self.assertFalse(second["ever_accepted_live"])

    def test_optimized_ui_shows_raw_and_decision_without_authorization(self):
        ui = Mock()
        ui.show.return_value = False
        trial, _ = self.run_example(display_factory=lambda: ui)
        lines = ui.show.call_args.args[1]
        self.assertTrue(any("RAW PAD: LIVE | DECISION: UNKNOWN" in line for line in lines))
        self.assertIn("CLASSIFIER ONLY; NO CONTROL", lines)
        self.assertEqual(trial["final_decision"], "ERROR")
        self.assertFalse(trial["ever_accepted_live"])
        ui.close.assert_called_once()

    def test_model_initialization_error_before_temporal_engine_has_replayable_metadata(self):
        for target, argument in (("FaceDetector", "detector"), ("PassivePAD", "pad")):
            with self.subTest(target=target), patch("evaluation.pad_runner." + target,
                                                  side_effect=RuntimeError("EXAMPLE_ONLY model initialization failed")):
                trial, frames = self.run_example(**{argument: None})
                metadata = json.loads(trial["camera_metadata_json"])
                self.assertEqual(trial["final_decision"], "ERROR")
                self.assertFalse(trial["ever_accepted_live"])
                self.assertEqual(frames, [])
                self.assertEqual(trial["frames_processed"], 0)
                self.assertIsNone(metadata["decision_finish_timestamp_ms"])
                self.assertEqual(metadata["optimization_profile"], "EXAMPLE_ONLY")
                self.assertEqual(metadata["temporal_final"]["status"], "ERROR")
                self.assertEqual(metadata["temporal_final"]["reason"], "PIPELINE_ERROR")
                self.assertFalse(metadata["temporal_final"]["ever_accepted_live"])
                self.assertTrue(self.source.closed)

    def test_model_initialization_failure_does_not_require_a_working_clock_for_error_metadata(self):
        bad_clock = Mock(side_effect=RuntimeError("EXAMPLE_ONLY clock unavailable"))
        with patch("evaluation.pad_runner.FaceDetector", side_effect=RuntimeError("EXAMPLE_ONLY model failed")):
            trial, frames = self.run_example(detector=None, clock=bad_clock)
        bad_clock.assert_not_called()
        self.assertEqual(frames, [])
        self.assertEqual(trial["final_decision"], "ERROR")
        self.assertIsNone(trial["measured_seconds"])
        self.assertIsNone(json.loads(trial["camera_metadata_json"])["decision_finish_timestamp_ms"])
        self.assertTrue(self.source.closed)


if __name__ == "__main__":
    unittest.main()
