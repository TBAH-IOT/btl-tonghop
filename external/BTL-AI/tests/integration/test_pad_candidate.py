"""EXAMPLE_ONLY real CPU model wiring, never presentation-attack accuracy."""

from dataclasses import asdict, replace
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from evaluation.pad_runner import DIAGNOSTIC_FRAME_COLUMNS, run_trial
from evaluation.pad_protocol import check_run, plan_run, save_trial
from evaluation.pad_report import report_run
from src.config import DEFAULT_LIVENESS_CONFIG, ROOT, load_config
from src.core.types import Frame
from src.vision.adaptive_quality import AdaptiveQualityConfig
from src.vision.face_detector import FaceDetector
from src.vision.passive_pad import PassivePAD
from src.vision.temporal_decision import TemporalConfig, TemporalDecision
from tests.integration.test_face_pipeline import composed_assignment_faces


_MODELS = (ROOT / "models/public_models/face_detection_yunet_2023mar.onnx",
           ROOT / "models/public_models/MiniFASNetV2.onnx")


@unittest.skipUnless(all(path.is_file() for path in _MODELS), "Optional pinned CPU models are not installed")
class PADCandidateIntegrationTests(unittest.TestCase):
    def test_real_models_feed_current_track_temporal_and_exact_replay_without_raw_capture(self):
        image = composed_assignment_faces()
        image[:, 320:] = 210  # Retain one public illustration; no live/attack ground truth.
        before = image.copy()

        class Clock:
            value = 0.
            def __call__(self):
                self.value += .001
                return self.value

        clock = Clock()

        class Source:
            closed = False
            frame_id = 0
            def open(self): pass
            def read(self):
                clock.value += .1
                self.frame_id += 1
                return Frame(self.frame_id, round(clock.value * 1000), image)
            def close(self): self.closed = True

        source = Source()
        config = replace(load_config(DEFAULT_LIVENESS_CONFIG), warmup_frames=0)
        temporal_config = TemporalConfig()
        quality = asdict(AdaptiveQualityConfig())
        quality["retry_scales"] = list(quality["retry_scales"])  # Frozen JSON settings contract.
        settings = {"profile": "EXAMPLE_ONLY", "decision_policy": "temporal_v2",
                    "temporal": asdict(temporal_config), "quality": quality, "tracking": True}
        spec = dict(run_id="EXAMPLE_ONLY", trial_id="T03_P01_001", person_id="P01", ground_truth="SPOOF",
                    attack_type="PHONE_PHOTO", lighting="fixture", distance_cm=60, angle_deg=0,
                    display_device="EXAMPLE_ONLY", source_id="PUBLIC_ILLUSTRATION_NOT_GROUND_TRUTH",
                    duration_seconds=5, notes="EXAMPLE_ONLY", phase="pilot", repeat_of="")
        pad = Mock(wraps=PassivePAD(config.pad))
        trial, frames = run_trial(config, spec, source=source, detector=FaceDetector(config.face_detector),
                                  pad=pad, clock=clock, display_factory=None, countdown_seconds=0,
                                  optimization=settings)
        self.assertNotEqual(trial["final_decision"], "ERROR", trial["notes"])
        self.assertTrue(source.closed)
        self.assertGreater(pad.check.call_count, 3)
        self.assertTrue(frames)
        engine = TemporalDecision(temporal_config, live_threshold=config.pad.live_threshold,
                                  spoof_threshold=config.pad.spoof_threshold)
        for row in frames:
            self.assertEqual(set(row), set(DIAGNOSTIC_FRAME_COLUMNS))
            self.assertEqual(row["face_count"], 1)
            self.assertTrue(math.isfinite(row["pad_score"]))
            diagnostic = json.loads(row["quality_json"])
            evidence = diagnostic["temporal_input"]
            result = engine.update(row["decision_timestamp_ms"], evidence["label"], score=evidence["score"],
                                   face_count=row["face_count"], track_key=tuple(evidence["track_key"]),
                                   quality_good=evidence["quality_good"], reason=row["reason"])
            if evidence["invalidate_reason"]:
                result = engine.invalidate_current(evidence["invalidate_reason"], spoof_evidence=evidence["spoof_veto_only"])
            self.assertEqual(result.status, row["decision_label"])
            self.assertEqual(result.ever_accepted_live, row["ever_accepted_live"])
            self.assertEqual(diagnostic["selected_tracking_status"], "ACTIVE")
            self.assertEqual(diagnostic["quality"]["detection"]["retries"], [])
        metadata = json.loads(trial["camera_metadata_json"])
        final = engine.finish(metadata["decision_finish_timestamp_ms"])
        self.assertEqual(final.status, trial["final_decision"])
        self.assertEqual(final.ever_accepted_live, trial["ever_accepted_live"])
        self.assertEqual(asdict(final), metadata["temporal_final"])
        np.testing.assert_array_equal(image, before)


