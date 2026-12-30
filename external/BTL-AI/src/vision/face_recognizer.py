"""SFace embeddings and a private open-set gallery, without authorization state."""

from __future__ import annotations

import hashlib
import importlib
import json
import math
from numbers import Integral, Real
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Callable, TYPE_CHECKING

import numpy as np

from src.core.types import FaceDetection, RecognitionMatch
from .face_detector import VisionError

if TYPE_CHECKING:
    from src.config import RecognitionConfig


_DIMENSION = 128
_SCHEMA_VERSION = 1


def _model_digest(value: str) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        raise VisionError("Recognition model SHA256 must have 64 hexadecimal characters")
    return value.lower()


def _real_array(value: Any, name: str) -> np.ndarray:
    try:
        array = np.asarray(value)
        if not np.issubdtype(array.dtype, np.number) or np.iscomplexobj(array) or not np.isfinite(array).all():
            raise VisionError(f"{name} must contain finite real numbers")
        return array
    except (TypeError, ValueError, OverflowError) as exc:
        raise VisionError(f"{name} must contain finite real numbers") from exc


def _normalized_vector(value: Any) -> np.ndarray:
    array = _real_array(value, "Embedding")
    if array.shape != (_DIMENSION,):
        raise VisionError("Embedding must be a 128-vector")
    array = array.astype(np.float64)
    norm = float(np.linalg.norm(array))
    if not math.isfinite(norm) or norm <= 0:
        raise VisionError("Embedding must have a finite nonzero norm")
    return (array / norm).astype(np.float32)


def _normalized_templates(value: Any, maximum: int | None = None) -> np.ndarray:
    array = _real_array(value, "Templates")
    if array.ndim != 2 or array.shape[1] != _DIMENSION or array.shape[0] < 1:
        raise VisionError("Member templates must have shape (N, 128), N >= 1")
    if maximum is not None and array.shape[0] > maximum:
        raise VisionError("Member templates exceed max_templates_per_member")
    return np.stack([_normalized_vector(row) for row in array])


def _gallery_policy(model_sha256: str, allowed_member_ids, maximum: int) -> tuple[str, set[str]]:
    digest = _model_digest(model_sha256)
    if (
        not isinstance(allowed_member_ids, (tuple, list))
        or any(not isinstance(member_id, str) or not member_id.strip() for member_id in allowed_member_ids)
        or len(set(allowed_member_ids)) != len(allowed_member_ids)
    ):
        raise VisionError("Allowed member IDs must be distinct nonempty strings")
    if isinstance(maximum, bool) or not isinstance(maximum, Integral) or maximum < 1:
        raise VisionError("max_templates_per_member must be a positive integer")
    return digest, set(allowed_member_ids)


def _validated_gallery(templates: dict, allowed_ids: set[str] | None = None, maximum: int | None = None) -> dict[str, np.ndarray]:
    if not isinstance(templates, dict):
        raise VisionError("Gallery must be a dictionary of member template matrices")
    result = {}
    for member_id, matrix in templates.items():
        if not isinstance(member_id, str) or not member_id.strip():
            raise VisionError("Gallery member IDs must be nonempty strings")
        if allowed_ids is not None and member_id not in allowed_ids:
            raise VisionError("Gallery contains a member ID outside the configured allowlist")
        result[member_id] = _normalized_templates(matrix, maximum)
    return result


