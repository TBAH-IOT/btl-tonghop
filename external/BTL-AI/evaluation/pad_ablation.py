"""Causal, read-only validation replay of recorded passive-PAD predictions.

This does not rerun a detector/PAD network, recover skipped quality samples or
evaluate actual track continuity. Ground truth is used only by the metric stage.
"""

import argparse
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time

from evaluation.pad_metrics import compute_metrics, load_trials
from evaluation.pad_protocol import (append_csv, check_run, file_hash,
                                     validate_run_trials, write_json)
from evaluation.pad_report import _completion, _distribution, _frames
from src.vision.temporal_decision import TemporalConfig, TemporalDecision


SOURCE_FILES = ("config.json", "manifest.json", "trials.csv", "frame_predictions.csv")
TRIAL_RESULT_COLUMNS = (
    "variant", "trial_id", "planned", "ground_truth", "attack_type", "source_final_decision",
    "source_ever_any_frame_live", "final_decision", "ever_accepted_live", "valid_processed",
    "reason", "first_live_observation_ms", "frames_replayed", "finish_compute_ms", "continuity_scope",
)
PREFIX_COLUMNS = (
    "variant", "trial_id", "frame_idx", "timestamp_ms", "source_label", "source_score",
    "status", "reason", "ever_accepted_live", "current_live_allowed", "spoof_veto", "valid_until_ms", "decision_compute_ms",
)


def variant_configs():
    """Predeclared comparisons; no search or label-dependent policy selection."""
    return {
        "strict_fresh": TemporalConfig(hold_spoof=False),
        "strict_hold": TemporalConfig(hold_spoof=True),
        "rolling_hold": TemporalConfig(hold_spoof=True, keep_scored_gray=True),
        "rolling_negative_latch": TemporalConfig(hold_spoof=True, keep_scored_gray=True,
                                                 final_negative_latch=True),
    }


def replay_trial(trial, frames, config, *, live_threshold=.9, spoof_threshold=.2):
    """Feed only observed prediction prefixes to a fresh, identity-free engine.

    Old CSV has no bbox/track/epoch: None is explicit unverified continuity,
    never a reconstructed identity. Acquisition timestamps are the only old
    frame clock; no invented inference-arrival/deadline timestamps are added.
    """
    engine = TemporalDecision(config=config, live_threshold=live_threshold,
                              spoof_threshold=spoof_threshold)
    prefixes = []
    first_live = None
    for frame in frames:
        timestamp = frame["timestamp_ms"]
        if not float(timestamp).is_integer():
            raise ValueError("Temporal replay requires integer source timestamp_ms")
        # Baseline PassivePAD scores only GOOD-quality/context-valid faces.
        # Unscored LOW_QUALITY cannot reveal which subreason failed.
        compute_started = time.perf_counter_ns()
        result = engine.update(
            timestamp_ms=int(timestamp), label=frame["pad_label"], score=frame["pad_score"],
            face_count=frame["face_count"], track_key=None,
            quality_good=True if frame["pad_score"] is not None else None,
            reason=frame["reason"],
        )
        compute_ms = (time.perf_counter_ns() - compute_started) / 1_000_000
        if result.current_live_allowed and first_live is None:
            first_live = int(timestamp) - int(frames[0]["timestamp_ms"])
        prefixes.append({
            "frame_idx": frame["frame_idx"], "timestamp_ms": int(timestamp),
            "source_label": frame["pad_label"], "source_score": frame["pad_score"],
            "status": result.status, "reason": result.reason,
            "ever_accepted_live": result.ever_accepted_live,
            "current_live_allowed": result.current_live_allowed,
            "spoof_veto": result.spoof_veto, "valid_until_ms": result.valid_until_ms,
            "decision_compute_ms": compute_ms,
        })
    compute_started = time.perf_counter_ns()
    result = engine.finish(timestamp_ms=int(frames[-1]["timestamp_ms"]) if frames else None,
                           error=trial["final_decision"] == "ERROR")
    finish_compute_ms = (time.perf_counter_ns() - compute_started) / 1_000_000
    final = result.status
    reason = result.reason
    if trial["final_decision"] != "ERROR" and any(row["face_count"] > 1 for row in frames):
        final, reason = "UNKNOWN", "MULTI_FACE_CONTAMINATION_RETAINED"
    updated = dict(trial)
    updated.update(final_decision=final, ever_accepted_live=result.ever_accepted_live,
                   valid_processed=final in ("LIVE", "SPOOF"),
                   # Counterfactual replay does not measure camera/inference time.
                   decision_latency_ms=None, avg_fps=None)
    detail = {
        "trial_id": trial["trial_id"], "ground_truth": trial["ground_truth"],
        "attack_type": trial["attack_type"], "source_final_decision": trial["final_decision"],
        "source_ever_any_frame_live": trial["ever_accepted_live"],
        "final_decision": final, "ever_accepted_live": result.ever_accepted_live,
        "valid_processed": updated["valid_processed"], "reason": reason,
        "first_live_observation_ms": first_live, "frames_replayed": len(frames),
        "finish_compute_ms": finish_compute_ms,
        "continuity_scope": "UNVERIFIED_SOLO_SEQUENCE_NO_BBOX_OR_TRACK_ID",
    }
    return updated, detail, prefixes


