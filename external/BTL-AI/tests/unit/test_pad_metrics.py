"""Synthetic EXAMPLE_ONLY records verify metrics; these are not PAD evidence."""

import csv
import io
from pathlib import Path
import tempfile
import unittest

from evaluation.pad_metrics import TRIAL_COLUMNS, compute_metrics, load_trials, validate_trials


def trial(trial_id="fixture_001", *, truth="SPOOF", attack="PRINT", decision="SPOOF", **changes):
    row = dict(zip(TRIAL_COLUMNS, (
        "SYNTHETIC_UNIT_FIXTURE", trial_id, "P01", truth, attack, "normal", 60, 0,
        "", "FIXTURE_SOURCE", "2026-11-04T08:00:00+07:00", "2026-11-04T08:00:08+07:00",
        decision, decision == "LIVE", decision in ("LIVE", "SPOOF"), 800, 18.5, "EXAMPLE_ONLY",
    )))
    row.update(changes)
    return row


def group(attack, total, errors):
    truth = "LIVE" if attack == "NONE" else "SPOOF"
    right, wrong = ("LIVE", "SPOOF") if truth == "LIVE" else ("SPOOF", "LIVE")
    return [trial(f"{attack}_{index}", truth=truth, attack=attack, decision=wrong if index < errors else right)
            for index in range(total)]


