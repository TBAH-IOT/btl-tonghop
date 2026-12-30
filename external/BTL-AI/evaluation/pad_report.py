"""Private, reproducible reports derived from trial/frame CSVs, never images."""

import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import statistics
import tempfile
from dataclasses import asdict, fields

from evaluation.pad_metrics import DECISIONS, compute_metrics, load_trials
from evaluation.pad_protocol import check_run, file_hash, validate_run_trials, write_json
from evaluation.pad_runner import FRAME_COLUMNS
from src.vision.temporal_decision import TemporalConfig, TemporalDecision


PLOT_NAMES = ("confusion_matrix.png", "error_rates.png", "latency.png")
TEMPORAL_FRAME_COLUMNS = (
    "decision_label", "decision_reason", "ever_accepted_live", "face_track_id",
    "continuity_epoch", "quality_json", "decision_ms", "decision_timestamp_ms",
)


def _decision_policy(fingerprint):
    optimization = fingerprint.get("optimization")
    if optimization is not None:
        if not isinstance(optimization, dict) or not isinstance(optimization.get("settings"), dict):
            raise ValueError("Optimization fingerprint needs effective settings")
        policy = optimization["settings"].get("decision_policy")
    else:
        policy = fingerprint.get("decision_policy", "last_frame_v1")
    if policy not in ("last_frame_v1", "temporal_v2"):
        raise ValueError("Unsupported recorded decision policy")
    return policy


def _boolean(value, name):
    if type(value) is bool:
        return value
    if isinstance(value, str) and value.lower() in ("true", "false"):
        return value.lower() == "true"
    raise ValueError(f"{name} must be true or false")


def _json_object(value, name):
    try:
        def invalid_constant(token):
            raise ValueError(f"Non-finite {name}: {token}")
        result = json.loads(value, parse_constant=invalid_constant)
        # Also reject finite-looking JSON exponentials that overflow to infinity.
        json.dumps(result, allow_nan=False)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid {name}") from exc
    if not isinstance(result, dict):
        raise ValueError(f"{name} must contain an object")
    return result


def _temporal_parameters(fingerprint):
    settings = fingerprint["optimization"]["settings"]
    parameters = settings.get("temporal")
    if not isinstance(parameters, dict) or set(parameters) != {field.name for field in fields(TemporalConfig)}:
        raise ValueError("Temporal fingerprint must freeze every effective parameter")
    if settings.get("tracking") is not True:
        raise ValueError("Temporal report requires per-track continuity logging")
    return TemporalConfig(**parameters)