class PADCandidateFailurePersistenceTests(unittest.TestCase):
    def test_no_frame_setup_errors_are_saved_and_reported_as_nonresponses(self):
        config = replace(load_config(DEFAULT_LIVENESS_CONFIG), warmup_frames=0)

        def fingerprint_example(_):
            return {"config_path": str(DEFAULT_LIVENESS_CONFIG), "version": "EXAMPLE_ONLY",
                    "decision_policy": "last_frame_v1", "pad": {"live_threshold": .9, "spoof_threshold": .2}}

        with tempfile.TemporaryDirectory() as temporary, patch("evaluation.pad_protocol.fingerprint", side_effect=fingerprint_example):
            for failure in ("detector", "pad", "display", "clock"):
                with self.subTest(failure=failure):
                    directory = Path(temporary) / failure
                    plan_run(directory, DEFAULT_LIVENESS_CONFIG, optimization=ROOT / "config/pad_optimization.yaml",
                             profile="temporal_fresh")
                    planned, manifest = check_run(directory)
                    spec = dict(manifest[0], notes="EXAMPLE_ONLY: injected setup failure; not PAD evidence")
                    source = Mock(spec=["open", "read", "close"])
                    detector, pad = Mock(spec=["detect"]), Mock(spec=["check"])
                    bad_clock = Mock(side_effect=RuntimeError("EXAMPLE_ONLY clock unavailable"))
                    clock = bad_clock if failure in ("detector", "clock") else lambda: 1.
                    kwargs = dict(source=source, detector=detector, pad=pad, clock=clock,
                                  display_factory=None, countdown_seconds=0,
                                  optimization=planned["optimization"]["settings"])
                    if failure == "display":
                        kwargs["display_factory"] = Mock(side_effect=RuntimeError("EXAMPLE_ONLY GUI setup failed"))
                    target = "FaceDetector" if failure == "detector" else "PassivePAD"
                    if failure in ("detector", "pad"):
                        kwargs[failure] = None
                        with patch("evaluation.pad_runner." + target, side_effect=RuntimeError("EXAMPLE_ONLY model initialization failed")):
                            trial, frames = run_trial(config, spec, **kwargs)
                    else:
                        trial, frames = run_trial(config, spec, **kwargs)
                    self.assertEqual(trial["final_decision"], "ERROR")
                    self.assertFalse(trial["ever_accepted_live"])
                    self.assertEqual(frames, [])
                    source.read.assert_not_called()
                    source.close.assert_called_once()
                    save_trial(directory, trial, frames)
                    report = report_run(directory, plots=False)
                    self.assertEqual(report["counts"]["final_decisions"], {"ERROR": 1})
                    self.assertEqual(report["counts"]["nonresponse_trials"], 1)
                    self.assertEqual(report["metrics"]["bpnrr_percent"], 100)
                    self.assertIsNone(report["metrics"]["bpcer_percent"])
                    self.assertEqual(report["timing"]["frames_logged"], 0)


if __name__ == "__main__":
    unittest.main()
