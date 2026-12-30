"""Reevaluate private, previously PAD-scored PNG frames without a camera/gallery.

python -m tools.evaluate_pad_capture CAPTURE_DIRECTORY [--config CONFIG] [--output NEW_JSON]
"""

import argparse
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import stat
import sys
from uuid import uuid4

import cv2
import numpy as np

from src.config import DEFAULT_LIVENESS_CONFIG, load_config
from src.core.types import FaceDetection, PADResult
from src.vision.passive_pad import PassivePAD


class CaptureEvaluationError(ValueError):
    """A capture cannot be reevaluated without guessing its source association."""


_STATUSES = ("LIVE", "SPOOF", "UNCERTAIN")
_CASES = {"unspecified", "live", "phone_photo", "printed_photo", "screen_photo", "replay_video"}
_FIELDS = {"schema_version", "image", "frame_id", "timestamp_ms", "test_case", "detections",
           "tracks", "identities", "liveness"}
_INTERPRETATION = (
    "Passive PAD reevaluation only; no identity, active challenge or authorization is reevaluated. "
    "These are selected previously PAD-scored frames, not independent trials or an accuracy estimate. "
    "Test-case labels are supplied by the operator, not inferred ground truth. "
    "A passive LIVE result does not establish liveness or grant motor permission."
)


def _integer(value, name):
    if type(value) is not int or value < 0:
        raise CaptureEvaluationError(f"{name} must be a nonnegative integer")
    return value


def _number(value, name):
    if type(value) not in (int, float):
        raise CaptureEvaluationError(f"{name} must be a finite number")
    try:
        value = float(value)
    except (OverflowError, ValueError) as exc:
        raise CaptureEvaluationError(f"{name} must be a finite number") from exc
    if not math.isfinite(value):
        raise CaptureEvaluationError(f"{name} must be a finite number")
    return value


def _score(value, name):
    value = _number(value, name)
    if not 0 <= value <= 1:
        raise CaptureEvaluationError(f"{name} must be in [0, 1]")
    return value


def _finite_json(value):
    if isinstance(value, dict):
        for item in value.values():
            _finite_json(item)
    elif isinstance(value, list):
        for item in value:
            _finite_json(item)
    elif type(value) is float and not math.isfinite(value):
        raise CaptureEvaluationError("Capture metadata contains a nonfinite number")


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CaptureEvaluationError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _no_symlinks(path):
    path = Path(path).absolute()
    for component in (path, *path.parents):
        if component.is_symlink():
            raise CaptureEvaluationError("Symlinks are not allowed in capture/report paths")
    return path


def _read_regular(path):
    _no_symlinks(path)
    # Nonblocking open lets the regular-file check reject a FIFO/device instead
    # of waiting indefinitely for an unrelated writer before fstat can run.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise CaptureEvaluationError("Capture inputs must be regular files")
        return handle.read()


def _bbox(value, name):
    if not isinstance(value, list) or len(value) != 4:
        raise CaptureEvaluationError(f"{name} must contain four xyxy coordinates")
    box = tuple(_number(item, name) for item in value)
    width, height = box[2] - box[0], box[3] - box[1]
    if box[0] < 0 or box[1] < 0 or width <= 0 or height <= 0 or not math.isfinite(width * height):
        raise CaptureEvaluationError(f"{name} must be a finite positive image box")
    return box


def _key(item, name):
    if not isinstance(item, dict):
        raise CaptureEvaluationError(f"{name} must be an object")
    return (_integer(item.get("track_id"), f"{name}.track_id"),
            _integer(item.get("continuity_epoch"), f"{name}.continuity_epoch"))


def _detection(item):
    fields = {"bbox", "confidence", "quality_status", "quality_reasons", "blur_score"}
    if not isinstance(item, dict) or set(item) != fields:
        raise CaptureEvaluationError("Detection schema must omit landmarks and contain the capture quality fields")
    quality = item["quality_status"]
    reasons = item["quality_reasons"]
    if quality not in ("GOOD", "UNCERTAIN") or not isinstance(reasons, list) or any(
        not isinstance(reason, str) or not reason for reason in reasons
    ):
        raise CaptureEvaluationError("Detection quality metadata is invalid")
    blur = item["blur_score"]
    if blur is not None:
        blur = _number(blur, "blur_score")
        if blur < 0:
            raise CaptureEvaluationError("blur_score must be nonnegative")
    return FaceDetection(_bbox(item["bbox"], "detection.bbox"), _score(item["confidence"], "confidence"),
                         quality_status=quality, quality_reasons=tuple(reasons), blur_score=blur)


