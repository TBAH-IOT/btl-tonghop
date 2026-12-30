"""EXAMPLE_ONLY numeric fixtures; no private trial data or PAD accuracy claims."""

from copy import deepcopy
from dataclasses import asdict
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.pad_score_audit import (_features, analyze_score_crop, correlation, summarize_series,
                                        write_score_audit, FEATURES)
from src.vision.temporal_decision import TemporalConfig


def example_records():
    config = {"run_id": "EXAMPLE_ONLY", "fingerprint_sha256": "EXAMPLE_ONLY",
              "fingerprint": {"commit": "EXAMPLE_ONLY", "pad": {"live_threshold": .9, "spoof_threshold": .2}},
              "optimization": {"settings": {"temporal": asdict(TemporalConfig())}}}
    rows = []
    for index, (label, score) in enumerate((("SPOOF", .05), ("SPOOF", .1), ("SPOOF", .15), ("LIVE", .99), ("UNKNOWN", .5))):
        check = {"bbox_original": [10.+index, 20., 60.+index, 120.], "confidence": .95,
                 "blur_score": 100., "current_blur_score": 101., "effective_crop_xyxy": [0., 0., 135., 480.]}
        rows.append({"trial_id": "FIXTURE_001", "frame_idx": index, "timestamp_ms": 1000+index*150,
                     "decision_timestamp_ms": 1020+index*150, "pad_label": label, "pad_score": score,
                     "reason": "EXAMPLE_ONLY", "face_count": 1, "face_track_id": 1, "continuity_epoch": 0,
                     "_diagnostics": {"quality": {"check": check}},
                     "_temporal_input": {"label": label, "score": score, "quality_good": True,
                                         "track_key": [1, 0], "invalidate_reason": None, "spoof_veto_only": False}})
    return config, [], [{"trial_id": "FIXTURE_001", "ground_truth": "LIVE", "notes": "EXAMPLE_ONLY"}], rows