def _metric_scope(rows, planned_ids):
    return {
        "all_attempts": compute_metrics(rows),
        "planned_only": compute_metrics([row for row in rows if row["trial_id"] in planned_ids]),
    }


def analyze_run(directory):
    """Return fresh ablation results without changing any source artifact."""
    directory = Path(directory)
    before = {name: file_hash(directory / name) for name in SOURCE_FILES}
    if (directory / "pending_trial.json").exists():
        raise ValueError("Recover pending trial before offline ablation")
    config, manifest = check_run(directory, check_fingerprint=False)
    if config["phase"] != "pilot":
        raise ValueError("Ablation accepts pilot/validation only; never tune an official test")
    if config["fingerprint"].get("decision_policy") != "last_frame_v1":
        raise ValueError("This comparison requires a recorded last_frame_v1 baseline")
    trials = validate_run_trials(config, manifest, load_trials(directory / "trials.csv"))
    # No frame completeness means no justified trial-level temporal replay.
    if any(row.get("frames_processed") in (None, "") for row in trials):
        raise ValueError("Temporal ablation requires complete frames_processed metadata")
    frames = _frames(directory / "frame_predictions.csv", trials, config["run_id"], config["fingerprint"])
    grouped = defaultdict(list)
    for frame in frames:
        grouped[frame["trial_id"]].append(frame)
    planned_ids = {row["trial_id"] for row in manifest}
    thresholds = config["fingerprint"]["pad"]
    variants = {}
    details, prefixes = [], []
    for name, policy in variant_configs().items():
        transformed = []
        for trial in trials:
            updated, detail, history = replay_trial(
                trial, grouped[trial["trial_id"]], policy,
                live_threshold=thresholds["live_threshold"], spoof_threshold=thresholds["spoof_threshold"],
            )
            transformed.append(updated)
            details.append(dict(variant=name, planned=trial["trial_id"] in planned_ids, **detail))
            prefixes.extend(dict(variant=name, trial_id=trial["trial_id"], **row) for row in history)
        variants[name] = {
            "config": asdict(policy), **_metric_scope(transformed, planned_ids),
            "decision_compute_ms": _distribution([row["decision_compute_ms"] for row in prefixes if row["variant"] == name]),
            "finish_compute_ms": _distribution([row["finish_compute_ms"] for row in details if row["variant"] == name]),
        }
    after = {name: file_hash(directory / name) for name in SOURCE_FILES}
    if before != after:
        raise ValueError("Source artifacts changed during ablation; rerun on a stable snapshot")
    document = {
        "schema_version": 1, "status": "PILOT_VALIDATION_OFFLINE_ABLATION" if trials else "NOT_EVALUATED",
        "run_id": config["run_id"], "generated_at": datetime.now(timezone.utc).isoformat(),
        "completion": _completion(config, manifest, trials),
        "example_only": any("EXAMPLE_ONLY" in row.get("notes", "") for row in trials),
        "baseline": {"policy": "last_frame_v1", "sticky_definition": "Any baseline single-frame LIVE",
                     **_metric_scope(trials, planned_ids)},
        "variants": variants,
        "not_evaluable": {
            "adaptive_quality": "NOT_EVALUABLE: missing raw frames, detector quality subreasons/confidence/blur",
            "crop_geometry": "NOT_EVALUABLE: missing raw frames and bbox/context geometry",
            "track_continuity": "NOT_EVALUABLE: no bbox, track ID or continuity epoch",
            "new_inference_fps_latency": "NOT_EVALUABLE: CSV replay does not run camera/detector/PAD",
        },
        "provenance": {"input_sha256": before, "source_fingerprint_sha256": config["fingerprint_sha256"],
                       "source_commit": config["fingerprint"].get("commit"),
                       "source_manifest_sha256": config["manifest_sha256"],
                       "live_threshold": thresholds["live_threshold"], "spoof_threshold": thresholds["spoof_threshold"],
                       "temporal_source_sha256": file_hash(Path(__file__).resolve().parents[1] / "src/vision/temporal_decision.py"),
                       "ablation_source_sha256": file_hash(__file__)},
        "policies": {
            "scope": "Validation selection only; official test still NOT_EVALUATED; no automatic best-policy selection",
            "causality": "Temporal engine receives only predictions observed so far, never ground truth/attack/trial identity",
            "sticky": "New-policy LIVE computed at each causal prefix, retained through later UNKNOWN/ERROR",
            "clock": "Logged acquisition timestamps; finish at last observation, no invented inference-arrival/deadline clock",
            "continuity": "track_key=None, unverified solo-sequence proxy; actual person continuity cannot be checked",
            "input_pixels": "No images opened, generated or saved; unscored frames remain unscored",
            "quality": "Scored baseline frame implies GOOD baseline gate; unscored quality_good remains unknown",
            "errors": "Original ERROR and multi-face contamination retained; trials/retries never discarded",
            "metrics": "All attempts and planned-only separately, same trial-level denominators as baseline",
            "compute_benchmark": "perf_counter_ns around each replay update/finish, excluding construction/CSV/I/O; decision-only local microbenchmark, not end-to-end FPS",
            "generalization": "P01 repeated validation data, not independent accuracy or resolution of old 104-LIVE replay",
        },
    }
    return document, details, prefixes


