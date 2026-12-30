"""Private read-only score/crop audit; correlations are descriptive, not causal.

No images, embeddings or model tensors are read, generated or reconstructed.
Face occupancy in an 80x80 tensor is a bbox-based geometric estimate only. The
time axis uses recorded monotonic post-inference timestamps, not frame/FPS math.
"""

import argparse
import json
import math
import os
from pathlib import Path
import statistics

from evaluation.pad_protocol import append_csv, file_hash, write_json
from evaluation.pad_trial_diagnosis import input_hashes, load_records, negative_bursts
from src.vision.temporal_decision import TemporalConfig


FEATURES = (
    "bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2", "center_x", "center_y", "width", "height",
    "area", "aspect_ratio", "effective_crop_scale_x", "effective_crop_scale_y", "effective_crop_scale_min",
    "effective_crop_width", "effective_crop_height", "effective_crop_area", "face_pixels_original",
    "face_width_at_80_estimate", "face_height_at_80_estimate", "face_pixels_at_80_estimate", "blur", "confidence",
)


def _number(value, name):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite JSON number")
    return float(value)


def _ranks(values):
    """Average ranks for exact ties, independent of input ordering."""
    result = [0.] * len(values)
    ordered = sorted(range(len(values)), key=values.__getitem__)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and values[ordered[end]] == values[ordered[start]]:
            end += 1
        rank = (start + 1 + end) / 2
        for index in ordered[start:end]:
            result[index] = rank
        start = end
    return result


def correlation(values_x, values_y, *, spearman=False):
    """Return coefficient or None on <3 pairs/constant data; never p-values."""
    if len(values_x) != len(values_y):
        raise ValueError("Correlation arrays must have equal length")
    x = [_number(value, "correlation x") for value in values_x]
    y = [_number(value, "correlation y") for value in values_y]
    if len(x) < 3:
        return None
    if spearman:
        x, y = _ranks(x), _ranks(y)
    mx, my = statistics.fmean(x), statistics.fmean(y)
    dx, dy = [v - mx for v in x], [v - my for v in y]
    xx, yy = math.fsum(v * v for v in dx), math.fsum(v * v for v in dy)
    if xx == 0 or yy == 0:
        return None
    return max(-1., min(1., math.fsum(a * b for a, b in zip(dx, dy)) / math.sqrt(xx * yy)))


def _features(row):
    result = {name: None for name in FEATURES}
    diagnostics = row.get("_diagnostics", {})
    check = (diagnostics.get("quality") or {}).get("check")
    if not check:
        return result
    box = check.get("bbox_original")
    if not isinstance(box, list) or len(box) != 4:
        raise ValueError("Recorded check needs four original bbox coordinates")
    x1, y1, x2, y2 = [_number(value, "bbox") for value in box]
    width, height = x2 - x1, y2 - y1
    if width <= 0 or height <= 0:
        raise ValueError("Recorded bbox must have positive dimensions")
    blur = check.get("current_blur_score", check.get("blur_score"))
    confidence = _number(check.get("confidence"), "confidence")
    if not 0 <= confidence <= 1:
        raise ValueError("Recorded confidence must be in [0,1]")
    blur = None if blur is None else _number(blur, "blur")
    if blur is not None and blur < 0:
        raise ValueError("Recorded blur must be nonnegative")
    result.update(bbox_x1=x1, bbox_y1=y1, bbox_x2=x2, bbox_y2=y2, center_x=(x1+x2)/2,
                  center_y=(y1+y2)/2, width=width, height=height, area=width*height,
                  aspect_ratio=width/height, face_pixels_original=width*height,
                  blur=blur, confidence=confidence)
    crop = check.get("effective_crop_xyxy")
    if crop is not None:
        if not isinstance(crop, list) or len(crop) != 4:
            raise ValueError("Effective crop must be half-open xyxy or null")
        left, top, right, bottom = [_number(value, "crop coordinate") for value in crop]
        cw, ch = right - left, bottom - top
        if cw <= 0 or ch <= 0 or left > x1 or top > y1 or right < x2 or bottom < y2:
            raise ValueError("Effective crop must contain the full face")
        sx, sy = cw / width, ch / height
        fx, fy = 80 * width / cw, 80 * height / ch
        result.update(effective_crop_scale_x=sx, effective_crop_scale_y=sy, effective_crop_scale_min=min(sx, sy),
                      effective_crop_width=cw, effective_crop_height=ch, effective_crop_area=cw*ch,
                      face_width_at_80_estimate=fx, face_height_at_80_estimate=fy,
                      face_pixels_at_80_estimate=fx*fy)
    return result