class CorrelationTests(unittest.TestCase):
    def test_pearson_and_spearman_known_monotonic_and_inverse_series(self):
        self.assertAlmostEqual(correlation([1, 2, 3, 4], [2, 4, 6, 8]), 1)
        self.assertAlmostEqual(correlation([1, 2, 3, 4], [8, 6, 4, 2]), -1)
        self.assertAlmostEqual(correlation([1, 2, 3, 4], [1, 4, 9, 16], spearman=True), 1)

    def test_spearman_uses_average_tie_ranks(self):
        self.assertAlmostEqual(correlation([1, 1, 2, 3], [1, 2, 2, 3], spearman=True), 5/6)

    def test_missing_constant_or_too_few_pairs_are_unavailable_not_zero(self):
        self.assertIsNone(correlation([], []))
        self.assertIsNone(correlation([1, 2], [2, 3]))
        self.assertIsNone(correlation([1, 1, 1], [1, 2, 3]))
        self.assertIsNone(correlation([1, 2, 3], [2, 2, 2], spearman=True))
        for values in ([1, 2, float("nan")], [1, True, 3], [1, 2, float("inf")]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                correlation(values, [1, 2, 3])
        with self.assertRaises(ValueError):
            correlation([1], [1, 2])

    def test_first_difference_exposes_shared_slow_trend_without_claiming_causality(self):
        rows = []
        for index in range(60):
            row = {name: index*2 + math.sin(index)*.1 for name in FEATURES}
            row.update(frame_idx=index, live_score=index + (-1)**index*.05,
                       track_key=[1, 0], decision_timestamp_ms=index*50)
            rows.append(row)
        result = summarize_series(rows)["area"]
        self.assertGreater(result["level"]["pearson"], .99)
        self.assertLess(abs(result["first_difference"]["pearson"]), .3)
        self.assertEqual(result["first_difference"]["pairs"], 59)

    def test_differences_do_not_bridge_missing_score_frame_gap_track_change_or_long_time_gap(self):
        rows = []
        for index in range(8):
            row = {name: float(index) for name in FEATURES}
            row.update(frame_idx=index, live_score=index/10, track_key=[1, 0], decision_timestamp_ms=index*50)
            rows.append(row)
        rows[2]["live_score"] = None
        rows[4]["track_key"] = [1, 1]
        rows[5]["decision_timestamp_ms"] = 2000
        rows[6]["decision_timestamp_ms"] = 2050
        rows[7]["decision_timestamp_ms"] = 2100
        rows[7]["frame_idx"] = 9
        result = summarize_series(rows)["area"]
        # 0->1 and 5->6 only; incomplete observations are not interpolated.
        self.assertEqual(result["first_difference"]["pairs"], 2)
        self.assertIsNone(result["first_difference"]["pearson"])


class ScoreCropAuditTests(unittest.TestCase):
    def test_half_open_crop_geometry_and_80_estimate_do_not_subtract_one_or_reconstruct_pixels(self):
        record = example_records()[3][0]
        measured = _features(record)
        self.assertEqual(measured["width"], 50)
        self.assertEqual(measured["height"], 100)
        self.assertEqual(measured["area"], 5000)
        self.assertEqual(measured["effective_crop_height"], 480)
        self.assertEqual(measured["effective_crop_scale_y"], 4.8)
        self.assertAlmostEqual(measured["face_width_at_80_estimate"], 80*50/135)
        self.assertAlmostEqual(measured["face_pixels_at_80_estimate"], (80*50/135)*(80*100/480))
        self.assertEqual(measured["blur"], 101)

    def test_missing_check_is_missing_feature_not_fake_crop(self):
        row = example_records()[3][0]
        row["_diagnostics"] = {"quality": {"check": None}}
        self.assertTrue(all(value is None for value in _features(row).values()))

    def test_invalid_geometry_and_nonfinite_diagnostics_fail(self):
        for key, value in (("bbox_original", [1., 2., 1., 4.]), ("confidence", float("nan")),
                           ("effective_crop_xyxy", [11., 0., 60., 120.])):
            row = deepcopy(example_records()[3][0])
            row["_diagnostics"]["quality"]["check"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                _features(row)

    def test_real_clock_elapsed_events_and_input_hashes_are_preserved(self):
        with patch("evaluation.pad_score_audit.input_hashes", return_value={"source": "EXAMPLE_ONLY"}), \
                patch("evaluation.pad_score_audit.load_records", return_value=example_records()) as loader:
            document, series = analyze_score_crop("EXAMPLE_ONLY", "FIXTURE_001")
        loader.assert_called_once_with("EXAMPLE_ONLY")
        self.assertEqual(document["frame_count"], 5)
        self.assertEqual(document["scored_frames"], 5)
        self.assertEqual(document["events"], {"first_raw_spoof": 0, "first_raw_live": 3, "first_raw_stable_spoof": 2})
        self.assertEqual([row["elapsed_seconds"] for row in series], [0, .15, .3, .45, .6])
        self.assertEqual(document["feature_summary"]["effective_crop_height"]["min"], 480)
        self.assertIsNone(document["correlations"]["effective_crop_height"]["level"]["pearson"])
        self.assertTrue(document["inputs_unchanged"])
        self.assertFalse(document["tensor_contract"]["actual_tensor_pixels_verified"])

    def test_source_change_is_detected_and_loader_validation_errors_are_not_bypassed(self):
        with patch("evaluation.pad_score_audit.input_hashes", side_effect=[{"a": "old"}, {"a": "new"}]), \
                patch("evaluation.pad_score_audit.load_records", return_value=example_records()):
            with self.assertRaisesRegex(ValueError, "changed"):
                analyze_score_crop("EXAMPLE_ONLY", "FIXTURE_001")
        with patch("evaluation.pad_score_audit.input_hashes", return_value={}), \
                patch("evaluation.pad_score_audit.load_records", side_effect=ValueError("Invalid source evidence")):
            with self.assertRaisesRegex(ValueError, "Invalid source"):
                analyze_score_crop("EXAMPLE_ONLY", "FIXTURE_001")

    def test_writer_creates_standalone_plot_and_private_numeric_artifacts_without_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source"
            source.mkdir()
            output = Path(temporary) / "private-audit"
            with patch("evaluation.pad_score_audit.input_hashes", return_value={"source": "EXAMPLE_ONLY"}), \
                    patch("evaluation.pad_score_audit.load_records", return_value=example_records()):
                document = write_score_audit(source, "FIXTURE_001", output)
                with self.assertRaisesRegex(ValueError, "already exists"):
                    write_score_audit(source, "FIXTURE_001", output)
                with self.assertRaisesRegex(ValueError, "separate"):
                    write_score_audit(source, "FIXTURE_001", source / "nested")
            self.assertEqual((output / "live_score_vs_time.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(output.stat().st_mode & 0o777, 0o700)
            for artifact in document["artifacts"]:
                self.assertEqual((output / artifact).stat().st_mode & 0o777, 0o600)
            self.assertEqual(len((output / "all_numeric.csv").read_text().splitlines()), 6)


if __name__ == "__main__":
    unittest.main()