def _rate(report, name):
    value = report["metrics"][name]
    ratio = report["denominators"].get(name)
    if value is None:
        return "N/A"
    denominator = f" ({ratio['numerator']}/{ratio['denominator']})" if ratio else ""
    return f"{value:.2f}%{denominator}"


def _markdown(document, details):
    lines = ["# Offline pilot PAD temporal ablation", "", f"**{document['status']}**", "",
             "EXAMPLE_ONLY: synthetic fixtures, not empirical PAD evidence." if document["example_only"] else
             "Existing pilot predictions only; no new camera trial, PAD inference or official test.", "",
             "No automatic best-policy selection. Parameters are validation candidates; ground truth never enters the decision engine.", "",
             f"Run `{document['run_id']}`; retained attempts {document['completion']['total_attempts']}; "
             f"planned IDs attempted {document['completion']['completed_planned']}/{document['completion']['planned']}.", ""]
    names = [("last_frame_v1", document["baseline"]), *document["variants"].items()]
    for scope in ("all_attempts", "planned_only"):
        lines.extend([f"## {scope}", "",
                      "| Policy | Trials / binary / non-response | APCER print | APCER phone | APCER replay | BPCER | Attack accept | Bona fide denial | APNRR | BPNRR |",
                      "|---|---|---|---|---|---|---|---|---|---|"])
        for name, value in names:
            report = value[scope]
            counts = report["counts"]
            rates = [_rate(report, key) for key in (
                "apcer_print_percent", "apcer_phone_photo_percent", "apcer_replay_video_percent", "bpcer_percent",
                "attack_accept_rate_percent", "bona_fide_denial_rate_percent", "apnrr_percent", "bpnrr_percent")]
            lines.append(f"| {name} | {counts['trials_total']} / {counts['binary_trials']} / {counts['nonresponse_trials']} | " + " | ".join(rates) + " |")
    lines.extend(["", "Binary APCER/BPCER exclude UNKNOWN/NO_FACE/ERROR; availability and sticky acceptance are separate.",
                  "Full confusion/counts/denominators and candidate parameters are in ablation.json. FPS/latency of the new pipeline is NOT_EVALUABLE.", "",
                  "## Decision-only local replay benchmark", "",
                  "perf_counter_ns around update only, excluding model/camera/construction/CSV/I/O; not deployment pipeline latency.", "",
                  "| Policy | Update calls | Mean ms | p50 ms | p95 ms | p99 ms |", "|---|---:|---:|---:|---:|---:|"])
    for name, variant in document["variants"].items():
        timing = variant["decision_compute_ms"]
        values = ["N/A" if timing[key] is None else f"{timing[key]:.6f}" for key in ("mean", "p50", "p95", "p99")]
        lines.append(f"| {name} | {timing['samples']} | " + " | ".join(values) + " |")
    lines.extend(["",
                  "## Changed final decisions", "", "| Policy | Trial | Source final | New final | New sticky LIVE | Reason |", "|---|---|---|---|---|---|"])
    changed = [row for row in details if row["final_decision"] != row["source_final_decision"]
               or row["ever_accepted_live"] != row["source_ever_any_frame_live"]]
    for row in changed:
        lines.append(f"| {row['variant']} | {row['trial_id']} | {row['source_final_decision']} | {row['final_decision']} | {row['ever_accepted_live']} | {row['reason']} |")
    if not changed:
        lines.append("| No changed final/sticky result | — | — | — | — | — |")
    lines.extend(["", "## Not evaluable from the old pilot", ""])
    lines.extend(f"- {name}: {reason}" for name, reason in document["not_evaluable"].items())
    lines.extend(["", "## Scope and provenance", ""])
    lines.extend(f"- {name}: {value}" for name, value in document["policies"].items())
    lines.extend(["", f"Original code commit: `{document['provenance']['source_commit']}`; source/config/CSV and new replay source hashes in ablation.json.",
                  "Original CSVs and pilot reports remain unchanged. Stage3 PNGs were selected only after baseline scoring and cannot measure quality-recovery coverage.", ""])
    return "\n".join(lines)


def write_ablation(directory, output):
    directory, output = Path(directory).resolve(), Path(output).resolve()
    if output == directory or output.is_relative_to(directory) or directory.is_relative_to(output):
        raise ValueError("Output must be a separate new directory outside the source run")
    if output.exists():
        raise ValueError("Ablation output already exists; choose a new directory, never overwrite evidence")
    document, details, prefixes = analyze_run(directory)
    output.mkdir(parents=True, mode=0o700, exist_ok=False)
    os.chmod(output, 0o700)
    write_json(output / "ablation.json", document, exclusive=True)
    append_csv(output / "trial_decisions.csv", TRIAL_RESULT_COLUMNS, details)
    append_csv(output / "prefix_decisions.csv", PREFIX_COLUMNS, prefixes)
    fd = os.open(output / "REPORT.md", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(_markdown(document, details))
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description="Causal temporal ablation on immutable pilot CSVs; no camera/model")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        document = write_ablation(args.run_dir, args.output)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"Cannot create offline ablation: {exc}", file=sys.stderr)
        return 2
    print(f"{document['status']}: {args.output}/REPORT.md")
    print(f"Metrics: {args.output}/ablation.json; no images saved; AdaptiveQuality NOT_EVALUABLE on old CSV")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