def summarize_series(series, *, max_gap_ms=500):
    """Level and first-difference associations; gaps/track changes are not bridged."""
    correlations = {}
    for name in FEATURES:
        paired = [row for row in series if row["live_score"] is not None and row[name] is not None]
        differences = []
        for previous, current in zip(series, series[1:]):
            if (current["frame_idx"] != previous["frame_idx"] + 1 or current["track_key"] != previous["track_key"]
                    or current["decision_timestamp_ms"] <= previous["decision_timestamp_ms"]
                    or current["decision_timestamp_ms"] - previous["decision_timestamp_ms"] > max_gap_ms
                    or any(row["live_score"] is None or row[name] is None for row in (previous, current))):
                continue
            differences.append((current["live_score"] - previous["live_score"], current[name] - previous[name]))
        x, y = [row["live_score"] for row in paired], [row[name] for row in paired]
        dx, dy = [pair[0] for pair in differences], [pair[1] for pair in differences]
        correlations[name] = {
            "level": {"pairs": len(paired), "pearson": correlation(x, y), "spearman": correlation(x, y, spearman=True)},
            "first_difference": {"pairs": len(differences), "pearson": correlation(dx, dy),
                                 "spearman": correlation(dx, dy, spearman=True)},
        }
    return correlations


def analyze_score_crop(directory, trial_id):
    before = input_hashes(directory)
    config, _, trials, frames = load_records(directory)
    matches = [trial for trial in trials if trial["trial_id"] == trial_id]
    if len(matches) != 1:
        raise ValueError("Trial ID must identify exactly one retained trial")
    rows = [row for row in frames if row["trial_id"] == trial_id]
    if not rows:
        raise ValueError("Trial has no frame samples")
    if any("decision_timestamp_ms" not in row for row in rows):
        raise ValueError("Recorded post-inference timestamps are required; do not infer time from FPS")
    origin = rows[0]["decision_timestamp_ms"]
    series = []
    for row in rows:
        key = None if row["face_track_id"] is None else [row["face_track_id"], row["continuity_epoch"]]
        series.append(dict(frame_idx=row["frame_idx"], decision_timestamp_ms=row["decision_timestamp_ms"],
                           elapsed_seconds=(row["decision_timestamp_ms"]-origin)/1000,
                           raw_label=row["pad_label"], raw_reason=row["reason"], live_score=row["pad_score"],
                           track_key=key, **_features(row)))
    settings = config.get("optimization", {}).get("settings", {})
    parameters = TemporalConfig(**settings["temporal"]) if settings.get("temporal") else TemporalConfig()
    bursts = negative_bursts(rows, parameters)
    first_spoof = next((r["frame_idx"] for r in rows if r["pad_label"] == "SPOOF"), None)
    first_live = next((r["frame_idx"] for r in rows if r["pad_label"] == "LIVE"), None)
    first_stable = next((b["first_confirmable_frame"] for b in bursts if b["first_confirmable_frame"] is not None), None)
    after = input_hashes(directory)
    if before != after:
        raise ValueError("Input evidence changed during score audit")
    summaries = {}
    for name in FEATURES:
        values = [row[name] for row in series if row[name] is not None]
        summaries[name] = {"samples": len(values), "min": min(values) if values else None,
                           "median": statistics.median(values) if values else None, "max": max(values) if values else None}
    document = {
        "schema_version": 1, "run_id": config["run_id"], "trial_id": trial_id,
        "ground_truth": matches[0]["ground_truth"], "frame_count": len(rows),
        "scored_frames": sum(row["live_score"] is not None for row in series),
        "time_axis": "Recorded monotonic post-inference time minus first recorded decision; not FPS-derived or exact trial-start time",
        "time_span_seconds": series[-1]["elapsed_seconds"],
        "events": {"first_raw_spoof": first_spoof, "first_raw_live": first_live, "first_raw_stable_spoof": first_stable},
        "thresholds": {name: config["fingerprint"]["pad"][name] for name in ("live_threshold", "spoof_threshold")},
        "correlations": summarize_series(series, max_gap_ms=parameters.max_gap_ms), "feature_summary": summaries,
        "temporal_parameters": {"min_spoof_frames": parameters.min_spoof_frames,
                                "min_spoof_ms": parameters.min_spoof_ms, "max_gap_ms": parameters.max_gap_ms},
        "feature_definitions": {
            "bbox": "Original half-open xyxy pixels; width=x2-x1, height=y2-y1",
            "area_and_face_pixels_original": "Identical bbox pixel-area estimates, not a segmented face mask",
            "effective_crop": "Actual recorded half-open crop dimensions; effective axes=dimension/face dimension",
            "face_at_80": "80*face_dimension/effective_crop_dimension; product is estimated bbox occupancy, not actual tensor pixels",
            "blur": "Recorded Laplacian variance on the original face ROI; confidence is detector confidence",
        },
        "input_sha256_before": before, "input_sha256_after": after, "inputs_unchanged": True,
        "tensor_contract": {"shape": [1, 3, 80, 80], "dtype": "float32", "channels": "BGR", "range": [0, 255],
                            "actual_tensor_pixels_verified": False,
                            "occupancy": "bbox/crop geometry estimate only; not a segmented face or a reconstructed tensor"},
        "provenance": {"source_commit": config["fingerprint"].get("commit"),
                       "source_fingerprint_sha256": config["fingerprint_sha256"], "analysis_source_sha256": file_hash(__file__)},
        "limits": ["One presentation/person; consecutive samples are correlated, not independent trials.",
                   "Pearson/Spearman describe association; no IID p-values, causality or population inference.",
                   "First differences reduce sensitivity to slow trends but do not remove all time dependence or confounding.",
                   "Constant/missing features or fewer than three pairs return null, not zero association.",
                   "No raw pixels: lighting/glare/pose and the 80x80 tensor appearance cannot be verified.",
                   "No source data/model/threshold changes and no improvement/accuracy claim."],
    }
    return document, series