def _temporal_frame(row, *, max_frame_age_ms):
    row["decision_ms"] = _number(row["decision_ms"], "decision_ms")
    row["decision_timestamp_ms"] = _number(row["decision_timestamp_ms"], "decision_timestamp_ms", integer=True)
    if row["decision_label"] not in DECISIONS or not row["decision_reason"]:
        raise ValueError("Temporal frame needs a valid decision label/reason")
    row["ever_accepted_live"] = _boolean(row["ever_accepted_live"], "frame ever_accepted_live")
    row["face_track_id"] = _number(row["face_track_id"], "face_track_id", optional=True, integer=True)
    row["continuity_epoch"] = _number(row["continuity_epoch"], "continuity_epoch", optional=True, integer=True)
    if (row["face_track_id"] is None) != (row["continuity_epoch"] is None):
        raise ValueError("Track ID and epoch must both exist or both be absent")
    diagnostics = _json_object(row["quality_json"], "quality_json")
    payload = diagnostics.get("temporal_input")
    required = {"label", "score", "quality_good", "track_key", "invalidate_reason", "spoof_veto_only"}
    if not isinstance(payload, dict) or set(payload) != required:
        raise ValueError("quality_json needs the complete temporal_input contract")
    if payload["label"] not in DECISIONS or type(payload["quality_good"]) is not bool:
        raise ValueError("Invalid temporal_input label/quality_good")
    if type(payload["spoof_veto_only"]) is not bool:
        raise ValueError("spoof_veto_only must be boolean")
    score = payload["score"]
    if score is not None:
        if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("temporal_input score must be a finite JSON number in [0,1]")
    key = payload["track_key"]
    if key is not None and (not isinstance(key, list) or len(key) != 2
                            or any(type(value) is not int or value < 0 for value in key)):
        raise ValueError("temporal_input track_key must be [ID, epoch] or null")
    expected_key = None if row["face_track_id"] is None else [row["face_track_id"], row["continuity_epoch"]]
    if key != expected_key:
        raise ValueError("Temporal track key disagrees with recorded ID/epoch")
    invalidation = payload["invalidate_reason"]
    if invalidation is not None:
        if not isinstance(invalidation, str) or not invalidation:
            raise ValueError("invalidate_reason must be a nonempty string or null")
        if payload["label"] != "UNKNOWN" or score is not None or payload["quality_good"]:
            raise ValueError("Invalidated evidence must be UNKNOWN without a score")
        if payload["spoof_veto_only"] != (row["pad_label"] == "SPOOF"):
            raise ValueError("Untrusted raw SPOOF must preserve veto-only evidence")
    elif (payload["label"] != row["pad_label"] or score != row["pad_score"]
          or payload["quality_good"] != (row["pad_score"] is not None) or payload["spoof_veto_only"]):
        raise ValueError("Temporal input changed raw evidence without invalidation")
    if row["face_count"] != 1 and (invalidation is not None or key is not None):
        raise ValueError("Absent/multiple faces cannot have selected track evidence")
    tracks = diagnostics.get("tracks")
    if not isinstance(tracks, list) or any(not isinstance(track, dict) for track in tracks):
        raise ValueError("Temporal diagnostics require track metadata")
    selected_status = diagnostics.get("selected_tracking_status")
    matching = [] if key is None else [track for track in tracks if
        type(track.get("track_id")) is int and type(track.get("continuity_epoch")) is int
        and track.get("track_id") == key[0] and track.get("continuity_epoch") == key[1]]
    if key is not None and len(matching) != 1:
        raise ValueError("Selected temporal track missing or duplicated in diagnostics")
    if matching and matching[0].get("tracking_status") != selected_status:
        raise ValueError("Selected tracking status disagrees with diagnostic track")
    if score is not None and (key is None or selected_status != "ACTIVE"
                              or matching[0].get("quality_status") != "GOOD"):
        raise ValueError("Scored temporal input needs a current ACTIVE GOOD track")
    frame_timestamp = _number(row["timestamp_ms"], "temporal source timestamp_ms", integer=True)
    if matching and (matching[0].get("tracking_status") not in ("ACTIVE", "AMBIGUOUS", "REACQUIRED")
                     or type(matching[0].get("last_seen_ms")) is not int
                     or matching[0]["last_seen_ms"] != frame_timestamp):
        raise ValueError("Selected track is not a current detection")
    age = diagnostics.get("frame_age_ms")
    if type(age) is not int or age != row["decision_timestamp_ms"] - frame_timestamp:
        raise ValueError("frame_age_ms disagrees with decision/source clocks")
    expected_invalidation = None
    if row["face_count"] == 1:
        expected_invalidation = ("FUTURE_FRAME" if age < 0 else "STALE_FRAME" if age > max_frame_age_ms else
                                 "TRACK_ASSOCIATION_UNCERTAIN" if key is None else
                                 "TRACK_" + selected_status if selected_status != "ACTIVE" else None)
    if invalidation != expected_invalidation:
        raise ValueError("Temporal invalidation does not match freshness/current-track gate")
    row["_temporal_input"] = payload
    row["_diagnostics"] = diagnostics