class SFaceEncoder:
    """Align a good-quality YuNet detection and encode it with CPU SFace.

    The optional factory accepts the same four positional arguments as
    ``cv2.FaceRecognizerSF.create``. No gallery data, camera, temporal state,
    liveness decision or authorization is owned by this encoder.
    """

    def __init__(self, config: RecognitionConfig, engine_factory: Callable[..., Any] | None = None):
        digest = _model_digest(config.model_sha256)
        try:
            path = Path(config.model_path)
            if not path.is_file():
                raise VisionError("SFace model is missing or is not a file")
            checksum = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    checksum.update(chunk)
            if checksum.hexdigest() != digest:
                raise VisionError("SFace model SHA256 mismatch")
            cv2 = importlib.import_module("cv2")
            factory = engine_factory if engine_factory is not None else cv2.FaceRecognizerSF.create
            self._engine = factory(str(path), "", cv2.dnn.DNN_BACKEND_OPENCV, cv2.dnn.DNN_TARGET_CPU)
            if self._engine is None or not callable(getattr(self._engine, "alignCrop", None)) or not callable(
                getattr(self._engine, "feature", None)
            ):
                raise VisionError("SFace factory returned an invalid engine")
        except Exception as exc:
            if isinstance(exc, VisionError):
                raise
            raise VisionError(f"Cannot initialize CPU SFace encoder: {exc}") from exc

    def encode(self, image: np.ndarray, detection: FaceDetection) -> np.ndarray:
        if (
            not isinstance(image, np.ndarray) or image.ndim != 3
            or image.shape[0] < 1 or image.shape[1] < 1 or image.shape[2] != 3 or image.dtype != np.uint8
        ):
            raise VisionError("SFace requires a nonempty uint8 BGR HxWx3 image")
        if (
            not isinstance(detection, FaceDetection)
            or not isinstance(detection.quality_status, str) or detection.quality_status != "GOOD"
            or not isinstance(detection.quality_reasons, (tuple, list)) or detection.quality_reasons
        ):
            raise VisionError("SFace requires a GOOD face detection without quality warnings")
        bbox = _real_array(detection.bbox, "Face box")
        points = _real_array(detection.landmarks, "Face landmarks")
        if bbox.shape != (4,) or points.shape != (5, 2):
            raise VisionError("SFace requires an xyxy box and exactly five 2D landmarks")
        height, width = image.shape[:2]
        x1, y1, x2, y2 = (float(value) for value in bbox)
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise VisionError("SFace face box must be nonempty and inside the frame")
        if np.any(points[:, 0] < 0) or np.any(points[:, 0] >= width) or np.any(points[:, 1] < 0) or np.any(points[:, 1] >= height):
            raise VisionError("SFace landmarks must lie inside the frame")
        confidence = _real_array(detection.confidence, "Face confidence")
        if confidence.shape != () or not 0 <= float(confidence) <= 1:
            raise VisionError("Face confidence must be in [0, 1]")
        row = np.asarray([x1, y1, x2 - x1, y2 - y1, *points.flatten(), float(confidence)], dtype=np.float32)
        try:
            aligned = self._engine.alignCrop(image, row)
            if (
                not isinstance(aligned, np.ndarray) or aligned.ndim != 3
                or aligned.shape[0] < 1 or aligned.shape[1] < 1 or aligned.shape[2] != 3 or aligned.dtype != np.uint8
            ):
                raise VisionError("SFace returned an invalid aligned image")
            feature = _real_array(self._engine.feature(aligned), "SFace feature")
            if feature.shape == (1, _DIMENSION):
                feature = feature[0]
            return _normalized_vector(feature)
        except Exception as exc:
            if isinstance(exc, VisionError):
                raise
            raise VisionError(f"SFace encoding failed: {exc}") from exc