def _plot(path, document, series):
    cache = path.parent / ".matplotlib-cache"
    cache.mkdir(mode=0o700, exist_ok=True)
    previous_cache = os.environ.get("MPLCONFIGDIR")
    os.environ["MPLCONFIGDIR"] = str(cache.resolve())
    try:
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import pyplot as plt
    finally:
        if previous_cache is None:
            os.environ.pop("MPLCONFIGDIR", None)
        else:
            os.environ["MPLCONFIGDIR"] = previous_cache
    figure, axes = plt.subplots(figsize=(11, 5), layout="constrained")
    axes.plot([r["elapsed_seconds"] for r in series], [r["live_score"] for r in series], color="0.5", linewidth=.9)
    colors = {"LIVE": "#18834b", "SPOOF": "#c03838", "UNKNOWN": "#c78a16"}
    for label, color in colors.items():
        selected = [r for r in series if r["raw_label"] == label and r["live_score"] is not None]
        axes.scatter([r["elapsed_seconds"] for r in selected], [r["live_score"] for r in selected],
                     label=f"Raw {label} (n={len(selected)})", color=color, s=16, zorder=3)
    for name in ("live_threshold", "spoof_threshold"):
        axes.axhline(document["thresholds"][name], color="0.35", linestyle="--", linewidth=.8)
    for index, (event, frame_id) in enumerate(document["events"].items()):
        match = next((r for r in series if r["frame_idx"] == frame_id), None)
        if match is None:
            continue
        x = match["elapsed_seconds"]
        axes.axvline(x, color="0.4", linestyle=":", linewidth=.9)
        parameters = document["temporal_parameters"]
        label = {"first_raw_spoof": "first raw SPOOF", "first_raw_live": "first raw LIVE",
                 "first_raw_stable_spoof": f"first {parameters['min_spoof_frames']}-frame/{parameters['min_spoof_ms']}ms raw negative evidence"}[event]
        near_right = x > series[-1]["elapsed_seconds"] * .75
        axes.annotate(f"{frame_id}: {label}", (x, 1.02), xytext=(-5 if near_right else 5, -12-index*15),
                      textcoords="offset points", fontsize=8, rotation=0, ha="right" if near_right else "left")
    axes.set(xlabel="Seconds since first recorded post-inference decision (monotonic)",
             ylabel="Class-1 live score (not a calibrated probability)", ylim=(-.02, 1.06),
             title=f"{document['trial_id']}: recorded score chronology; no raw image reconstruction")
    axes.legend(loc="lower left", fontsize=8)
    figure.savefig(path, dpi=160)
    plt.close(figure)
    path.chmod(0o600)


def write_score_audit(directory, trial_id, output):
    directory, output = Path(directory).resolve(), Path(output).resolve()
    if output == directory or output.is_relative_to(directory) or directory.is_relative_to(output):
        raise ValueError("Use a separate new private output directory")
    if output.exists():
        raise ValueError("Output already exists; never overwrite audit evidence")
    document, series = analyze_score_crop(directory, trial_id)
    output.mkdir(mode=0o700, parents=True)
    _plot(output / "live_score_vs_time.png", document, series)
    export = [{**row, "track_key": json.dumps(row["track_key"])} for row in series]
    append_csv(output / "all_numeric.csv", tuple(export[0]), export)
    if input_hashes(directory) != document["input_sha256_before"]:
        raise ValueError("Input evidence changed while writing the score audit")
    document["artifacts"] = ["summary.json", "all_numeric.csv", "live_score_vs_time.png"]
    write_json(output / "summary.json", document, exclusive=True)
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--trial-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    document = write_score_audit(args.run_dir, args.trial_id, args.output)
    print(json.dumps({"frames": document["frame_count"], "events": document["events"], "output": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