def _verify_temporal_trial(trial, samples, fingerprint):
    settings = fingerprint["optimization"]["settings"]
    policy = _temporal_parameters(fingerprint)
    engine = TemporalDecision(policy, live_threshold=fingerprint["pad"]["live_threshold"],
                              spoof_threshold=fingerprint["pad"]["spoof_threshold"])
    if trial.get("frames_processed") in (None, ""):
        raise ValueError("Temporal trial requires complete frame coverage")
    for row in samples:
        payload = row["_temporal_input"]
        age = row["_diagnostics"]["frame_age_ms"]
        if row["face_count"] == 1 and (age < 0 or age > policy.max_gap_ms) and payload["invalidate_reason"] is None:
            raise ValueError("Stale/future face evidence must invalidate current temporal state")
        result = engine.update(
            timestamp_ms=row["decision_timestamp_ms"], label=payload["label"], score=payload["score"],
            face_count=row["face_count"], track_key=tuple(payload["track_key"]) if payload["track_key"] is not None else None,
            quality_good=payload["quality_good"], reason=payload["invalidate_reason"] or row["reason"],
        )
        if payload["invalidate_reason"] is not None:
            result = engine.invalidate_current(payload["invalidate_reason"], spoof_evidence=payload["spoof_veto_only"])
        if (result.status != row["decision_label"] or result.reason != row["decision_reason"]
                or result.ever_accepted_live != row["ever_accepted_live"]):
            raise ValueError("Recorded temporal prefix disagrees with causal reconstruction")
    metadata = _json_object(trial.get("camera_metadata_json"), "temporal camera_metadata_json")
    finish = metadata.get("decision_finish_timestamp_ms")
    if finish is None and trial["final_decision"] != "ERROR":
        raise ValueError("Only ERROR may lack a trustworthy finish clock")
    if finish is not None:
        if type(finish) is not int or finish < 0:
            raise ValueError("Temporal finish clock must be a nonnegative integer")
        if samples and finish < samples[-1]["decision_timestamp_ms"]:
            raise ValueError("Temporal finish clock precedes the last decision")
    result = engine.finish(timestamp_ms=finish, error=trial["final_decision"] == "ERROR")
    if metadata.get("optimization_profile") != settings.get("profile"):
        raise ValueError("Trial optimization profile disagrees with frozen settings")
    stored_final = metadata.get("temporal_final")
    recovered = trial["final_decision"] == "ERROR" and "INTERRUPTED:" in trial.get("notes", "")
    if stored_final is not None:
        if not isinstance(stored_final, dict) or set(stored_final) != set(asdict(result)):
            raise ValueError("Stored temporal_final needs the complete result schema")
        for name in ("ever_accepted_live", "current_live_allowed", "spoof_veto"):
            if type(stored_final[name]) is not bool:
                raise ValueError("Temporal final boolean fields must be JSON booleans")
        for name in ("stable_live_frames", "stable_spoof_frames", "valid_until_ms"):
            value = stored_final[name]
            if value is None and name == "valid_until_ms":
                continue
            if type(value) is not int or value < 0:
                raise ValueError("Temporal final frame counts/deadlines must be nonnegative integers")
        if stored_final != asdict(result):
            raise ValueError("Stored temporal_final disagrees with finish-clock reconstruction")
    elif not recovered:
        raise ValueError("Missing temporal_final requires an interrupted ERROR recovery record")
    if result.status != trial["final_decision"] or result.ever_accepted_live != trial["ever_accepted_live"]:
        raise ValueError("Temporal trial final/sticky disagrees with reconstructed evidence")


def _number(value, name, *, optional=False, integer=False):
    if optional and value in (None, ""):
        return None
    if isinstance(value, bool) or value is None or value == "":
        raise ValueError(f"{name} must be a finite nonnegative number")
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite nonnegative number") from exc
    if not math.isfinite(result) or result < 0 or (integer and not result.is_integer()):
        raise ValueError(f"{name} must be a finite nonnegative {'integer' if integer else 'number'}")
    return int(result) if integer else result


def _quantile(values, probability):
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _distribution(values):
    return {
        "samples": len(values), "mean": statistics.fmean(values) if values else None,
        "p50": _quantile(values, .5) if values else None,
        "p95": _quantile(values, .95) if len(values) >= 20 else None,
        "p99": _quantile(values, .99) if len(values) >= 100 else None,
    }


