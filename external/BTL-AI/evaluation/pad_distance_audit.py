"""Controlled-distance PAD diagnostics; never official accuracy evaluation.

Only the declared distance changes between conditions. Existing presentation
assets may be reused. No camera, tensor capture or deletion is performed here.
"""

from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import stat
import uuid

from evaluation.pad_metrics import compute_metrics, load_trials
from evaluation.pad_protocol import (ALL_TRIAL_COLUMNS, GROUPS, append_csv, check_run,
                                     configured_fingerprint, digest, file_hash, frame_columns,
                                     read_json, save_trial, validate_run_trials, write_json)
from evaluation.pad_report import _distribution, _frames, _json_object, _timing
from evaluation.pad_settings import load_optimization


DISTANCES_CM = (60, 80, 100)
AUDIT_KIND = "controlled_distance_pad_score_crop"
SCOPE = "VALIDATION_NOT_OFFICIAL"
DATASET_VERSION = "pad_score_crop_distance_v1"
DERIVED_REPORT_FILES = ("distance_report.json", "DISTANCE_REPORT.md")


@contextmanager
def _anchored_audit_directory(directory):
    """Open every directory component without following a redirected parent."""
    original = Path(os.path.abspath(os.fspath(directory)))
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptor = os.open(original.anchor, flags)
    try:
        for component in original.parts[1:]:
            child = os.open(component, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        # Reads through this descriptor stay in the opened run even if its
        # original pathname is renamed/replaced while summaries are computed.
        anchored = Path(f"/proc/self/fd/{descriptor}")
        for name in ("config.json", "manifest.json", "trials.csv", "frame_predictions.csv"):
            if not stat.S_ISREG(os.stat(name, dir_fd=descriptor, follow_symlinks=False).st_mode):
                raise ValueError("Audit source must be a regular file, not a symlink")
        yield descriptor, anchored, original
    finally:
        os.close(descriptor)


def _check_derived_target(descriptor, name):
    if name not in DERIVED_REPORT_FILES:
        raise ValueError("Unexpected derived report filename")
    try:
        existing = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
    except FileNotFoundError:
        return
    if not stat.S_ISREG(existing.st_mode) or existing.st_nlink != 1:
        raise ValueError("Derived report target cannot be a symlink, hardlink or nonregular file")


def _write_derived_report(descriptor, name, content):
    """Publish a private derived file atomically; never truncate its old inode."""
    _check_derived_target(descriptor, name)
    temporary = f".{name}.{uuid.uuid4().hex}.tmp"
    fd = None
    try:
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                     0o600, dir_fd=descriptor)
        os.fchmod(fd, 0o600)
        stream = os.fdopen(fd, "w", encoding="utf-8")
        fd = None  # The stream now owns the descriptor.
        with stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        _check_derived_target(descriptor, name)
        # Even if a target is swapped after the check, replace removes only the
        # directory entry; it never follows/truncates that symlink/hardlink.
        os.replace(temporary, name, src_dir_fd=descriptor, dst_dir_fd=descriptor)
        os.fsync(descriptor)
    finally:
        if fd is not None:
            os.close(fd)
        try:
            os.unlink(temporary, dir_fd=descriptor)
        except FileNotFoundError:
            pass


def _settings(repeats, seconds):
    if type(repeats) is not int or not 1 <= repeats <= 20:
        raise ValueError("repeats must be an integer in [1,20]")
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or not 5 <= seconds <= 10:
        raise ValueError("Audit duration must be 5-10 seconds")