class PADMetricTests(unittest.TestCase):
    def test_zero_out_of_twenty_attacks_is_zero_with_denominator(self):
        report = compute_metrics(group("PRINT", 20, 0))
        self.assertEqual(report["metrics"]["apcer_print_percent"], 0)
        self.assertEqual(report["denominators"]["apcer_print_percent"], {"numerator": 0, "denominator": 20})
        self.assertIsNone(report["metrics"]["apcer_phone_photo_percent"])
        self.assertIsNone(report["metrics"]["acer_report_percent"])
        self.assertEqual(report["counts"]["by_attack_type"]["PHONE_PHOTO"]["status"], "NOT_TESTED")

    def test_two_out_of_twenty_attacks_is_ten_percent(self):
        report = compute_metrics(group("PHONE_PHOTO", 20, 2))
        self.assertEqual(report["metrics"]["apcer_phone_photo_percent"], 10)
        self.assertEqual(report["metrics"]["attack_accept_rate_percent"], 10)
        self.assertEqual(report["denominators"]["apcer_phone_photo_percent"], {"numerator": 2, "denominator": 20})

    def test_three_out_of_thirty_bona_fide_is_ten_percent(self):
        report = compute_metrics(group("NONE", 30, 3))
        self.assertEqual(report["metrics"]["bpcer_percent"], 10)
        self.assertEqual(report["metrics"]["bona_fide_denial_rate_percent"], 10)
        self.assertEqual(report["denominators"]["bpcer_percent"], {"numerator": 3, "denominator": 30})

    def test_acer_uses_unweighted_mean_of_three_attack_types(self):
        rows = group("PRINT", 20, 2) + group("PHONE_PHOTO", 5, 1) + group("REPLAY_VIDEO", 10, 3) + group("NONE", 30, 3)
        report = compute_metrics(rows)
        metrics = report["metrics"]
        self.assertEqual(metrics["apcer_mean_3_percent"], 20)
        self.assertEqual(metrics["apcer_worst_percent"], 30)
        self.assertEqual(metrics["acer_report_percent"], 15)
        self.assertEqual(report["trials_completed"], 65)
        self.assertEqual(report["test_subjects"], 1)
        self.assertEqual(report["person_ids"], ["P01"])

    def test_nonresponses_are_not_correct_spoofs_or_binary_denominators(self):
        rows = [trial(f"attack_{label}", decision=label) for label in ("UNKNOWN", "NO_FACE", "ERROR")]
        rows += [trial(f"live_{label}", truth="LIVE", attack="NONE", decision=label)
                 for label in ("UNKNOWN", "NO_FACE", "ERROR")]
        report = compute_metrics(rows)
        for name in ("apcer_print_percent", "bpcer_percent", "acer_report_percent", "accuracy_binary_percent"):
            self.assertIsNone(report["metrics"][name])
        self.assertEqual(report["metrics"]["apnrr_percent"], 100)
        self.assertEqual(report["metrics"]["bpnrr_percent"], 100)
        self.assertEqual(report["metrics"]["attack_accept_rate_percent"], 0)
        self.assertEqual(report["metrics"]["bona_fide_denial_rate_percent"], 100)
        self.assertEqual(report["confusion_matrix"]["TP"], 0)
        self.assertEqual(report["confusion_matrix"]["excluded_nonresponses"], 6)
        self.assertEqual(report["counts"]["by_ground_truth"]["SPOOF"]["final_decisions"]["UNKNOWN"], 1)

    def test_nonresponse_counts_all_trials_while_apcer_uses_only_binary(self):
        report = compute_metrics([trial("wrong", decision="LIVE"), trial("correct"), trial("missing", decision="NO_FACE")])
        self.assertEqual(report["metrics"]["apcer_print_percent"], 50)
        self.assertAlmostEqual(report["metrics"]["apnrr_percent"], 100 / 3)
        self.assertEqual(report["denominators"]["apcer_print_percent"]["denominator"], 2)
        self.assertEqual(report["denominators"]["attack_accept_rate_percent"]["denominator"], 3)

    def test_sticky_live_survives_final_spoof_unknown_or_error(self):
        for label in ("SPOOF", "UNKNOWN", "NO_FACE", "ERROR"):
            with self.subTest(label=label):
                report = compute_metrics([trial(decision=label, ever_accepted_live=True)])
                self.assertEqual(report["metrics"]["attack_accept_rate_percent"], 100)
                self.assertEqual(report["metrics"]["apcer_print_percent"], 0 if label == "SPOOF" else None)
                self.assertEqual(report["counts"]["by_attack_type"]["PRINT"]["ever_accepted_live"], 1)

    def test_operational_denial_uses_sticky_flag_not_only_final_label(self):
        rows = [trial("prior_live", truth="LIVE", attack="NONE", decision="ERROR", ever_accepted_live=True),
                trial("never_live", truth="LIVE", attack="NONE", decision="UNKNOWN")]
        report = compute_metrics(rows)
        self.assertEqual(report["metrics"]["bona_fide_denial_rate_percent"], 50)
        self.assertIsNone(report["metrics"]["bpcer_percent"])

    def test_spoof_positive_confusion_excludes_nonbinary_rows(self):
        rows = group("PRINT", 4, 1) + group("NONE", 6, 2) + [trial("gray", decision="UNKNOWN")]
        report = compute_metrics(rows)
        confusion = report["confusion_matrix"]
        self.assertEqual((confusion["TP"], confusion["FN"], confusion["FP"], confusion["TN"]), (3, 1, 2, 4))
        self.assertEqual(confusion["included_binary_trials"], 10)
        self.assertEqual(confusion["excluded_nonresponses"], 1)
        metrics = report["metrics"]
        self.assertEqual(metrics["precision_spoof_percent"], 60)
        self.assertEqual(metrics["recall_spoof_percent"], 75)
        self.assertAlmostEqual(metrics["f1_spoof_percent"], 100 * 6 / 9)
        self.assertEqual(metrics["accuracy_binary_percent"], 70)

    def test_missing_denominators_and_empty_input_are_null(self):
        report = compute_metrics([])
        self.assertEqual(report["status"], "NOT_EVALUATED")
        self.assertEqual(report["trials_completed"], 0)
        self.assertTrue(all(value is None for value in report["metrics"].values()))
        only_live = compute_metrics(group("NONE", 2, 0))["metrics"]
        self.assertIsNone(only_live["precision_spoof_percent"])
        self.assertIsNone(only_live["recall_spoof_percent"])
        self.assertIsNone(only_live["f1_spoof_percent"])
        self.assertEqual(only_live["accuracy_binary_percent"], 100)

    def test_f1_is_zero_when_binary_errors_exist_but_no_true_positives(self):
        report = compute_metrics([trial(decision="LIVE")])
        self.assertEqual(report["metrics"]["f1_spoof_percent"], 0)

    def test_supplied_metric_and_trial_fps_do_not_become_measurement_evidence(self):
        report = compute_metrics([trial(apcer_print_percent=99, latency_p95_ms=1, avg_fps=200)])
        self.assertEqual(report["metrics"]["apcer_print_percent"], 0)
        self.assertIsNone(report["metrics"]["latency_p95_ms"])
        self.assertIsNone(report["metrics"]["fps_processed"])