def _frames(path, trials, run_id, fingerprint):
    """Reject malformed/orphan/duplicate samples before publishing measurements."""
    trials_by_id = {row["trial_id"]: row for row in trials}
    per_trial = {key: [] for key in trials_by_id}
    rows, keys = [], set()
    policy = _decision_policy(fingerprint)
    temporal_config = _temporal_parameters(fingerprint) if policy == "temporal_v2" else None
    try:
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.DictReader(stream, strict=True)
            header = reader.fieldnames
            if (not header or len(set(header)) != len(header) or any(not key for key in header)
                    or not set(FRAME_COLUMNS).issubset(header)):
                raise ValueError("frame_predictions.csv needs unique columns and the complete frame schema")
            if policy == "temporal_v2" and not set(TEMPORAL_FRAME_COLUMNS).issubset(header):
                raise ValueError("Temporal frame CSV lacks required decision/continuity diagnostics")
            for source in reader:
                if None in source or any(value is None for value in source.values()):
                    raise ValueError("Frame CSV field count does not match header")
                row = dict(source)
                trial_id = row["trial_id"]
                if row["run_id"] != run_id or trial_id not in trials_by_id:
                    raise ValueError("Orphan frame sample or mismatched run_id")
                row["frame_idx"] = _number(row["frame_idx"], "frame_idx", integer=True)
                key = trial_id, row["frame_idx"]
                if key in keys:
                    raise ValueError("Duplicate frame sample")
                keys.add(key)
                row["timestamp_ms"] = _number(row["timestamp_ms"], "timestamp_ms")
                row["face_count"] = _number(row["face_count"], "face_count", integer=True)
                if row["face_detected"].lower() not in ("true", "false"):
                    raise ValueError("face_detected must be true or false")
                row["face_detected"] = row["face_detected"].lower() == "true"
                if row["face_detected"] != (row["face_count"] > 0):
                    raise ValueError("face_detected and face_count disagree")
                if row["pad_label"] not in DECISIONS:
                    raise ValueError("Invalid frame pad_label")
                row["pad_score"] = _number(row["pad_score"], "pad_score", optional=True)
                row["inference_ms"] = _number(row["inference_ms"], "inference_ms", optional=True)
                row["pipeline_ms"] = _number(row["pipeline_ms"], "pipeline_ms")
                if row["pad_score"] is not None:
                    if (row["pad_score"] > 1 or row["face_count"] != 1
                            or row["pad_label"] in ("NO_FACE", "ERROR") or row["inference_ms"] is None):
                        raise ValueError("Scored PAD frame needs one face, valid score/label and inference time")
                    thresholds = fingerprint.get("pad")
                    if thresholds:
                        expected = ("LIVE" if row["pad_score"] >= thresholds["live_threshold"] else
                                    "SPOOF" if row["pad_score"] <= thresholds["spoof_threshold"] else "UNKNOWN")
                        if row["pad_label"] != expected:
                            raise ValueError("Frame PAD label does not match frozen score thresholds")
                elif row["pad_label"] in ("LIVE", "SPOOF") or row["inference_ms"] is not None:
                    raise ValueError("Binary PAD/inference sample requires a score")
                if row["inference_ms"] is not None and row["inference_ms"] > row["pipeline_ms"] + 1e-6:
                    raise ValueError("inference_ms exceeds pipeline_ms")
                if policy == "temporal_v2":
                    _temporal_frame(row, max_frame_age_ms=temporal_config.max_gap_ms)
                elif row.get("decision_ms") not in (None, ""):
                    row["decision_ms"] = _number(row["decision_ms"], "decision_ms")
                previous = per_trial[trial_id]
                if row["frame_idx"] != len(previous):
                    raise ValueError("Frame indices must be contiguous in acquisition order")
                if previous and row["timestamp_ms"] < previous[-1]["timestamp_ms"]:
                    raise ValueError("Frame timestamp moved backwards")
                previous.append(row)
                rows.append(row)
    except (csv.Error, UnicodeError) as exc:
        raise ValueError(f"Invalid frame_predictions.csv: {exc}") from exc
    for trial_id, trial in trials_by_id.items():
        if trial.get("frames_processed") not in (None, ""):
            count = _number(trial["frames_processed"], "frames_processed", integer=True)
            samples = per_trial[trial_id]
            if count != len(samples):
                raise ValueError("frames_processed does not match frame CSV samples")
            if policy == "last_frame_v1" and trial["ever_accepted_live"] != any(row["pad_label"] == "LIVE" for row in samples):
                raise ValueError("Trial sticky acceptance does not match frame LIVE history")
            if policy == "last_frame_v1" and trial["final_decision"] != "ERROR":
                expected = ("UNKNOWN" if any(row["face_count"] > 1 for row in samples) else
                            samples[-1]["pad_label"] if samples else "NO_FACE")
                if trial["final_decision"] != expected:
                    raise ValueError("Trial final decision contradicts last_frame_v1 frame history")
        if policy == "temporal_v2":
            _verify_temporal_trial(trial, per_trial[trial_id], fingerprint)
    return rows


