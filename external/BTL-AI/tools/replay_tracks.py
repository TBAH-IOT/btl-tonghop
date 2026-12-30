"""Replay logged face observations through the tracker without images or a camera.

Usage: python -m tools.replay_tracks INPUT_JSONL --config config/faces.yaml
"""

import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import sys

from src.config import DEFAULT_FACE_CONFIG, TrackerConfig, load_config
from src.core.types import FaceDetection
from src.event_log import write_json
from src.vision.tracker import FaceTracker


_TRACKING_REASONS = frozenset({
    "TRACK_MISSING", "AMBIGUOUS_ASSOCIATION", "TRACK_RECOVERED", "REAUTH_REQUIRED",
})


class ReplayError(ValueError):
    """The log lacks observations needed for an unambiguous geometry replay."""


def _integer(value, name: str) -> int:
    if type(value) is not int or value < 0:
        raise ReplayError(f"{name} phải là số nguyên không âm")
    return value


def _number(value, name: str) -> float:
    if isinstance(value, bool) or type(value) not in (int, float):
        raise ReplayError(f"{name} phải là số hữu hạn")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise ReplayError(f"{name} phải là số hữu hạn") from exc
    if not math.isfinite(number):
        raise ReplayError(f"{name} phải là số hữu hạn")
    return number


def _observation(track: dict) -> FaceDetection:
    bbox = track.get("bbox")
    if not isinstance(bbox, list) or len(bbox) != 4:
        raise ReplayError("track.bbox phải có đủ bốn tọa độ xyxy")
    bbox = tuple(_number(value, "track.bbox") for value in bbox)
    width, height = bbox[2] - bbox[0], bbox[3] - bbox[1]
    if width <= 0 or height <= 0 or not math.isfinite(width * height):
        raise ReplayError("track.bbox phải có chiều rộng, chiều cao và diện tích hữu hạn dương")
    confidence = _number(track.get("confidence"), "track.confidence")
    if not 0 <= confidence <= 1:
        raise ReplayError("track.confidence phải nằm trong [0, 1]")
    reasons = track.get("quality_reasons")
    if not isinstance(reasons, list) or any(not isinstance(reason, str) or not reason for reason in reasons):
        raise ReplayError("track.quality_reasons phải là danh sách chuỗi không rỗng")
    image_reasons = tuple(reason for reason in reasons if reason not in _TRACKING_REASONS)
    return FaceDetection(
        bbox=bbox,
        confidence=confidence,
        quality_status="UNCERTAIN" if image_reasons else "GOOD",
        quality_reasons=image_reasons,
    )


def replay_log(path: Path, tracker_config: TrackerConfig) -> dict:
    """Replay visible logged detections and return aggregate counters only.

    Retained OCCLUDED boxes are excluded because they are not new detector
    observations. Original IDs and tracking uncertainty are never fed back into
    the tracker. Input geometry is used in memory and is absent from the report.
    """
    tracker = FaceTracker(tracker_config)
    frame_count = total_detections = max_observed_faces = reacquired_events = 0
    logged_ids = set()
    replay_ids = set()
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ReplayError(f"Dòng {line_number}: JSON không hợp lệ ({exc.msg})") from exc
            if not isinstance(record, dict):
                raise ReplayError(f"Dòng {line_number}: mỗi bản ghi phải là JSON object")
            if record.get("event") != "face_frame":
                continue
            try:
                timestamp_ms = _integer(record.get("timestamp_ms"), "timestamp_ms")
                detected_faces = _integer(record.get("detected_faces"), "detected_faces")
                tracks = record.get("tracks")
                if not isinstance(tracks, list):
                    raise ReplayError("tracks phải là danh sách")
                observations = []
                frame_ids = set()
                for track in tracks:
                    if not isinstance(track, dict):
                        raise ReplayError("mỗi track phải là JSON object")
                    status = track.get("tracking_status")
                    if not isinstance(status, str) or not status:
                        raise ReplayError("track.tracking_status phải là chuỗi không rỗng")
                    if status == "OCCLUDED":
                        continue
                    track_id = _integer(track.get("track_id"), "track.track_id")
                    if track_id in frame_ids:
                        raise ReplayError("track_id quan sát bị lặp trong cùng frame")
                    frame_ids.add(track_id)
                    observations.append(_observation(track))
                if len(observations) != detected_faces:
                    raise ReplayError("số track quan sát không khớp detected_faces")
                replay_tracks = tracker.update(observations, timestamp_ms)
            except ValueError as exc:
                raise ReplayError(f"Dòng {line_number}: {exc}") from exc
            logged_ids.update(frame_ids)
            for track in replay_tracks:
                if track.tracking_status != "OCCLUDED":
                    replay_ids.add(track.track_id)
                    reacquired_events += track.tracking_status == "REACQUIRED"
            frame_count += 1
            total_detections += detected_faces
            max_observed_faces = max(max_observed_faces, detected_faces)
    if not frame_count:
        raise ReplayError("Log không có bản ghi face_frame để replay")
    return {
        "is_replay": True,
        "source_log": Path(path).name,
        "face_frame_count": frame_count,
        "total_detections": total_detections,
        "logged_unique_visible_ids": sorted(logged_ids),
        "logged_unique_visible_id_count": len(logged_ids),
        "replay_unique_visible_ids": sorted(replay_ids),
        "replay_unique_visible_id_count": len(replay_ids),
        "reacquired_events": reacquired_events,
        "max_observed_faces": max_observed_faces,
        "tracker_config": asdict(tracker_config),
        "interpretation": (
            "Geometry replay only; no ground truth or detection/tracking accuracy measured. "
            "Track IDs do not establish identity, liveness or authorization."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_jsonl", type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_FACE_CONFIG)
    parser.add_argument("--output", type=Path, help="Write a new aggregate JSON report; refuses overwrite")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        if config.stage != 1 or config.tracker is None:
            raise ReplayError("Cần cấu hình stage: 1 có phần tracker")
        report = replay_log(args.input_jsonl, config.tracker)
        if args.output is not None:
            write_json(args.output, report)
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError) as exc:
        print(f"Lỗi replay: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