def _record(value, root, used_frames, used_images, previous_timestamp):
    if not isinstance(value, dict) or set(value) != _FIELDS or type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise CaptureEvaluationError("Unsupported capture schema; expected schema_version 1")
    _finite_json(value)
    frame_id = _integer(value["frame_id"], "frame_id")
    timestamp = _integer(value["timestamp_ms"], "timestamp_ms")
    if frame_id in used_frames or (previous_timestamp is not None and timestamp <= previous_timestamp):
        raise CaptureEvaluationError("Capture frame IDs must be unique and timestamps strictly increasing")
    image = value["image"]
    if (not isinstance(image, str) or not image or image in (".", "..") or "\x00" in image
            or "/" in image or "\\" in image or PureWindowsPath(image).drive
            or Path(image).name != image or Path(image).suffix != ".png" or image in used_images):
        raise CaptureEvaluationError("Capture image must be a unique PNG basename inside the capture directory")
    path = _no_symlinks(root / image)
    if not path.is_file() or path.resolve().parent != root:
        raise CaptureEvaluationError("Capture image is missing or is outside the capture directory")
    if not isinstance(value["test_case"], str) or value["test_case"] not in _CASES:
        raise CaptureEvaluationError("Invalid operator test_case label")
    for field in ("detections", "tracks", "identities", "liveness"):
        if not isinstance(value[field], list):
            raise CaptureEvaluationError(f"{field} must be a list")
    detections = [_detection(item) for item in value["detections"]]
    tracks = {}
    for item in value["tracks"]:
        key = _key(item, "track")
        if key in tracks or item.get("tracking_status") not in ("ACTIVE", "REACQUIRED", "OCCLUDED", "AMBIGUOUS"):
            raise CaptureEvaluationError("Track keys/statuses must be unambiguous")
        tracks[key] = (_bbox(item.get("bbox"), "track.bbox"), item["tracking_status"])
    for field in ("identities", "liveness"):
        keys = set()
        for item in value[field]:
            key = _key(item, field)
            if key not in tracks or key in keys:
                raise CaptureEvaluationError(f"{field} must have unique existing track keys")
            keys.add(key)
    selected = []
    for item in value["liveness"]:
        if "live_score" not in item:
            raise CaptureEvaluationError("Recorded liveness must contain live_score")
        if item["live_score"] is None:
            continue
        score = _score(item["live_score"], "recorded live_score")
        if item.get("passive_status") not in _STATUSES or item.get("status") not in _STATUSES:
            raise CaptureEvaluationError("Recorded passive/liveness status is invalid")
        key = _key(item, "liveness")
        box, status = tracks[key]
        candidates = [detection for detection in detections if detection.bbox == box]
        if status != "ACTIVE" or len(candidates) != 1:
            raise CaptureEvaluationError("Scored PAD requires one unique current detection for its active track")
        selected.append((key, candidates[0], item["passive_status"], score, item["status"]))
    if not selected:
        raise CaptureEvaluationError("Capture row contains no previously PAD-scored observation")
    used_frames.add(frame_id)
    used_images.add(image)
    return value, detections, selected


def _pad_result(result):
    if (not isinstance(result, PADResult) or result.status not in _STATUSES
            or not isinstance(result.reason, str) or not result.reason):
        raise CaptureEvaluationError("Reevaluated PAD result is invalid")
    if result.live_score is None:
        if result.status != "UNCERTAIN":
            raise CaptureEvaluationError("LIVE/SPOOF PAD results require a score")
    else:
        _score(result.live_score, "reevaluated live_score")
    return result