def _completion(config, manifest, trials):
    run_id = config["run_id"]
    planned = {}
    for item in manifest:
        trial_id = item["trial_id"]
        if item["run_id"] != run_id or trial_id in planned:
            raise ValueError("Manifest has duplicate trial IDs or mismatched run_id")
        planned[trial_id] = item
    if config["phase"] not in ("pilot", "test") or not planned:
        raise ValueError("A nonempty pilot/test manifest is required")
    recorded = {row["trial_id"]: row for row in trials}
    retry_ids = [row["trial_id"] for row in trials if row["trial_id"] not in planned]
    completed_ids = sorted(set(planned) & set(recorded))
    status = ("NOT_EVALUATED" if not trials else
              "COMPLETED" if len(completed_ids) == len(planned) else "PARTIAL")
    return {
        "status": status, "phase": config["phase"], "planned": len(planned),
        "completed_planned": len(completed_ids), "total_attempts": len(trials),
        "retry_attempts": len(retry_ids), "retry_trial_ids": retry_ids,
        "missing_planned_trial_ids": sorted(set(planned) - set(recorded)),
        "completion_definition": "All planned IDs attempted, including failures; not an accuracy pass",
    }


def _timing(trials, frames):
    measured_frames, seconds, included, missing = 0, 0.0, 0, 0
    for row in trials:
        count = _number(row.get("frames_processed"), "frames_processed", optional=True, integer=True)
        elapsed = _number(row.get("measured_seconds"), "measured_seconds", optional=True)
        if count is None or elapsed is None or elapsed == 0:
            missing += 1
            continue
        measured_frames += count
        seconds += elapsed
        included += 1
    result = {
        "inference_ms": _distribution([row["inference_ms"] for row in frames if row["pad_score"] is not None]),
        "pipeline_ms": _distribution([row["pipeline_ms"] for row in frames]),
        "decision_window_ms": _distribution([row["decision_latency_ms"] for row in trials
                                               if row["decision_latency_ms"] is not None]),
        "frames_logged": len(frames), "fps_frames": measured_frames, "fps_measured_seconds": seconds,
        "fps_trials_included": included, "fps_trials_without_known_duration": missing,
        "fps_processed": measured_frames / seconds if seconds > 0 else None,
        "scope": "Warmup/countdown excluded by runner; pipeline excludes acquisition/UI/I/O; aggregate FPS includes measured acquisition/UI/I/O",
        "quantiles": "Linear interpolation; p95 requires >=20 samples; p99 requires >=100; no FPS-to-latency conversion",
    }
    decisions = [row["decision_ms"] for row in frames if row.get("decision_ms") not in (None, "")]
    if decisions:
        result["decision_ms"] = _distribution(decisions)
        result["scope"] += "; decision_ms is measured separately after detection/PAD and is excluded from pipeline_ms"
    return result


def _camera_observations(trials):
    observations = {}
    for row in trials:
        value = row.get("camera_metadata_json")
        if value in (None, ""):
            continue
        try:
            def invalid_constant(token):
                raise ValueError(f"Non-finite camera metadata: {token}")
            metadata = json.loads(value, parse_constant=invalid_constant)
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid camera_metadata_json") from exc
        if not isinstance(metadata, dict):
            raise ValueError("camera_metadata_json must contain an object")
        observations[row["trial_id"]] = metadata
    return observations


def _private_text(path, content):
    path=Path(path)
    if path.is_symlink() or path.exists() and path.stat().st_nlink!=1:
        raise ValueError('Derived output cannot be a symlink/hardlink')
    fd,name=tempfile.mkstemp(prefix='.'+path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            os.fchmod(stream.fileno(),0o600);stream.write(content);stream.flush();os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)


def _display(value):
    return "N/A" if value is None else f"{value:.4f}"