def plan_distance(directory, config_path, optimization_path, profile="temporal_negative_latch",
                  repeats=3, seconds=8):
    """Create an immutable solo audit plan without opening a camera/model net."""
    _settings(repeats, seconds)
    optimization = load_optimization(optimization_path, profile)
    fingerprint = json.loads(json.dumps(configured_fingerprint(config_path, optimization), default=str))
    run_id = f"pad_distance_{datetime.now(timezone.utc):%Y%m%dT%H%M%S}_{uuid.uuid4().hex[:8]}"
    manifest = []
    for group, truth, attack in GROUPS:
        for repeat in range(1, repeats + 1):
            offset = (repeat - 1) % len(DISTANCES_CM)
            order = DISTANCES_CM[offset:] + DISTANCES_CM[:offset]
            for distance in order:
                manifest.append({
                    "run_id": run_id, "trial_id": f"{group}_P01_D{distance:03d}_{repeat:03d}",
                    "person_id": "P01", "ground_truth": truth, "attack_type": attack,
                    "lighting": "normal", "distance_cm": distance, "angle_deg": 0,
                    "display_device": "operator_phone" if attack in ("PHONE_PHOTO", "REPLAY_VIDEO") else "NONE",
                    "source_id": f"P01_{attack}_existing_distance_audit",
                    "phase": "audit", "duration_seconds": seconds, "repeat_of": "", "notes": "",
                })
    config = {
        "schema_version": 1, "dataset_version": DATASET_VERSION,
        "phase": "audit", "audit_kind": AUDIT_KIND, "scope": SCOPE,
        "run_id": run_id, "subjects": ["P01"], "distances_cm": list(DISTANCES_CM),
        "repeats_per_distance_type": repeats, "duration_seconds": seconds,
        "trials_planned": len(manifest), "fingerprint": fingerprint,
        "fingerprint_sha256": digest(fingerprint), "manifest_sha256": digest(manifest),
        "optimization": optimization,
        "conditions": "Operator sets normal lighting, frontal angle 0, and planned distance; no inference setting changes between distances",
        "distance_order": "Within each presentation type: repeat1 60,80,100; repeat2 80,100,60; repeat3 100,60,80; rotation cycles for additional repeats. Predeclared counterbalancing, not causal proof.",
        "source_assets": "Existing P01 print/photo/replay assets may be reused; IDs describe intended operator source, not independently verified pixels",
        "capture_scope": "Explicit per-trial opt-in only; diagnostics do not alter inference settings; no automatic image capture",
        "promotion": "Not a pilot/test split and never eligible for freeze or official-test promotion",
    }
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    os.chmod(directory, 0o700)
    write_json(directory / "config.json", config, exclusive=True)
    write_json(directory / "manifest.json", manifest, exclusive=True)
    append_csv(directory / "trials.csv", ALL_TRIAL_COLUMNS, [])
    append_csv(directory / "frame_predictions.csv", frame_columns(config), [])
    return run_id


def check_distance(directory, runtime=True):
    """Validate the stored plan; runtime=False permits historical/recovery reads."""
    config, manifest = check_run(directory, check_fingerprint=runtime)
    if (config.get("phase") != "audit" or config.get("audit_kind") != AUDIT_KIND
            or config.get("dataset_version") != DATASET_VERSION
            or config.get("scope") != SCOPE or config.get("subjects") != ["P01"]
            or config.get("distances_cm") != list(DISTANCES_CM) or not config.get("optimization")):
        raise ValueError("Not a controlled-distance diagnostic audit")
    repeats, seconds = config.get("repeats_per_distance_type"), config.get("duration_seconds")
    _settings(repeats, seconds)
    expected = {(group, distance, repeat) for group, _, _ in GROUPS
                for distance in DISTANCES_CM for repeat in range(1, repeats + 1)}
    observed = set()
    if not isinstance(manifest, list) or len(manifest) != len(expected) or config.get("trials_planned") != len(expected):
        raise ValueError("Distance manifest must cover every planned type/distance/repeat")
    truth_by_group = {group: (truth, attack) for group, truth, attack in GROUPS}
    for row in manifest:
        if not isinstance(row, dict):
            raise ValueError("Distance manifest contains an invalid row")
        trial_id = row.get("trial_id", "")
        matches = [(group, distance, repeat) for group, distance, repeat in expected
                   if trial_id == f"{group}_P01_D{distance:03d}_{repeat:03d}"]
        if len(matches) != 1 or matches[0] in observed:
            raise ValueError("Invalid or duplicate planned distance trial ID")
        group, distance, _ = matches[0]
        truth, attack = truth_by_group[group]
        if (row.get("run_id") != config["run_id"] or row.get("person_id") != "P01"
                or row.get("phase") != "audit" or row.get("ground_truth") != truth
                or row.get("attack_type") != attack or row.get("distance_cm") != distance
                or row.get("lighting") != "normal" or row.get("angle_deg") != 0
                or row.get("duration_seconds") != seconds or row.get("repeat_of") != ""
                or row.get("source_id") != f"P01_{attack}_existing_distance_audit"):
            raise ValueError("Distance audit changed a fixed planned condition/source")
        expected_display = "operator_phone" if attack in ("PHONE_PHOTO", "REPLAY_VIDEO") else "NONE"
        if row.get("display_device") != expected_display:
            raise ValueError("Distance audit changed the presentation device")
        observed.add(matches[0])
    return config, manifest


