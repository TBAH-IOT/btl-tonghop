"""EXAMPLE_ONLY settings checks; no model loading or PAD evidence."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from evaluation.pad_settings import load_optimization
from src.config import ROOT, DEFAULT_LIVENESS_CONFIG
from src.vision.face_detector import VisionError


PROFILES = ("baseline_diagnostics", "quality_retry", "temporal_fresh", "temporal_hold",
            "temporal_rolling", "temporal_negative_latch")


class PADSettingsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "EXAMPLE_ONLY-settings.yaml"
        self.original = (ROOT / "config/pad_optimization.yaml").read_bytes()
        self.path.write_bytes(self.original)
        self.raw = yaml.safe_load(self.original)

    def write(self, value):
        self.path.write_text(yaml.safe_dump(value), encoding="utf-8")

    def test_all_six_profiles_are_json_stable_and_freeze_exact_yaml_hash(self):
        self.assertEqual(set(self.raw["profiles"]), set(PROFILES))
        with patch("src.vision.adaptive_quality.FaceDetector", side_effect=AssertionError("must not load model")), \
                patch("src.vision.adaptive_quality.PassivePAD", side_effect=AssertionError("must not load model")):
            for profile in PROFILES:
                with self.subTest(profile=profile):
                    result = load_optimization(self.path, profile)
                    self.assertEqual(result["sha256"], hashlib.sha256(self.original).hexdigest())
                    self.assertEqual(result["path"], str(self.path.resolve()))
                    self.assertEqual(result["profile"], profile)
                    self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
                    self.assertIsInstance(result["settings"]["quality"]["retry_scales"], list)

    def test_one_factor_profile_chain_keeps_other_effective_settings(self):
        settings = {name: load_optimization(self.path, name)["settings"] for name in PROFILES}
        base, retry = deepcopy(settings["baseline_diagnostics"]), deepcopy(settings["quality_retry"])
        base.pop("profile"); retry.pop("profile")
        retry["quality"]["multiscale_retry"] = False
        self.assertEqual(base, retry)
        for older, newer, field in (("temporal_fresh", "temporal_hold", "hold_spoof"),
                                    ("temporal_hold", "temporal_rolling", "keep_scored_gray"),
                                    ("temporal_rolling", "temporal_negative_latch", "final_negative_latch")):
            previous, current = deepcopy(settings[older]), deepcopy(settings[newer])
            previous.pop("profile"); current.pop("profile")
            self.assertIs(previous["temporal"][field], False)
            self.assertIs(current["temporal"][field], True)
            current["temporal"][field] = False
            self.assertEqual(previous, current)
        self.assertEqual(settings["baseline_diagnostics"]["quality"], settings["temporal_fresh"]["quality"])
        self.assertTrue(all(item["tracking"] is True for item in settings.values()))

    def test_only_detector_retry_profile_enables_resizing(self):
        for name in PROFILES:
            result = load_optimization(self.path, name)["settings"]
            self.assertEqual(result["quality"]["multiscale_retry"], name == "quality_retry")
            if result["temporal"] is not None:
                self.assertEqual(result["temporal"]["min_live_frames"], 3)
                self.assertEqual(result["temporal"]["min_live_ms"], 250)

    def test_no_model_threshold_or_preprocessing_parameter_can_be_overridden(self):
        before = Path(DEFAULT_LIVENESS_CONFIG).read_bytes()
        for section in ("profile", "quality", "temporal"):
            changed = deepcopy(self.raw)
            selected = changed["profiles"]["temporal_fresh"]
            target = selected if section == "profile" else selected[section]
            target["live_threshold"] = .1
            self.write(changed)
            with self.subTest(section=section), self.assertRaises(ValueError):
                load_optimization(self.path, "temporal_fresh")
        self.assertEqual(Path(DEFAULT_LIVENESS_CONFIG).read_bytes(), before)

    def test_invalid_scale_budget_and_bool_values_are_rejected(self):
        for key, value in (("retry_scales", [1.]), ("retry_scales", [2., 2.]),
                           ("retry_scales", [True]), ("retry_scales", [5.]),
                           ("retry_scales", [float("nan")]), ("retry_scales", "2.0"),
                           ("multiscale_retry", 1), ("multiscale_retry", "false"),
                           ("merge_iou", .1), ("max_retry_pixels", True)):
            changed = deepcopy(self.raw)
            changed["profiles"]["quality_retry"]["quality"][key] = value
            self.write(changed)
            with self.subTest(key=key, value=value), self.assertRaises((ValueError, VisionError)):
                load_optimization(self.path, "quality_retry")

    def test_temporal_boolean_and_continuity_are_strict(self):
        for key, value in (("hold_spoof", 1), ("min_live_frames", True), ("max_gap_ms", 0)):
            changed = deepcopy(self.raw)
            changed["profiles"]["temporal_fresh"]["temporal"][key] = value
            self.write(changed)
            with self.subTest(key=key), self.assertRaises(ValueError):
                load_optimization(self.path, "temporal_fresh")
        for tracking in (False, "true", 1):
            changed = deepcopy(self.raw)
            changed["profiles"]["temporal_fresh"]["tracking"] = tracking
            self.write(changed)
            with self.subTest(tracking=tracking), self.assertRaises(ValueError):
                load_optimization(self.path, "temporal_fresh")

    def test_unknown_missing_schema_and_malformed_yaml_fail(self):
        for changed in ({}, {**self.raw, "extra": "forbidden"}, {**self.raw, "schema_version": True}):
            self.write(changed)
            with self.assertRaises(ValueError):
                load_optimization(self.path, "temporal_fresh")
        self.path.write_text("profiles: [unterminated", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_optimization(self.path, "temporal_fresh")
        self.path.write_bytes(self.original)
        for profile in ("", "missing", None, 1):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                load_optimization(self.path, profile)


if __name__ == "__main__":
    unittest.main()