def _markdown(document):
    completion = document["completion"]
    lines = ["# Face PAD evaluation report", "", f"**{document['status']} — {document['scope']}**", "",
             f"Run `{document['run_id']}`; phase `{completion['phase']}`; "
             f"planned IDs attempted {completion['completed_planned']}/{completion['planned']}; "
             f"all retained attempts {completion['total_attempts']} (retries {completion['retry_attempts']}).", "",
             "COMPLETED means every planned ID was attempted, including errors. It is not an accuracy pass.",
             "Pilot/validation metrics are not official test results. All-attempt metrics below include retained retries; planned-only metrics are also in metrics.json.", "",
             "**EXAMPLE_ONLY — synthetic fixtures, not real PAD evidence.**" if document["example_only"] else "Operator-labelled real trial data; procedural compliance still requires review.", "",
             "## Classifier and operational metrics", "",
             "One unit is one presentation trial. Rates are percentages; N/A means unavailable denominator.",
             "UNKNOWN/NO_FACE/ERROR are non-responses, excluded from binary APCER/BPCER and shown separately.",
             "Sticky ever_accepted_live is passive-classifier acceptance only; authorization and active challenge are not measured.", "",
             "| Metric | Percent | Numerator / denominator |", "|---|---:|---|"]
    for name, value in document["metrics"].items():
        if name in ("fps_processed", "latency_p95_ms"):
            continue
        ratio = document["denominators"].get(name)
        fraction = f"{ratio['numerator']} / {ratio['denominator']}" if ratio else "derived; see policies"
        lines.append(f"| {name} | {_display(value)} | {fraction} |")
    lines.extend(["", "## Binary confusion (positive = SPOOF)", "",
                  "| Actual / final | SPOOF | LIVE |", "|---|---:|---:|"])
    confusion = document["confusion_matrix"]
    lines.extend([f"| SPOOF | {confusion['TP']} | {confusion['FN']} |",
                  f"| LIVE | {confusion['FP']} | {confusion['TN']} |", "",
                  f"Binary trials: {confusion['included_binary_trials']}; excluded non-responses: {confusion['excluded_nonresponses']}.",
                  "", "## Timing", "", f"Aggregate FPS_processed: {_display(document['timing']['fps_processed'])}; "
                  f"{document['timing']['fps_frames']} frames / {document['timing']['fps_measured_seconds']:.6f} actual seconds; "
                  f"{document['timing']['fps_trials_without_known_duration']} attempts without known positive duration.", "",
                  "| Measurement (ms) | Samples | Mean | p50 | p95 | p99 |", "|---|---:|---:|---:|---:|---:|"])
    for name in ("inference_ms", "pipeline_ms", "decision_ms", "decision_window_ms"):
        if name not in document["timing"]:
            continue
        distribution = document["timing"][name]
        lines.append(f"| {name} | {distribution['samples']} | " + " | ".join(_display(distribution[key]) for key in ("mean", "p50", "p95", "p99")) + " |")
    lines.extend(["", document["timing"]["scope"], document["timing"]["quantiles"], "",
                  "PAD inference samples require a PAD score; quality/context skips are not zero-millisecond inference.",
                  "Frame/trial decision consistency is checked only when frames_processed declares complete generated-frame coverage; legacy minimal rows cannot establish that coverage.",
                  "decision_window_ms is the measured trial decision window, not single-inference latency.", "",
                  f"Actual camera metadata available for {len(document['camera_observations'])} attempts; "
                  "see camera_observations in metrics.json for requested/driver-reported settings, warnings and observed frame sizes.", "",
                  "## Provenance", "", f"Decision policy: `{document['provenance']['fingerprint'].get('decision_policy', 'UNSPECIFIED')}`.",
                  f"Commit: `{document['provenance']['fingerprint'].get('commit', 'UNVERSIONED')}`.",
                  f"Fingerprint SHA256: `{document['provenance']['fingerprint_sha256']}`.",
                  f"Manifest SHA256: `{document['provenance']['manifest_sha256']}`.",
                  "Config/model/source hashes, effective parameters and environment are preserved in metrics.json and config.json.", ""])
    for name, model in document["provenance"]["fingerprint"].get("models", {}).items():
        lines.append(f"- {name}: SHA256 `{model.get('sha256', 'UNAVAILABLE')}`.")
    optimization = document["provenance"].get("optimization")
    if optimization is not None:
        temporal = optimization["settings"].get("decision_policy") == "temporal_v2"
        lines.extend(["", f"Optimization profile: `{optimization.get('profile')}`; "
                      f"effective policy `{optimization['settings'].get('decision_policy')}`.",
                      "Temporal decisions are reconstructed from recorded inputs/track epochs and the actual post-cleanup finish clock; raw PAD labels remain separate." if temporal else
                      "Recorded last_frame_v1 decisions retain raw PAD final/sticky semantics; diagnostics do not enable temporal classification.",
                      "decision_ms measures the live decision call separately from inference/pipeline; CSV verification is not a new camera benchmark."])
    lines.extend(["", "## Limits", "", "Subjects: " + ', '.join(document.get('subjects',['P01'])) + "; repeated presentations are correlated and do not establish cross-person generalization.",
                  "No independent accuracy, hardware, motor authorization or course-grade claim follows from this report.",
                  "No raw images are included. Charts use measured metadata only; missing data does not become a zero-percent plot.",
                  f"Plot status: `{document['plots']['status']}`.", ""])
    for name in document["plots"]["files"]:
        lines.extend([f"![{name}]({name})", ""])
    return "\n".join(lines)


