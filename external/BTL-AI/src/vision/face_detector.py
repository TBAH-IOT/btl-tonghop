"""YuNet multi-face detection and image-quality flags, without identity claims."""

from __future__ import annotations

import hashlib
import importlib
import math
from numbers import Integral, Real
from pathlib import Path
import re
from typing import Any, Callable, TYPE_CHECKING

import numpy as np

from src.core.types import FaceDetection

if TYPE_CHECKING:
    from src.config import FaceDetectorConfig


class VisionError(RuntimeError):
    """A vision backend cannot provide trustworthy detections for this frame."""


class FaceDetector:
    """Use CPU YuNet to return every detected face, including uncertain ones.

    Model bytes must match the configured SHA256 before creating the inference
    engine. An injected factory accepts the same eight positional arguments as
    ``cv2.FaceDetectorYN.create``. Input and malformed output errors raise
    ``VisionError`` for the whole frame, preventing consumers using partial
    results from a failed inference.

    Boxes use clipped, half-open image coordinates. Landmarks remain the model's
    original finite coordinates, which can lie outside a partially visible
    face; clipping them would fabricate geometry. Quality flags describe only
    size, sharpness, confidence and frame edges. They do not establish identity,
    liveness, absence of occlusion, or authorization.
    """

    def __init__(
        self,
        config: FaceDetectorConfig,
        engine_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.config = config
        self._validate_config()
        self._verify_model()
        try:
            self._cv2 = importlib.import_module("cv2")
            factory = engine_factory if engine_factory is not None else self._cv2.FaceDetectorYN.create
            self._engine = factory(
                str(config.model_path),
                "",
                (320, 320),
                float(config.score_threshold),
                float(config.nms_threshold),
                int(config.top_k),
                self._cv2.dnn.DNN_BACKEND_OPENCV,
                self._cv2.dnn.DNN_TARGET_CPU,
            )
            if self._engine is None or not callable(getattr(self._engine, "detect", None)) or not callable(
                getattr(self._engine, "setInputSize", None)
            ):
                raise VisionError("Face detector factory returned an invalid inference engine")
        except Exception as exc:
            if isinstance(exc, VisionError):
                raise
            raise VisionError(f"Cannot initialize CPU YuNet face detector: {exc}") from exc

    def _validate_config(self) -> None:
        for name in ("score_threshold", "nms_threshold", "min_quality_score"):
            value = getattr(self.config, name)
            if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or not 0 <= value <= 1:
                raise VisionError(f"Face detector {name} must be a finite number in [0, 1]")
        for name in ("top_k", "min_face_size"):
            value = getattr(self.config, name)
            if isinstance(value, bool) or not isinstance(value, Integral) or value < 1:
                raise VisionError(f"Face detector {name} must be a positive integer")
        blur = self.config.min_blur_variance
        if isinstance(blur, bool) or not isinstance(blur, Real) or not math.isfinite(blur) or blur < 0:
            raise VisionError("Face detector min_blur_variance must be finite and nonnegative")
        if not isinstance(self.config.model_sha256, str) or re.fullmatch(r"[0-9a-fA-F]{64}", self.config.model_sha256) is None:
            raise VisionError("Face detector model_sha256 must contain exactly 64 hexadecimal characters")

    def _verify_model(self) -> None:
        try:
            path = Path(self.config.model_path)
            if not path.is_file():
                raise VisionError(f"Face detector model is missing or is not a file: {path}")
            checksum = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    checksum.update(chunk)
            if checksum.hexdigest() != self.config.model_sha256.lower():
                raise VisionError(f"Face detector model SHA256 mismatch: {path}")
        except (OSError, TypeError, ValueError) as exc:
            raise VisionError(f"Cannot verify face detector model: {exc}") from exc

    def detect(self, image: np.ndarray) -> list[FaceDetection]:
        if (
            not isinstance(image, np.ndarray)
            or image.ndim != 3
            or image.shape[0] <= 0
            or image.shape[1] <= 0
            or image.shape[2] != 3
            or image.dtype != np.uint8
        ):
            raise VisionError("Face detector requires a nonempty uint8 BGR HxWx3 image")
        height, width = image.shape[:2]
        try:
            self._engine.setInputSize((width, height))
            output = self._engine.detect(image)
            if not isinstance(output, tuple) or len(output) != 2:
                raise VisionError("Malformed YuNet output: expected (status, faces)")
            status, rows = output
            if isinstance(status, bool) or not isinstance(status, Integral) or status < 0:
                raise VisionError("Malformed YuNet output: invalid inference status")
            if rows is None:
                return []
            if (
                not isinstance(rows, np.ndarray)
                or rows.ndim != 2
                or rows.shape[1] != 15
                or not np.issubdtype(rows.dtype, np.number)
                or np.iscomplexobj(rows)
                or not np.isfinite(rows).all()
            ):
                raise VisionError("Malformed YuNet output: expected finite numeric Nx15 face rows")
            return [self._parse_face(row, image, width, height) for row in rows]
        except Exception as exc:
            if isinstance(exc, VisionError):
                raise
            raise VisionError(f"YuNet face inference failed: {exc}") from exc

    def _parse_face(self, row: np.ndarray, image: np.ndarray, width: int, height: int) -> FaceDetection:
        x, y, face_width, face_height = (float(value) for value in row[:4])
        confidence = float(row[14])
        if face_width <= 0 or face_height <= 0 or not 0 <= confidence <= 1:
            raise VisionError("Malformed YuNet face: box size must be positive and confidence in [0, 1]")
        right, bottom = x + face_width, y + face_height
        x1, y1 = max(0.0, min(float(width), x)), max(0.0, min(float(height), y))
        x2, y2 = max(0.0, min(float(width), right)), max(0.0, min(float(height), bottom))
        if x2 <= x1 or y2 <= y1:
            raise VisionError("Malformed YuNet face: bounding box lies outside the image")

        roi = image[math.floor(y1):math.ceil(y2), math.floor(x1):math.ceil(x2)]
        gray = self._cv2.cvtColor(roi, self._cv2.COLOR_BGR2GRAY)
        blur_score = float(self._cv2.Laplacian(gray, self._cv2.CV_64F).var())
        if not math.isfinite(blur_score) or blur_score < 0:
            raise VisionError("Invalid face sharpness measurement")
        reasons = []
        if min(x2 - x1, y2 - y1) < self.config.min_face_size:
            reasons.append("SMALL_FACE")
        if blur_score < self.config.min_blur_variance:
            reasons.append("BLUR")
        if confidence < self.config.min_quality_score:
            reasons.append("LOW_CONFIDENCE")
        if x <= 0 or y <= 0 or right >= width or bottom >= height:
            reasons.append("FRAME_EDGE")
        landmarks = tuple((float(row[index]), float(row[index + 1])) for index in range(4, 14, 2))
        return FaceDetection(
            bbox=(x1, y1, x2, y2),
            confidence=confidence,
            landmarks=landmarks,
            quality_status="UNCERTAIN" if reasons else "GOOD",
            quality_reasons=tuple(reasons),
            blur_score=blur_score,
        )