def save_distance_trial(directory, trial, frames):
    """Keep original/error/retry records through the shared atomic publication."""
    config, manifest = check_distance(directory, runtime=False)
    existing = load_trials(Path(directory) / "trials.csv")
    validate_run_trials(config, manifest, [*existing, trial])
    save_trial(directory, trial, frames)


def _measurement(values):
    values = list(values)
    result = _distribution(values)
    result.update(min=min(values) if values else None, max=max(values) if values else None)
    return result


def _finite_sample(value, name, *, positive=False, maximum=None):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError(f"Invalid finite diagnostic measurement: {name}")
    if maximum is not None and value > maximum:
        raise ValueError(f"Diagnostic {name} exceeds its range")
    return value


def _frame_diagnostics(frames):
    confidence, blur, widths, heights, scale_x, scale_y = [], [], [], [], [], []
    quality_reasons, quality_status, contexts, retries = Counter(), Counter(), Counter(), Counter()
    diagnostics_available = 0
    for row in frames:
        if not row.get("quality_json"):
            continue
        diagnostics_available += 1
        diagnostics = row.get("_diagnostics") or _json_object(row["quality_json"], "quality_json")
        quality = diagnostics.get("quality")
        if not isinstance(quality, dict):
            raise ValueError("Audit needs current quality diagnostics")
        detection = quality.get("detection")
        if detection is None:
            continue
        if not isinstance(detection, dict) or not isinstance(detection.get("faces"), list):
            raise ValueError("Invalid diagnostic detection/face list")
        for attempt in detection.get("retries", []):
            if not isinstance(attempt, dict) or not isinstance(attempt.get("status"), str):
                raise ValueError("Invalid multiscale diagnostic retry")
            retries[attempt["status"]] += 1
        for face in detection["faces"]:
            if not isinstance(face, dict) or not isinstance(face.get("quality_reasons"), list):
                raise ValueError("Invalid diagnostic face quality")
            if face.get("quality_status") not in ("GOOD", "UNCERTAIN"):
                raise ValueError("Invalid diagnostic face quality status")
            if any(not isinstance(reason, str) or not reason for reason in face["quality_reasons"]):
                raise ValueError("Invalid diagnostic quality reason")
            quality_status[face["quality_status"]] += 1
            quality_reasons.update(face["quality_reasons"])
            confidence.append(_finite_sample(face.get("confidence"), "confidence", maximum=1))
            if face.get("blur_score") is not None:
                blur.append(_finite_sample(face["blur_score"], "blur_score"))
            size = face.get("face_size_original")
            if not isinstance(size, list) or len(size) != 2:
                raise ValueError("Missing original face dimensions")
            widths.append(_finite_sample(size[0], "face_width", positive=True))
            heights.append(_finite_sample(size[1], "face_height", positive=True))
            context = face.get("context_status")
            if context not in ("AVAILABLE", "INSUFFICIENT_CONTEXT"):
                raise ValueError("Invalid effective context status")
            contexts[context] += 1
            scales = face.get("effective_crop_scale")
            if scales is not None:
                if not isinstance(scales, list) or len(scales) != 2:
                    raise ValueError("Invalid effective crop scale")
                scale_x.append(_finite_sample(scales[0], "crop_scale_x", positive=True))
                scale_y.append(_finite_sample(scales[1], "crop_scale_y", positive=True))
    return {
        "frames": len(frames), "diagnostic_frames": diagnostics_available,
        "pad_scored_frames": sum(row["pad_score"] is not None for row in frames),
        "raw_pad_labels": dict(Counter(row["pad_label"] for row in frames)),
        "decision_labels": dict(Counter(row.get("decision_label", row["pad_label"]) for row in frames)),
        "unscored_reasons": dict(Counter(row["reason"] for row in frames if row["pad_score"] is None)),
        "quality_status_per_detection": dict(quality_status), "quality_reasons_per_detection": dict(quality_reasons),
        "context_status_per_detection": dict(contexts), "retry_status": dict(retries),
        "live_score": _measurement(row["pad_score"] for row in frames if row["pad_score"] is not None),
        "confidence_per_detection": _measurement(confidence), "blur_per_detection": _measurement(blur),
        "face_width_original_px": _measurement(widths), "face_height_original_px": _measurement(heights),
        "effective_crop_scale_x": _measurement(scale_x), "effective_crop_scale_y": _measurement(scale_y),
        "sample_scope": "Correlated frame/detection diagnostics, never independent trials or calibrated LIVE probabilities",
    }