def evaluate_capture(directory, config, *, pad=None) -> dict:
    """Reevaluate selected full frames without rerunning identity or challenge.

    The API performs no writes. Missing/malformed input rejects the evaluation;
    recorded labels or past predictions never override the current PAD result.
    A copy of the original decoded pixels is supplied for each selected face.
    """
    if config.stage != 3 or config.pad is None:
        raise CaptureEvaluationError("Offline PAD evaluation requires a stage 3 PAD configuration")
    root = _no_symlinks(directory)
    if not root.is_dir():
        raise CaptureEvaluationError("Capture directory does not exist")
    root = root.resolve()
    source = _read_regular(root / "index.jsonl")
    try:
        lines = source.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise CaptureEvaluationError("Capture index must be UTF-8 JSONL") from exc
    rows = []
    used_frames, used_images = set(), set()
    timestamp = None
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line, object_pairs_hook=_object)
            row = _record(value, root, used_frames, used_images, timestamp)
        except (ValueError, TypeError, OSError) as exc:
            raise CaptureEvaluationError(f"Index line {line_number}: {exc}") from exc
        rows.append(row)
        timestamp = value["timestamp_ms"]
    if not rows:
        raise CaptureEvaluationError("Capture index has no PAD-scored frames")
    injected = pad is not None
    checker = pad if injected else PassivePAD(config.pad)
    recorded_counts = Counter({status: 0 for status in _STATUSES})
    new_counts = Counter({status: 0 for status in _STATUSES})
    case_images, case_predictions = Counter(), {}
    scores = []
    images = []
    for row, detections, selected in rows:
        path = root / row["image"]
        raw_image = _read_regular(path)
        if not raw_image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise CaptureEvaluationError("Capture image is not a PNG file")
        image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if (not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3
                or min(image.shape[:2]) < 1 or image.dtype != np.uint8):
            raise CaptureEvaluationError("Capture PNG must decode to nonempty uint8 BGR HxWx3")
        height, width = image.shape[:2]
        if any(d.bbox[2] > width or d.bbox[3] > height for d in detections):
            raise CaptureEvaluationError("Detection bbox is outside the captured image")
        predictions = []
        case = row["test_case"]
        case_images[case] += 1
        case_counts = case_predictions.setdefault(case, {status: 0 for status in _STATUSES})
        for key, detection, old_status, old_score, old_liveness in selected:
            result = _pad_result(checker.check(image.copy(), detection))
            recorded_counts[old_status] += 1
            new_counts[result.status] += 1
            case_counts[result.status] += 1
            if result.live_score is not None:
                scores.append(float(result.live_score))
            predictions.append({
                "track_id": key[0], "continuity_epoch": key[1],
                "recorded_passive_status": old_status, "recorded_live_score": old_score,
                "recorded_liveness_status": old_liveness,
                "reevaluated_passive_status": result.status,
                "reevaluated_live_score": result.live_score, "reason": result.reason,
            })
        images.append({"image": row["image"], "frame_id": row["frame_id"],
                       "timestamp_ms": row["timestamp_ms"], "test_case": case,
                       "image_sha256": hashlib.sha256(raw_image).hexdigest(), "predictions": predictions})
    return {
        "schema_version": 1, "kind": "private_passive_pad_capture_evaluation",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "source_index": "index.jsonl",
        "source_index_sha256": hashlib.sha256(source).hexdigest(),
        "pad_config": {key: str(value) if isinstance(value, Path) else value for key, value in asdict(config.pad).items()},
        "pad_backend": type(checker).__name__, "injected_pad": injected,
        "image_count": len(images), "prediction_count": sum(new_counts.values()),
        "case_image_counts": dict(case_images), "case_prediction_counts": case_predictions,
        "recorded_passive_status_counts": dict(recorded_counts),
        "reevaluated_passive_status_counts": dict(new_counts),
        "reevaluated_scored_count": len(scores),
        "reevaluated_live_score_range": {"min": min(scores), "max": max(scores)} if scores else None,
        "images": images, "auth_status": "LOCKED", "decision": "DENY", "commands_emitted": 0,
        "interpretation": _INTERPRETATION,
    }


def _write_private(path, report):
    path = _no_symlinks(path)
    # Serialize before creating an output: invalid data cannot leave partial JSON.
    payload = (json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(payload)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_directory", type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_LIVENESS_CONFIG)
    parser.add_argument("--output", type=Path, help="New private JSON report; existing files are never overwritten")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        output = args.output or args.capture_directory / f"evaluation-{uuid4().hex}.json"
        _no_symlinks(output)
        if output.exists():
            raise CaptureEvaluationError("Output already exists; refusing overwrite")
        report = evaluate_capture(args.capture_directory, config)
        _write_private(output, report)
        print(json.dumps({"output": str(output), "image_count": report["image_count"],
                          "prediction_count": report["prediction_count"],
                          "reevaluated_passive_status_counts": report["reevaluated_passive_status_counts"],
                          "interpretation": report["interpretation"]}, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Lỗi đánh giá PAD offline: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
