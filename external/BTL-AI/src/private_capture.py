"""Explicit, bounded private PNG diagnostics; never enabled by importing this module."""

from dataclasses import asdict
import importlib
import json
import math
from numbers import Integral, Real
import os
from pathlib import Path
import tempfile

import numpy as np

from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, TrackIdentity, TrackLiveness


class PrivateCaptureError(RuntimeError):
    """Private diagnostic recording cannot continue safely."""


def _integer(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or value < 0:
        raise PrivateCaptureError(f"{name} must be a nonnegative integer")
    return int(value)


def _number(value, name: str, minimum: float, maximum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise PrivateCaptureError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (ValueError, OverflowError) as exc:
        raise PrivateCaptureError(f"{name} must be a finite number") from exc
    if not math.isfinite(result) or result < minimum or maximum is not None and result > maximum:
        raise PrivateCaptureError(f"{name} is outside its finite range")
    return result


def _text(value, name: str, *, empty=False) -> str:
    if not isinstance(value, str) or not empty and not value.strip():
        raise PrivateCaptureError(f"{name} must be a string" + ("" if empty else " with content"))
    return value


def _bbox(value) -> list[float]:
    if not isinstance(value, (tuple, list)) or len(value) != 4:
        raise PrivateCaptureError("bbox must have four finite xyxy coordinates")
    result = [_number(coordinate, "bbox coordinate", -float("inf")) for coordinate in value]
    width, height = result[2] - result[0], result[3] - result[1]
    if width <= 0 or height <= 0 or not math.isfinite(width * height) or width * height <= 0:
        raise PrivateCaptureError("bbox must have finite positive width, height and area")
    return result


def _identity(value: TrackIdentity) -> dict:
    if type(value) is not TrackIdentity:
        raise PrivateCaptureError("identities must contain typed TrackIdentity values")
    result = asdict(value)
    for name in ("track_id", "continuity_epoch", "stable_frames"):
        result[name] = _integer(result[name], f"identity.{name}")
    for name in ("identity", "reason"):
        result[name] = _text(result[name], f"identity.{name}")
    if result["score"] is not None:
        result["score"] = _number(result["score"], "identity.score", -1, 1)
    return result


def _liveness(value: TrackLiveness) -> dict:
    if type(value) is not TrackLiveness:
        raise PrivateCaptureError("liveness must contain typed TrackLiveness values")
    result = asdict(value)
    for name in ("track_id", "continuity_epoch", "step_index", "total_steps"):
        result[name] = _integer(result[name], f"liveness.{name}")
    for name in ("status", "passive_status", "challenge_status", "reason"):
        result[name] = _text(result[name], f"liveness.{name}")
    result["prompt"] = _text(result["prompt"], "liveness.prompt", empty=True)
    if result["live_score"] is not None:
        result["live_score"] = _number(result["live_score"], "liveness.live_score", 0, 1)
    if result["valid_until_ms"] is not None:
        result["valid_until_ms"] = _integer(result["valid_until_ms"], "liveness.valid_until_ms")
    return result


class PrivateFrameCapture:
    """Record at most 60 original full BGR frames, at least 500ms apart.

    Any finite PAD score makes a frame eligible regardless of score, outcome,
    identity or test_case. Sampling limits use monotonic Frame.timestamp_ms.
    PNGs contain the original image before any overlay or mirroring; JSONL has
    bounded geometry/scalar state, no landmarks, pixels or embeddings.

    The directory must be new. It is 0700 and each PNG/index is 0600. A custom
    writer follows cv2.imwrite(path_string, image_array) -> bool and must create
    a nonempty PNG at the supplied temporary path. OpenCV is otherwise lazy.
    Errors close the recorder and propagate as PrivateCaptureError.
    """

    def __init__(self, directory: Path, *, test_case: str, max_frames: int = 60,
                 min_interval_ms: int = 500, writer=None):
        self.directory = Path(directory)
        self.test_case = _text(test_case, "test_case")
        self.max_frames = _integer(max_frames, "max_frames")
        self.min_interval_ms = _integer(min_interval_ms, "min_interval_ms")
        if not 1 <= self.max_frames <= 60 or self.min_interval_ms < 500:
            raise PrivateCaptureError("Private capture requires 1..60 frames and an interval >= 500ms")
        if writer is not None and not callable(writer):
            raise PrivateCaptureError("writer must be callable")
        self._writer = writer
        self._closed = False
        self._index = None
        self._frames_saved = 0
        self._last_frame_id = None
        self._last_timestamp_ms = None
        self._last_saved_ms = None
        self.index_path = self.directory / "index.jsonl"
        created = False
        try:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=False)
            created = True
            os.chmod(self.directory, 0o700)
            descriptor = os.open(self.index_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.fchmod(descriptor, 0o600)
                self._index = os.fdopen(descriptor, "w", encoding="utf-8")
            except BaseException:
                os.close(descriptor)
                raise
        except Exception as exc:
            self._closed = True
            if created:
                self.index_path.unlink(missing_ok=True)
                self.directory.rmdir()
            raise PrivateCaptureError("Cannot create a new private capture directory/index") from exc

    def _metadata(self, analysis: FaceAnalysis, width: int, height: int) -> dict:
        if not isinstance(analysis, FaceAnalysis):
            raise PrivateCaptureError("analysis must be a FaceAnalysis")
        detections = []
        for detection in analysis.detections:
            if not isinstance(detection, FaceDetection):
                raise PrivateCaptureError("detections must contain FaceDetection values")
            if detection.quality_status not in ("GOOD", "UNCERTAIN"):
                raise PrivateCaptureError("detection quality status is invalid")
            reasons = detection.quality_reasons
            if not isinstance(reasons, (tuple, list)):
                raise PrivateCaptureError("detection quality reasons must be a sequence")
            box = _bbox(detection.bbox)
            if not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height):
                raise PrivateCaptureError("Detection bbox must lie inside the captured frame")
            detections.append({
                "bbox": box,
                "confidence": _number(detection.confidence, "detection.confidence", 0, 1),
                "quality_status": detection.quality_status,
                "quality_reasons": [_text(reason, "quality reason") for reason in reasons],
                "blur_score": None if detection.blur_score is None else _number(detection.blur_score, "blur_score", 0),
            })
        tracks = []
        keys = set()
        for track in analysis.tracks:
            if not isinstance(track, FaceTrack):
                raise PrivateCaptureError("tracks must contain FaceTrack values")
            key = (_integer(track.track_id, "track_id"), _integer(track.continuity_epoch, "continuity_epoch"))
            if key in keys:
                raise PrivateCaptureError("track keys must be unique in each frame")
            keys.add(key)
            tracks.append({"track_id": key[0], "continuity_epoch": key[1], "bbox": _bbox(track.bbox),
                           "tracking_status": _text(track.tracking_status, "tracking_status")})
        identities = [_identity(item) for item in analysis.identities]
        liveness = [_liveness(item) for item in analysis.liveness]
        for name, records in (("identities", identities), ("liveness", liveness)):
            state_keys = [(record["track_id"], record["continuity_epoch"]) for record in records]
            if len(set(state_keys)) != len(state_keys) or any(key not in keys for key in state_keys):
                raise PrivateCaptureError(f"{name} must map uniquely to tracks in this frame")
        return {"detections": detections, "tracks": tracks, "identities": identities, "liveness": liveness}

    def consider(self, frame: Frame, analysis: FaceAnalysis) -> bool:
        if self._closed:
            raise PrivateCaptureError("Private capture is closed")
        temporary = destination = None
        published = False
        offset = None
        try:
            if not isinstance(frame, Frame):
                raise PrivateCaptureError("frame must be a Frame")
            frame_id = _integer(frame.frame_id, "frame_id")
            if self._last_frame_id is not None and frame_id <= self._last_frame_id:
                raise PrivateCaptureError("Private capture frame IDs must strictly increase")
            timestamp_ms = _integer(frame.timestamp_ms, "timestamp_ms")
            if self._last_timestamp_ms is not None and timestamp_ms < self._last_timestamp_ms:
                raise PrivateCaptureError("Private capture timestamps must not move backwards")
            image = frame.image
            if (
                not isinstance(image, np.ndarray) or image.ndim != 3 or image.dtype != np.uint8
                or image.shape[0] < 1 or image.shape[1] < 1 or image.shape[2] != 3
            ):
                raise PrivateCaptureError("Private capture requires a nonempty uint8 BGR HxWx3 frame")
            metadata = self._metadata(analysis, image.shape[1], image.shape[0])
            self._last_frame_id = frame_id
            self._last_timestamp_ms = timestamp_ms
            if (
                self._frames_saved >= self.max_frames
                or not any(item["live_score"] is not None for item in metadata["liveness"])
                or self._last_saved_ms is not None and timestamp_ms - self._last_saved_ms < self.min_interval_ms
            ):
                return False
            filename = f"frame-{self._frames_saved:06d}.png"
            record = {"schema_version": 1, "image": filename, "frame_id": frame_id,
                      "timestamp_ms": timestamp_ms, "test_case": self.test_case, **metadata}
            line = json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n"
            offset = self._index.tell()
            with tempfile.NamedTemporaryFile(dir=self.directory, prefix=f".{filename}.", suffix=".part.png", delete=False) as output:
                temporary = Path(output.name)
                os.fchmod(output.fileno(), 0o600)
            writer = self._writer
            if writer is None:
                writer = importlib.import_module("cv2").imwrite
                self._writer = writer
            if writer(str(temporary), image.copy()) is not True:
                raise PrivateCaptureError("Private PNG writer reported failure")
            if temporary.is_symlink() or not temporary.is_file() or temporary.stat().st_size == 0:
                raise PrivateCaptureError("Private PNG writer produced no regular image file")
            os.chmod(temporary, 0o600)
            with temporary.open("rb") as output:
                os.fsync(output.fileno())
            destination = self.directory / filename
            os.link(temporary, destination)
            published = True
            self._index.write(line)
            self._index.flush()
            os.fsync(self._index.fileno())
            self._frames_saved += 1
            self._last_saved_ms = timestamp_ms
            return True
        except BaseException as exc:
            if published:
                try:
                    destination.unlink(missing_ok=True)
                except OSError:
                    pass  # Still close the recorder if the filesystem also rejects cleanup.
            if offset is not None:
                try:
                    self._index.seek(offset)
                    self._index.truncate()
                    self._index.flush()
                except Exception:
                    pass  # Recording is closed below; do not continue a partial index.
            try:
                self.close()
            except PrivateCaptureError:
                pass
            if not isinstance(exc, Exception) or isinstance(exc, PrivateCaptureError):
                raise
            raise PrivateCaptureError("Private diagnostic recording failed") from exc
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError as exc:
                    try:
                        self.close()
                    except PrivateCaptureError:
                        pass
                    raise PrivateCaptureError("Cannot remove private capture temporary image") from exc

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            if self._index is not None:
                try:
                    self._index.close()
                except Exception as exc:
                    raise PrivateCaptureError("Cannot close private capture index") from exc

    def info(self) -> dict:
        """Describe the enabled session recorder, including after it is closed."""
        return {
            "enabled": True, "frames_saved": self._frames_saved, "directory": str(self.directory),
            "selection": "Any finite PAD score; independent of score, outcome, identity and test_case",
            "max_frames": self.max_frames, "min_interval_ms": self.min_interval_ms,
            "index_path": str(self.index_path),
        }
