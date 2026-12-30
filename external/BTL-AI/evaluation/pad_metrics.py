"""Validate TEST.md trial records and calculate explicitly scoped PAD metrics.

One row is one presentation trial, never one video frame. ``valid_processed``
means that the final policy returned a binary LIVE/SPOOF decision. A scored
gray-zone UNKNOWN is therefore a non-response, even if inference took place.
``ever_accepted_live`` is a sticky PAD acceptance flag, not motor authorization.
All rates are percentages; unavailable denominators produce None, never zero.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
import csv
from datetime import datetime
import math
from pathlib import Path
import re


TRIAL_COLUMNS = (
    "run_id", "trial_id", "person_id", "ground_truth", "attack_type", "lighting",
    "distance_cm", "angle_deg", "display_device", "source_id", "start_time",
    "end_time", "final_decision", "ever_accepted_live", "valid_processed",
    "decision_latency_ms", "avg_fps", "notes",
)
ATTACK_TYPES = ("PRINT", "PHONE_PHOTO", "REPLAY_VIDEO")
DECISIONS = ("LIVE", "SPOOF", "UNKNOWN", "NO_FACE", "ERROR")
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")


def _identifier(value, name):
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{name} must be a nonempty identifier (letters, digits, _, ., -)")
    return value


def _boolean(value, name):
    if type(value) is bool:
        return value
    if isinstance(value, str) and value.lower() in ("true", "false"):
        return value.lower() == "true"
    raise ValueError(f"{name} must be true or false; numeric/truthy values are not accepted")


def _number(value, name, *, positive=False):
    # Missing measurements stay missing. In particular an ERROR must not acquire
    # an invented zero latency or FPS merely because its CSV cell is empty.
    if value is None or value == "":
        return None
    if type(value) not in (int, float, str):
        raise ValueError(f"{name} must be a finite number or an empty measurement")
    try:
        number = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    if name == "angle_deg":
        return number
    if number < 0 or (positive and number == 0):
        raise ValueError(f"{name} must be {'positive' if positive else 'nonnegative'}")
    return number


def _timestamp(value, name):
    if not isinstance(value, str) or not value or "T" not in value:
        raise ValueError(f"{name} must be an ISO 8601 timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO 8601 timestamp with timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone")
    return parsed


def validate_trials(rows: Iterable[Mapping]) -> list[dict]:
    """Return normalized copies, preserving additional columns without trusting them.

    All 18 TEST.md columns must exist. Numeric measurement cells may be blank
    (normalized to None); available values must be finite. IDs are unique across
    the input and one report cannot silently combine different run IDs. Binary
    final decisions require ``valid_processed=true`` and final LIVE also requires
    the sticky flag. Earlier acceptance may survive a later non-response/error.
    """
    if isinstance(rows, (str, bytes, Mapping)):
        raise ValueError("trials must be an iterable of row mappings")
    try:
        iterator = iter(rows)
    except TypeError as exc:
        raise ValueError("trials must be an iterable of row mappings") from exc
    validated, seen_ids, run_id = [], set(), None
    for index, row in enumerate(iterator, 1):
        try:
            if not isinstance(row, Mapping):
                raise ValueError("trial must be a mapping")
            missing = set(TRIAL_COLUMNS) - row.keys()
            if missing:
                raise ValueError("missing required columns: " + ", ".join(sorted(missing)))
            if any(not isinstance(key, str) or not key for key in row):
                raise ValueError("column names must be nonempty strings")
            item = dict(row)
            for name in ("run_id", "trial_id", "person_id"):
                item[name] = _identifier(item[name], name)
            if item["trial_id"] in seen_ids:
                raise ValueError(f"duplicate trial_id: {item['trial_id']}")
            if run_id is not None and item["run_id"] != run_id:
                raise ValueError("one evaluation must contain exactly one run_id")
            if item["ground_truth"] not in ("LIVE", "SPOOF"):
                raise ValueError("ground_truth must be LIVE or SPOOF")
            if ((item["ground_truth"] == "LIVE" and item["attack_type"] != "NONE")
                    or (item["ground_truth"] == "SPOOF" and item["attack_type"] not in ATTACK_TYPES)):
                raise ValueError("ground_truth and attack_type are inconsistent")
            if item["final_decision"] not in DECISIONS:
                raise ValueError("final_decision must be LIVE, SPOOF, UNKNOWN, NO_FACE, or ERROR")
            for name in ("lighting", "display_device", "source_id", "notes"):
                if not isinstance(item[name], str):
                    raise ValueError(f"{name} must be a string (empty if unavailable)")
            start = _timestamp(item["start_time"], "start_time")
            end = _timestamp(item["end_time"], "end_time")
            if end < start:
                raise ValueError("end_time must not precede start_time")
            item["ever_accepted_live"] = _boolean(item["ever_accepted_live"], "ever_accepted_live")
            item["valid_processed"] = _boolean(item["valid_processed"], "valid_processed")
            binary = item["final_decision"] in ("LIVE", "SPOOF")
            if item["valid_processed"] != binary:
                raise ValueError("valid_processed must be true iff final_decision is LIVE or SPOOF")
            if item["final_decision"] == "LIVE" and not item["ever_accepted_live"]:
                raise ValueError("final LIVE must retain ever_accepted_live=true")
            for name in ("distance_cm", "angle_deg", "decision_latency_ms", "avg_fps"):
                item[name] = _number(item[name], name, positive=name == "distance_cm")
            seen_ids.add(item["trial_id"])
            run_id = item["run_id"]
            validated.append(item)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Trial row {index}: {exc}") from exc
    return validated


def load_trials(path: Path | str) -> list[dict]:
    """Read a strict UTF-8 CSV, allowing extra named columns and quoted notes."""
    try:
        with Path(path).open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            header = reader.fieldnames
            if (not header or any(not name for name in header)
                    or len(set(header)) != len(header)):
                raise ValueError("trials.csv needs a header with unique nonempty column names")
            missing = set(TRIAL_COLUMNS) - set(header)
            if missing:
                raise ValueError("trials.csv missing required columns: " + ", ".join(sorted(missing)))
            records = []
            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError(f"CSV line {reader.line_num}: field count does not match header")
                records.append(row)
    except (csv.Error, UnicodeError) as exc:
        raise ValueError(f"Invalid trials.csv: {exc}") from exc
    return validate_trials(records)


def _rate(numerator, denominator):
    return 100.0 * numerator / denominator if denominator else None


def _ratio_count(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator}


def compute_metrics(rows: Iterable[Mapping]) -> dict:
    """Recompute every metric from validated trials, ignoring supplied summaries.

    APCER/BPCER use only final binary decisions, with their excluded non-response
    counts reported separately. Operational rates use every trial and the sticky
    acceptance flag. F1 uses 2TP/(2TP+FP+FN), returning None on a zero denominator.
    ACER_report is this BTL's mean-of-three-attack-groups convention, not an ISO
    conformity claim. No frame-level latency/FPS is invented from trial averages.
    """
    trials = validate_trials(rows)
    attacks = [row for row in trials if row["ground_truth"] == "SPOOF"]
    bona_fide = [row for row in trials if row["ground_truth"] == "LIVE"]
    binary = [row for row in trials if row["valid_processed"]]
    counts = {"trials_total": len(trials), "attack_trials": len(attacks),
              "bona_fide_trials": len(bona_fide), "binary_trials": len(binary),
              "nonresponse_trials": len(trials) - len(binary),
              "final_decisions": dict(Counter(row["final_decision"] for row in trials)),
              "by_ground_truth": {}, "by_attack_type": {}}
    denominators, metrics = {}, {}
    for truth, subset in (("SPOOF", attacks), ("LIVE", bona_fide)):
        labels = Counter(row["final_decision"] for row in subset)
        counts["by_ground_truth"][truth] = {
            "total": len(subset), "processed_binary": sum(row["valid_processed"] for row in subset),
            "unprocessed": sum(not row["valid_processed"] for row in subset),
            "ever_accepted_live": sum(row["ever_accepted_live"] for row in subset),
            "final_decisions": {label: labels[label] for label in DECISIONS},
        }
    group_rates = []
    for attack in ATTACK_TYPES:
        subset = [row for row in attacks if row["attack_type"] == attack]
        processed = [row for row in subset if row["valid_processed"]]
        wrong = sum(row["final_decision"] == "LIVE" for row in processed)
        name = "apcer_" + attack.lower() + "_percent"
        metrics[name] = _rate(wrong, len(processed))
        denominators[name] = _ratio_count(wrong, len(processed))
        group_rates.append(metrics[name])
        counts["by_attack_type"][attack] = {
            "total": len(subset), "processed_binary": len(processed),
            "unprocessed": len(subset) - len(processed), "classified_live": wrong,
            "classified_spoof": sum(row["final_decision"] == "SPOOF" for row in processed),
            "ever_accepted_live": sum(row["ever_accepted_live"] for row in subset),
            "final_decisions": {label: sum(row["final_decision"] == label for row in subset) for label in DECISIONS},
            "status": "NOT_TESTED" if not subset else ("MEASURED" if processed else "NO_BINARY_DECISIONS"),
        }
    valid_bona_fide = [row for row in bona_fide if row["valid_processed"]]
    bp_errors = sum(row["final_decision"] == "SPOOF" for row in valid_bona_fide)
    metrics["bpcer_percent"] = _rate(bp_errors, len(valid_bona_fide))
    denominators["bpcer_percent"] = _ratio_count(bp_errors, len(valid_bona_fide))
    complete_groups = all(rate is not None for rate in group_rates)
    metrics["apcer_worst_percent"] = max(group_rates) if complete_groups else None
    metrics["apcer_mean_3_percent"] = sum(group_rates) / 3 if complete_groups else None
    metrics["acer_report_percent"] = ((metrics["apcer_mean_3_percent"] + metrics["bpcer_percent"]) / 2
                                      if complete_groups and metrics["bpcer_percent"] is not None else None)
    for name, numerator, denominator in (
        ("attack_accept_rate_percent", sum(row["ever_accepted_live"] for row in attacks), len(attacks)),
        ("bona_fide_denial_rate_percent", sum(not row["ever_accepted_live"] for row in bona_fide), len(bona_fide)),
        ("apnrr_percent", sum(not row["valid_processed"] for row in attacks), len(attacks)),
        ("bpnrr_percent", sum(not row["valid_processed"] for row in bona_fide), len(bona_fide)),
    ):
        metrics[name] = _rate(numerator, denominator)
        denominators[name] = _ratio_count(numerator, denominator)
    tp = sum(row["ground_truth"] == "SPOOF" and row["final_decision"] == "SPOOF" for row in binary)
    fn = sum(row["ground_truth"] == "SPOOF" and row["final_decision"] == "LIVE" for row in binary)
    fp = sum(row["ground_truth"] == "LIVE" and row["final_decision"] == "SPOOF" for row in binary)
    tn = sum(row["ground_truth"] == "LIVE" and row["final_decision"] == "LIVE" for row in binary)
    for name, numerator, denominator in (
        ("precision_spoof_percent", tp, tp + fp), ("recall_spoof_percent", tp, tp + fn),
        ("f1_spoof_percent", 2 * tp, 2 * tp + fp + fn),
        ("accuracy_binary_percent", tp + tn, tp + tn + fp + fn),
    ):
        metrics[name] = _rate(numerator, denominator)
        denominators[name] = _ratio_count(numerator, denominator)
    # Frame prediction samples and explicit processed-frame durations are needed
    # to measure these. avg_fps is retained in validated rows, not mislabeled here.
    metrics.update(fps_processed=None, latency_p95_ms=None)
    return {
        "run_id": trials[0]["run_id"] if trials else None,
        "status": "COMPUTED" if trials else "NOT_EVALUATED",
        "test_subjects": len({row["person_id"] for row in trials}),
        "person_ids": sorted({row["person_id"] for row in trials}),
        "trials_completed": len(trials), "metrics": metrics, "counts": counts,
        "denominators": denominators,
        "confusion_matrix": {"positive": "SPOOF", "TP": tp, "FN": fn, "FP": fp, "TN": tn,
                             "included_binary_trials": len(binary), "excluded_nonresponses": len(trials) - len(binary)},
        "policies": {
            "unit": "trial", "rates_unit": "percent",
            "classification_denominator": "valid_processed=true iff final_decision is LIVE or SPOOF",
            "nonresponse": "UNKNOWN/NO_FACE/ERROR; includes scored gray-zone UNKNOWN",
            "operational_acceptance": "ever_accepted_live is sticky PAD acceptance, not motor authorization",
            "bona_fide_denial": "all LIVE ground-truth trials with ever_accepted_live=false",
            "acer_report": "BTL internal mean of all three per-attack APCER values, averaged with BPCER",
            "missing_groups": "None means unavailable; worst/mean APCER require all three attack groups",
            "timing": "frame-level FPS/latency unavailable from trials.csv alone",
        },
    }