def _plots(directory, document, frames, enabled):
    # Derived plots may be replaced; never retain a stale graph after CSV changes.
    for name in PLOT_NAMES:
        (directory / name).unlink(missing_ok=True)
    if not enabled:
        return {"status": "DISABLED", "files": []}
    has_binary = document["confusion_matrix"]["included_binary_trials"] > 0
    rates = [(name, document["metrics"][name]) for name in (
        "apcer_print_percent", "apcer_phone_photo_percent", "apcer_replay_video_percent", "bpcer_percent")
             if document["metrics"][name] is not None]
    if not has_binary and not rates and not frames:
        return {"status": "NOT_EVALUATED", "files": []}
    try:
        cache = directory / ".matplotlib-cache"
        cache.mkdir(mode=0o700, exist_ok=True)
        os.chmod(cache, 0o700)
        previous_cache = os.environ.get("MPLCONFIGDIR")
        os.environ["MPLCONFIGDIR"] = str(cache.resolve())
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import pyplot as plt
    except ImportError:
        return {"status": "OPTIONAL_DEPENDENCY_MISSING", "files": []}
    finally:
        if "previous_cache" in locals():
            if previous_cache is None:
                os.environ.pop("MPLCONFIGDIR", None)
            else:
                os.environ["MPLCONFIGDIR"] = previous_cache
    files = []

    def save(figure, name):
        path = directory / name
        # Create with private permissions before the backend writes any bytes.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.close(fd)
        os.chmod(path, 0o600)
        try:
            figure.savefig(path, dpi=140, bbox_inches="tight")
        finally:
            plt.close(figure)
        files.append(name)

    prefix = f"{document['scope']} / {document['status']}"
    if has_binary:
        confusion = document["confusion_matrix"]
        values = [[confusion["TP"], confusion["FN"]], [confusion["FP"], confusion["TN"]]]
        figure, axes = plt.subplots(figsize=(5, 4))
        axes.imshow(values, cmap="Blues")
        axes.set(xticks=[0, 1], yticks=[0, 1], xticklabels=["SPOOF", "LIVE"],
                 yticklabels=["SPOOF", "LIVE"], xlabel="Final prediction", ylabel="Ground truth",
                 title=f"{prefix}\nBinary trials only; positive=SPOOF")
        for row in range(2):
            for column in range(2):
                axes.text(column, row, str(values[row][column]), ha="center", va="center")
        save(figure, "confusion_matrix.png")
    if rates:
        figure, axes = plt.subplots(figsize=(8, 4))
        axes.bar([name.removesuffix("_percent") for name, _ in rates], [value for _, value in rates])
        axes.set(ylabel="Percent", ylim=(0, 100), title=f"{prefix}\nAvailable binary rates only; missing groups omitted")
        axes.tick_params(axis="x", labelrotation=20)
        save(figure, "error_rates.png")
    if frames:
        figure, axes = plt.subplots(figsize=(7, 4))
        pipeline = [row["pipeline_ms"] for row in frames]
        inference = [row["inference_ms"] for row in frames if row["pad_score"] is not None]
        axes.hist(pipeline, bins="auto", alpha=.6, label=f"pipeline n={len(pipeline)}")
        if inference:
            axes.hist(inference, bins="auto", alpha=.6, label=f"PAD scored n={len(inference)}")
        axes.set(xlabel="Milliseconds", ylabel="Measured frames", title=f"{prefix}\nFrame timing; warmup excluded")
        axes.legend()
        save(figure, "latency.png")
    return {"status": "GENERATED", "files": files}