def _summarize(trials, frames, planned_ids):
    return {
        "all_attempts": compute_metrics(trials),
        "planned_only": compute_metrics([row for row in trials if row["trial_id"] in planned_ids]),
        "frames": _frame_diagnostics(frames), "timing": _timing(trials, frames),
        "score_crop_capture": _capture_summary(trials),
    }


def _capture_summary(trials):
    captures, seen = [], set()
    for trial in trials:
        metadata = trial.get("camera_metadata_json")
        if metadata in (None, ""):
            continue
        metadata = _json_object(metadata, "camera_metadata_json")
        capture = metadata.get("score_crop_capture")
        if capture is None:
            continue
        if not isinstance(capture, dict) or type(capture.get("enabled")) is not bool:
            raise ValueError("Invalid score-crop capture metadata")
        if not capture["enabled"]:
            continue
        identifier = capture.get("capture_id")
        if (not isinstance(identifier, str) or not re.fullmatch(r"crop_[0-9a-f]{32}", identifier)
                or identifier in seen or capture.get("consent") != "EXPLICIT_THIS_TRIAL_ONLY"):
            raise ValueError("Capture needs unique per-trial ID and explicit consent")
        maximum, saved, interval = (capture.get(key) for key in ("max_frames", "frames_saved", "min_interval_ms"))
        if (type(maximum) is not int or not 1 <= maximum <= 60 or type(saved) is not int
                or not 0 <= saved <= maximum or type(interval) is not int or interval < 500):
            raise ValueError("Capture count/interval is outside the bounded contract")
        seen.add(identifier)
        captures.append({"trial_id": trial["trial_id"], "capture_id": identifier,
                         "frames_saved_historical": saved, "max_frames": maximum,
                         "min_interval_ms": interval})
    return {
        "explicit_enabled_trials": len(captures),
        "frames_saved_historical": sum(capture["frames_saved_historical"] for capture in captures),
        "captures": captures,
        "current_storage_status": "NOT_INSPECTED; historical counts remain true after deletion",
        "selection": "No score/outcome selection; only actual model inputs after quality/context gates; bounded cap/interval",
        "privacy": "Report never opens PNGs or follows capture paths; deletion audit belongs to the capture store",
    }


def _capture_mode(trial):
    value = trial.get("camera_metadata_json")
    if value in (None, ""):
        return "disabled"
    metadata = _json_object(value, "camera_metadata_json")
    capture = metadata.get("score_crop_capture")
    if capture is None:
        return "disabled"
    if not isinstance(capture, dict) or type(capture.get("enabled")) is not bool:
        raise ValueError("Invalid score-crop capture mode")
    return "enabled" if capture["enabled"] else "disabled"