class TrialValidationTests(unittest.TestCase):
    def test_normalizes_csv_values_preserves_extra_columns_and_does_not_mutate(self):
        row = trial(distance_cm="60", angle_deg="-15.5", avg_fps="18.5", decision_latency_ms="800",
                    ever_accepted_live="false", valid_processed="true", condition="EXAMPLE_ONLY")
        result = validate_trials([row])[0]
        self.assertIs(result["ever_accepted_live"], False)
        self.assertIs(result["valid_processed"], True)
        self.assertEqual(result["angle_deg"], -15.5)
        self.assertEqual(result["condition"], "EXAMPLE_ONLY")
        self.assertEqual(row["valid_processed"], "true")

    def test_missing_measurements_remain_none(self):
        result = validate_trials([trial(decision="ERROR", distance_cm="", angle_deg=None,
                                              avg_fps="", decision_latency_ms=None)])[0]
        for name in ("distance_cm", "angle_deg", "avg_fps", "decision_latency_ms"):
            self.assertIsNone(result[name])

    def test_duplicate_id_and_mixed_runs_rejected(self):
        for rows in ([trial(), trial()], [trial("one"), trial("two", run_id="OTHER_FIXTURE")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_trials(rows)

    def test_required_columns_and_invalid_identifiers_rejected(self):
        row = trial()
        del row["notes"]
        with self.assertRaisesRegex(ValueError, "missing required"):
            validate_trials([row])
        for field in ("run_id", "trial_id", "person_id"):
            for value in ("", " padded ", "../private", 1):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    validate_trials([trial(**{field: value})])

    def test_ground_truth_attack_and_decision_consistency(self):
        for changes in ({"ground_truth": "LIVE"}, {"attack_type": "NONE"}, {"attack_type": "SCREEN_PHOTO"},
                        {"ground_truth": "BONA_FIDE"}, {"final_decision": "UNCERTAIN"},
                        {"final_decision": "LIVE", "ever_accepted_live": False}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])

    def test_valid_processed_iff_final_binary(self):
        for label in ("LIVE", "SPOOF", "UNKNOWN", "NO_FACE", "ERROR"):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "valid_processed"):
                validate_trials([trial(decision=label, valid_processed=label not in ("LIVE", "SPOOF"))])

    def test_bool_rejects_numeric_and_truthy_strings(self):
        for name in ("ever_accepted_live", "valid_processed"):
            for value in (0, 1, 0., 1., "0", "1", "yes", "False ", "", None):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    validate_trials([trial(**{name: value})])

    def test_numerical_fields_reject_nan_infinity_bool_and_negative_measurements(self):
        for name in ("distance_cm", "angle_deg", "decision_latency_ms", "avg_fps"):
            for value in (float("nan"), float("inf"), "-inf", True, False, "not-a-number"):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    validate_trials([trial(**{name: value})])
        for name in ("distance_cm", "decision_latency_ms", "avg_fps"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_trials([trial(**{name: -1})])
        with self.assertRaises(ValueError):
            validate_trials([trial(distance_cm=0)])

    def test_timestamp_timezone_and_order_validation(self):
        for changes in ({"start_time": "2026-11-04"}, {"end_time": "2026-11-04T08:00:08"},
                        {"start_time": "2026-13-04T08:00:00+07:00"},
                        {"end_time": "2026-11-04T07:59:59+07:00"}, {"start_time": 1}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])
        # Compare instants, not timestamp string order or local clock hour.
        self.assertEqual(len(validate_trials([trial(end_time="2026-11-04T01:00:08Z")])), 1)

    def test_non_iterable_and_non_mapping_records_fail_clearly(self):
        for rows in (None, "CSV", {}, [None], [3], [()]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_trials(rows)


class TrialCSVTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "synthetic-trials.csv"

    def write_rows(self, rows, columns=TRIAL_COLUMNS):
        with self.path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def test_csv_roundtrip_extra_columns_quoted_notes_and_recomputed_metrics(self):
        row = trial(notes="EXAMPLE_ONLY, quoted notes\nsecond line", extra="retained")
        self.write_rows([row], TRIAL_COLUMNS + ("extra",))
        rows = load_trials(self.path)
        self.assertEqual(rows[0]["notes"], row["notes"])
        self.assertEqual(rows[0]["extra"], "retained")
        self.assertIs(rows[0]["valid_processed"], True)
        self.assertEqual(compute_metrics(rows)["metrics"]["apcer_print_percent"], 0)

    def test_header_only_has_no_measurements(self):
        self.write_rows([])
        self.assertEqual(load_trials(self.path), [])
        self.assertEqual(compute_metrics(load_trials(self.path))["status"], "NOT_EVALUATED")

    def test_empty_duplicate_missing_or_unnamed_header_rejected(self):
        for text in ("", ",".join(TRIAL_COLUMNS[:-1]), ",".join(TRIAL_COLUMNS + ("notes",)),
                     ",".join(TRIAL_COLUMNS + ("",))):
            with self.subTest(text=text):
                self.path.write_text(text + "\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_trials(self.path)

    def test_wrong_field_counts_and_malformed_quotes_rejected(self):
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=TRIAL_COLUMNS)
        writer.writeheader()
        writer.writerow(trial())
        valid = buffer.getvalue()
        for text in (valid.rstrip("\r\n") + ",extra\n", valid.rsplit(",", 1)[0] + "\n",
                     ",".join(TRIAL_COLUMNS) + '\n"unterminated\n'):
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_trials(self.path)

    def test_duplicate_trial_in_csv_rejected(self):
        self.write_rows([trial(), trial()])
        with self.assertRaisesRegex(ValueError, "duplicate trial_id"):
            load_trials(self.path)


if __name__ == "__main__":
    unittest.main()