def load_gallery(path, expected_model_sha256, allowed_member_ids, max_templates_per_member) -> dict[str, np.ndarray]:
    """Load only numeric NPZ templates for allowed members and this model version."""
    digest, allowed = _gallery_policy(expected_model_sha256, allowed_member_ids, max_templates_per_member)
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with np.load(path, allow_pickle=False) as archive:
            metadata_array = archive["metadata"]
            if metadata_array.shape != () or metadata_array.dtype.kind != "U":
                raise VisionError("Gallery metadata must be a Unicode JSON scalar")
            metadata = json.loads(metadata_array.item())
            if not isinstance(metadata, dict) or set(metadata) != {"schema_version", "model_sha256", "member_ids"}:
                raise VisionError("Gallery metadata schema is invalid")
            if type(metadata["schema_version"]) is not int or metadata["schema_version"] != _SCHEMA_VERSION:
                raise VisionError("Gallery schema version is unsupported")
            if metadata["model_sha256"] != digest:
                raise VisionError("Gallery model SHA256 is stale or mismatched")
            member_ids = metadata["member_ids"]
            if (
                not isinstance(member_ids, list) or any(not isinstance(member_id, str) for member_id in member_ids)
                or len(set(member_ids)) != len(member_ids)
            ):
                raise VisionError("Gallery member metadata is invalid")
            expected_keys = {"metadata", *(f"templates_{index}" for index in range(len(member_ids)))}
            if set(archive.files) != expected_keys or len(archive.files) != len(expected_keys):
                raise VisionError("Gallery archive entries do not match its metadata")
            templates = {member_id: archive[f"templates_{index}"] for index, member_id in enumerate(member_ids)}
            return _validated_gallery(templates, allowed, max_templates_per_member)
    except Exception as exc:
        if isinstance(exc, VisionError):
            raise
        raise VisionError("Cannot safely load gallery; file is corrupt or contains unsupported data") from exc


def save_gallery(path, templates, model_sha256, allowed_member_ids, max_templates_per_member, overwrite=False) -> None:
    """Atomically publish a private NPZ gallery; existing data needs explicit overwrite.

    The containing directory is made private (0700), and the new archive is 0600.
    A same-directory hard link publishes a new file without an overwrite race;
    explicit overwrite uses atomic replace. No object arrays or pickle are saved.
    """
    digest, allowed = _gallery_policy(model_sha256, allowed_member_ids, max_templates_per_member)
    validated = _validated_gallery(templates, allowed, max_templates_per_member)
    if type(overwrite) is not bool:
        raise VisionError("overwrite must be an explicit boolean")
    path = Path(path)
    member_ids = sorted(validated)
    payload = {
        "metadata": np.asarray(json.dumps({
            "schema_version": _SCHEMA_VERSION, "model_sha256": digest, "member_ids": member_ids,
        }, ensure_ascii=False)),
        **{f"templates_{index}": validated[member_id] for index, member_id in enumerate(member_ids)},
    }
    temporary = None
    try:
        if not overwrite and path.exists():
            raise VisionError("Gallery already exists; explicit overwrite=True is required")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, prefix=f".{path.name}.", suffix=".part", delete=False) as stream:
            temporary = Path(stream.name)
            os.fchmod(stream.fileno(), 0o600)
            np.savez(stream, **payload)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    except Exception as exc:
        if isinstance(exc, VisionError):
            raise
        raise VisionError("Cannot save private gallery; existing output is never overwritten implicitly") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def match_embedding(vector, gallery, threshold, margin) -> RecognitionMatch:
    """Open-set cosine match using the mean of up to three best templates/member.

    Acceptance needs both threshold+margin and a lead of margin over another
    enrolled member. Ties are UNKNOWN even with zero margin. These scores are
    similarities, not calibrated probabilities or a proof of liveness.
    """
    query = _normalized_vector(vector)
    for name, value in (("threshold", threshold), ("margin", margin)):
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or not 0 <= value <= 1:
            raise VisionError(f"Recognition {name} must be finite and in [0, 1]")
    templates = _validated_gallery(gallery)
    if not templates:
        return RecognitionMatch()
    scores = []
    for member_id, matrix in templates.items():
        similarities = np.clip(matrix.astype(np.float64) @ query.astype(np.float64), -1, 1)
        score = float(np.sort(similarities)[-min(3, len(similarities)):].mean())
        scores.append((score, member_id))
    scores.sort(key=lambda item: (-item[0], item[1]))
    best_score, best_member = scores[0]
    if best_score < threshold + margin:
        return RecognitionMatch(identity="UNKNOWN", score=best_score, reason="BELOW_THRESHOLD")
    if len(scores) > 1 and (best_score <= scores[1][0] or best_score - scores[1][0] < margin):
        return RecognitionMatch(identity="UNKNOWN", score=best_score, reason="INSUFFICIENT_MARGIN")
    return RecognitionMatch(identity=best_member, score=best_score, reason="MATCHED")