def report_run(directory, plots=True):
    """Recompute from durable CSV; no webcam, inference or cached metric inputs."""
    directory = Path(directory)
    if (directory / "pending_trial.json").exists():
        raise ValueError("Recover the pending interrupted trial before reporting")
    config, manifest = check_run(directory, check_fingerprint=False)
    if config.get("optimization") != config["fingerprint"].get("optimization"):
        raise ValueError("Optimization config disagrees with frozen fingerprint")
    trials = validate_run_trials(config, manifest, load_trials(directory / "trials.csv"))
    completion = _completion(config, manifest, trials)
    frames = _frames(directory / "frame_predictions.csv", trials, config["run_id"], config["fingerprint"])
    document = compute_metrics(trials)
    planned_ids = {item["trial_id"] for item in manifest}
    document.update(
        run_id=config["run_id"], status=completion["status"], completion=completion,
        subjects=config.get('subjects',['P01']),
        example_only=any("EXAMPLE_ONLY" in row.get("notes", "") for row in trials),
        scope="PILOT_VALIDATION_NOT_OFFICIAL" if config["phase"] == "pilot" else "OFFICIAL_TEST",
        generated_at=datetime.now(timezone.utc).isoformat(),
        planned_only=compute_metrics([row for row in trials if row["trial_id"] in planned_ids]),
        timing=_timing(trials, frames),
        camera_observations=_camera_observations(trials),
        provenance={"fingerprint": config["fingerprint"], "fingerprint_sha256": config["fingerprint_sha256"],
                    "manifest_sha256": config["manifest_sha256"], "validation": config.get("validation"),
                    "trials_sha256": file_hash(directory / "trials.csv"),
                    "frame_predictions_sha256": file_hash(directory / "frame_predictions.csv")},
    )
    document["policies"]["attempt_scope"] = "Main metrics retain all attempts, including retries; planned_only is separate"
    document["policies"]["latency_p95_ms"] = "PAD inference_ms p95 on scored frames; pipeline timing is reported separately"
    if config.get("optimization") is not None:
        document["provenance"]["optimization"] = config["optimization"]
    if _decision_policy(config["fingerprint"]) == "temporal_v2":
        document["policies"]["decision_validation"] = "Causal prefix, selected track/epoch, raw score gating, sticky acceptance and actual post-cleanup finish replayed"
    if config.get('protocol')=='team50_v1':
        document['protocol']='team50_v1'
        document['print_status']='NOT_TESTED'
        document['per_person']={person:compute_metrics([r for r in trials if r['person_id']==person]) for person in config['subjects']}
    document['acceptance_layers']={}
    for trial in trials:
        current=[r for r in frames if r['trial_id']==trial['trial_id']]
        covered=str(trial.get('frames_processed',''))==str(len(current))
        document['acceptance_layers'][trial['trial_id']]=dict(
            ever_passive_live=any(r['pad_label']=='LIVE' for r in current) if covered else None,
            ever_temporal_live=trial['ever_accepted_live'] if _decision_policy(config['fingerprint'])=='temporal_v2' else None,
            ever_authorized=None,ever_command_emitted=None,
            status='CLASSIFIER_ONLY; authorization and commands NOT_MEASURED')
    document["metrics"]["fps_processed"] = document["timing"]["fps_processed"]
    document["metrics"]["latency_p95_ms"] = document["timing"]["inference_ms"]["p95"]
    document["plots"] = _plots(directory, document, frames, plots)
    _private_text(directory / "metrics.json", json.dumps(document,ensure_ascii=False,indent=2,allow_nan=False,default=str)+'\n')
    _private_text(directory / "REPORT.md", _markdown(document))
    return document