def _markdown(document):
    completion = document["completion"]
    lines = ["# Controlled-distance PAD diagnostic audit", "",
             f"**{document['status']} — {SCOPE}; NOT OFFICIAL ACCURACY / NOT FREEZABLE.**", "",
             "EXAMPLE_ONLY synthetic metadata, not presentation evidence." if document["example_only"] else
             "Operator-declared P01 presentations; existing assets may be reused. No independent procedural verification from numeric logs alone.", "",
             f"Planned IDs attempted {completion['completed_planned']}/{completion['planned']}; "
             f"retained attempts {completion['total_attempts']}, retries {completion['retry_attempts']}.", "",
                  "Only the planned distance varies: 60/80/100 cm; normal lighting, frontal angle 0, one frozen inference profile.",
                  "Predeclared distance order rotates across repeats within each presentation type to reduce time-order confounding; it does not establish causality.",
             "COMPLETED means attempted, including ERROR/UNKNOWN; it is not an accuracy pass or permission to promote this audit to official test.", "",
             "## Outcomes by distance and type", "",
             "| Distance cm | Type | Attempts | LIVE | SPOOF | UNKNOWN | NO_FACE | ERROR | Binary / non-response | Scored / all frames |",
             "|---:|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for distance, groups in document["by_distance_type"].items():
        for attack, summary in groups.items():
            counts = summary["all_attempts"]["counts"]
            decisions = counts["final_decisions"]
            diagnostic = summary["frames"]
            lines.append(f"| {distance} | {attack} | {counts['trials_total']} | "
                         + " | ".join(str(decisions.get(label, 0)) for label in ("LIVE", "SPOOF", "UNKNOWN", "NO_FACE", "ERROR"))
                         + f" | {counts['binary_trials']} / {counts['nonresponse_trials']} | {diagnostic['pad_scored_frames']} / {diagnostic['frames']} |")
    lines.extend(["", "All-attempt and planned-only trial metrics are diagnostic only and retained in distance_report.json, with explicit numerators/denominators.",
                  "UNKNOWN/NO_FACE/ERROR are not correct SPOOF classifications. No trial is replaced by its retry.", "",
                  "## Capture mode and comparable timing", "",
                  "Compare throughput/latency only within the same capture mode. Per-trial opt-in may vary; capture-enabled I/O is not a distance-only change."])
    for warning in document["capture_mode_warnings"]:
        lines.append(f"- {warning}")
    lines.extend(["", "| Distance cm | Type | Capture | Attempts | Frames | FPS_processed |", "|---:|---|---|---:|---:|---:|"])
    for distance, groups in document["by_distance_type_capture"].items():
        for attack, modes in groups.items():
            for mode, summary in modes.items():
                fps = summary["timing"]["fps_processed"]
                lines.append(f"| {distance} | {attack} | {mode} | {summary['all_attempts']['counts']['trials_total']} | "
                             f"{summary['frames']['frames']} | {'N/A' if fps is None else f'{fps:.4f}'} |")
    lines.extend(["", "Empty capture-mode groups have zero observations and unavailable rates/timing, never an inferred zero-percent error.", "",
                  "## Quality, crop, score and timing", "",
                  "Per-distance/type JSON separates model-scored frames, quality/context skips, detector confidence/blur, original face size, effective crop scales and decision timing.",
                  "Frame/detection measurements are correlated; score is not a calibrated probability. No image is embedded in this report.",
                  "Exact 80x80 input capture, if separately enabled, is conditional on PAD inference eligibility; it cannot reconstruct quality/context rejects.",
                  "Capture limits/interval and writer timing can affect throughput; neither finite scores nor saved crops are independent attack trials.", "",
                  f"Explicit capture enabled in {document['overall']['score_crop_capture']['explicit_enabled_trials']} attempts; "
                  f"historically saved {document['overall']['score_crop_capture']['frames_saved_historical']} model-input crops. "
                  "This report does not inspect current image storage/deletion state; deleting crops does not change historical saved counts or numeric CSV.", "",
                  "## Frozen provenance and limits", "",
                  f"Run `{document['run_id']}`; profile `{document['optimization_profile']}`; "
                  f"fingerprint SHA256 `{document['provenance']['fingerprint_sha256']}`.",
                  "Model/config/source hashes and operator-declared conditions are recorded in config.json and distance_report.json.",
                  "Approximate physical distance/lighting and continuous playback require operator compliance; logs do not measure lux or verify raw presentation content.",
                  "P01 only, counterbalanced planned order and reused assets; time/lighting drift may still confound a distance effect. No ISO, generalization, grade or control-authorization claim.",
                  "This diagnostic audit cannot be frozen as a pilot or used as official held-out data. Do not rename existing assets to imply a new test split.", ""])
    return "\n".join(lines)


def report_distance(directory):
    """Regenerate derived diagnostics without current model/environment checks."""
    with _anchored_audit_directory(directory) as (descriptor, anchored, original):
        return _report_distance(anchored, descriptor, original)


def _report_distance(directory, descriptor, original):
    if (directory / "pending_trial.json").exists():
        raise ValueError("Recover the interrupted pending distance trial before reporting")
    source_files = ("config.json", "manifest.json", "trials.csv", "frame_predictions.csv")
    before = {name: file_hash(directory / name) for name in source_files}
    config, manifest = check_distance(directory, runtime=False)
    trials = validate_run_trials(config, manifest, load_trials(directory / "trials.csv"))
    frames = _frames(directory / "frame_predictions.csv", trials, config["run_id"], config["fingerprint"])
    planned_ids = {row["trial_id"] for row in manifest}
    completed = planned_ids & {row["trial_id"] for row in trials}
    trial_ids = {row["trial_id"]: row for row in trials}
    by_distance, by_distance_type, by_distance_type_capture = {}, {}, {}
    capture_mode_warnings = []
    for distance in DISTANCES_CM:
        subset = [row for row in trials if row["distance_cm"] == distance]
        selected_frames = [row for row in frames if trial_ids[row["trial_id"]]["distance_cm"] == distance]
        by_distance[str(distance)] = _summarize(subset, selected_frames, planned_ids)
        by_distance_type[str(distance)] = {}
        by_distance_type_capture[str(distance)] = {}
        for _, _, attack in GROUPS:
            group = [row for row in subset if row["attack_type"] == attack]
            ids = {row["trial_id"] for row in group}
            group_frames = [row for row in selected_frames if row["trial_id"] in ids]
            by_distance_type[str(distance)][attack] = _summarize(group, group_frames, planned_ids)
            modes = {}
            for mode in ("enabled", "disabled"):
                mode_trials = [row for row in group if _capture_mode(row) == mode]
                mode_ids = {row["trial_id"] for row in mode_trials}
                mode_frames = [row for row in group_frames if row["trial_id"] in mode_ids]
                modes[mode] = _summarize(mode_trials, mode_frames, planned_ids)
            by_distance_type_capture[str(distance)][attack] = modes
            if all(modes[mode]["all_attempts"]["counts"]["trials_total"] for mode in ("enabled", "disabled")):
                capture_mode_warnings.append(
                    f"MIXED_CAPTURE_MODE: {distance}cm/{attack} includes capture enabled and disabled; compare timing within the same capture mode only")
    after = {name: file_hash(directory / name) for name in source_files}
    if before != after:
        raise ValueError("Audit inputs changed during reporting; retry on a stable snapshot")
    document = {
        "schema_version": 1, "dataset_version": DATASET_VERSION,
        "scope": SCOPE, "phase": "audit", "audit_kind": AUDIT_KIND,
        "status": "NOT_EVALUATED" if not trials else "COMPLETED" if completed == planned_ids else "PARTIAL",
        "run_id": config["run_id"], "generated_at": datetime.now(timezone.utc).isoformat(),
        "example_only": any("EXAMPLE_ONLY" in row.get("notes", "") for row in trials),
        "optimization_profile": config["optimization"]["profile"],
        "completion": {"planned": len(planned_ids), "completed_planned": len(completed),
                       "total_attempts": len(trials), "retry_attempts": sum(row["trial_id"] not in planned_ids for row in trials),
                       "missing_planned_trial_ids": sorted(planned_ids - completed)},
        "overall": _summarize(trials, frames, planned_ids),
        "by_distance": by_distance, "by_distance_type": by_distance_type,
        "by_distance_type_capture": by_distance_type_capture,
        "capture_mode_warnings": capture_mode_warnings,
        "provenance": {"input_sha256": before, "fingerprint_sha256": config["fingerprint_sha256"],
                       "manifest_sha256": config["manifest_sha256"], "fingerprint": config["fingerprint"]},
        "official_test": {"promotable": False, "status": "NOT_MEASURED_BY_THIS_AUDIT"},
    }
    current = os.stat(original, follow_symlinks=False)
    anchored = os.fstat(descriptor)
    if not stat.S_ISDIR(current.st_mode) or (current.st_dev, current.st_ino) != (anchored.st_dev, anchored.st_ino):
        raise ValueError("Audit directory was redirected during reporting")
    for name in DERIVED_REPORT_FILES:
        _check_derived_target(descriptor, name)
    _write_derived_report(descriptor, "distance_report.json", json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    _write_derived_report(descriptor, "DISTANCE_REPORT.md", _markdown(document))
    return document
