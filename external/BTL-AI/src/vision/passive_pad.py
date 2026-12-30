"""CPU MiniFASNet passive PAD evidence; this module does not grant permission.

Input contract follows MiniVision's CropImage/to_tensor and the pinned ONNX
export: scale the face context, resize to 80x80, keep BGR pixels in [0,255],
and use float32 NCHW. The network returns three logits; class 1 is the live
class. LIVE below means the configured passive score threshold was met, not
proof against presentation attacks or completion of an active challenge.
"""

from __future__ import annotations

import hashlib
import importlib
import math
from numbers import Real
from pathlib import Path
import re
from typing import Any, Callable, TYPE_CHECKING

import numpy as np

from src.core.types import FaceDetection, PADResult
from .face_detector import VisionError

if TYPE_CHECKING:
    from src.config import PADConfig


def _finite(value, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise VisionError(f"PAD {name} must be a finite number")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise VisionError(f"PAD {name} must be a finite number") from exc
    if not math.isfinite(result):
        raise VisionError(f"PAD {name} must be a finite number")
    return result


class PassivePAD:
    """Evaluate a good-quality face using a verified CPU ONNX network.

    ``engine_factory(model_path: str)`` may replace ``cv2.dnn.readNetFromONNX``
    in tests. Its result supports setPreferableBackend, setPreferableTarget,
    setInput and forward. Inference and malformed data raise VisionError;
    insufficient image quality/context returns UNCERTAIN without inference.

    Context is shifted at image edges as in the original MiniVision cropper,
    rather than silently shrinking it. If the effective context is too small
    or cannot fully contain the detected face, no score is produced.
    """

    def __init__(self, config: PADConfig, engine_factory: Callable[[str], Any] | None = None):
        self.crop_scale = _finite(config.crop_scale, "crop_scale")
        self.min_crop_scale = _finite(config.min_crop_scale, "min_crop_scale")
        self.live_threshold = _finite(config.live_threshold, "live_threshold")
        self.spoof_threshold = _finite(config.spoof_threshold, "spoof_threshold")
        if not 1 < self.min_crop_scale <= self.crop_scale:
            raise VisionError("PAD crop scales must satisfy 1 < min_crop_scale <= crop_scale")
        if not 0 <= self.spoof_threshold < self.live_threshold <= 1:
            raise VisionError("PAD thresholds must satisfy 0 <= spoof_threshold < live_threshold <= 1")
        if not isinstance(config.model_sha256, str) or re.fullmatch(r"[0-9a-fA-F]{64}", config.model_sha256) is None:
            raise VisionError("PAD model SHA256 must have 64 hexadecimal characters")
        try:
            path = Path(config.model_path)
            if not path.is_file():
                raise VisionError("PAD model is missing or is not a file")
            checksum = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    checksum.update(chunk)
            if checksum.hexdigest() != config.model_sha256.lower():
                raise VisionError("PAD model SHA256 mismatch")
            self._cv2 = importlib.import_module("cv2")
            factory = engine_factory if engine_factory is not None else self._cv2.dnn.readNetFromONNX
            self._net = factory(str(path))
            if self._net is None or any(not callable(getattr(self._net, name, None)) for name in (
                "setPreferableBackend", "setPreferableTarget", "setInput", "forward",
            )):
                raise VisionError("PAD factory returned an invalid inference network")
            self._net.setPreferableBackend(self._cv2.dnn.DNN_BACKEND_OPENCV)
            self._net.setPreferableTarget(self._cv2.dnn.DNN_TARGET_CPU)
        except Exception as exc:
            if isinstance(exc, VisionError):
                raise
            raise VisionError(f"Cannot initialize CPU passive PAD: {exc}") from exc

    def check(self, image: np.ndarray, detection: FaceDetection) -> PADResult:
        if (
            not isinstance(image, np.ndarray) or image.ndim != 3
            or image.shape[0] < 1 or image.shape[1] < 1 or image.shape[2] != 3 or image.dtype != np.uint8
        ):
            raise VisionError("PAD requires a nonempty uint8 BGR HxWx3 image")
        if not isinstance(detection, FaceDetection):
            raise VisionError("PAD requires a FaceDetection")
        if not isinstance(detection.quality_status, str) or detection.quality_status not in ("GOOD", "UNCERTAIN"):
            raise VisionError("PAD face quality status is invalid")
        if not isinstance(detection.quality_reasons, (tuple, list)) or any(
            not isinstance(reason, str) or not reason for reason in detection.quality_reasons
        ):
            raise VisionError("PAD face quality reasons are invalid")
        if detection.quality_status != "GOOD" or detection.quality_reasons:
            return PADResult(status="UNCERTAIN", reason="LOW_QUALITY")
        if not isinstance(detection.bbox, (tuple, list)) or len(detection.bbox) != 4:
            raise VisionError("PAD face box must contain four xyxy coordinates")
        bbox = tuple(_finite(value, "bbox coordinate") for value in detection.bbox)
        height, width = image.shape[:2]
        x1, y1, x2, y2 = bbox
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise VisionError("PAD face box must be nonempty and inside the frame")
        confidence = _finite(detection.confidence, "face confidence")
        if not 0 <= confidence <= 1:
            raise VisionError("PAD face confidence must be in [0, 1]")
        context = self._context_box(bbox, width, height)
        if context is None:
            return PADResult(status="UNCERTAIN", reason="INSUFFICIENT_CONTEXT")
        left, top, right, bottom = context
        try:
            crop = image[top:bottom + 1, left:right + 1]
            resized = self._cv2.resize(crop, (80, 80), interpolation=self._cv2.INTER_LINEAR)
            blob = np.ascontiguousarray(resized.transpose((2, 0, 1))[None], dtype=np.float32)
            self._net.setInput(blob)
            logits = self._net.forward()
            if (
                not isinstance(logits, np.ndarray) or logits.shape != (1, 3)
                or not np.issubdtype(logits.dtype, np.number) or np.iscomplexobj(logits)
                or not np.isfinite(logits).all()
            ):
                raise VisionError("PAD output must be finite real logits with shape (1, 3)")
            logits = logits.astype(np.float64)
            with np.errstate(over="ignore", invalid="raise"):
                exponentials = np.exp(logits - logits.max(axis=1, keepdims=True))
                probabilities = exponentials / exponentials.sum(axis=1, keepdims=True)
            if not np.isfinite(probabilities).all():
                raise VisionError("PAD produced invalid softmax probabilities")
            live_score = float(probabilities[0, 1])
            if live_score >= self.live_threshold:
                return PADResult(status="LIVE", live_score=live_score, reason="LIVE_THRESHOLD_MET")
            if live_score <= self.spoof_threshold:
                return PADResult(status="SPOOF", live_score=live_score, reason="SPOOF_THRESHOLD_MET")
            return PADResult(status="UNCERTAIN", live_score=live_score, reason="INCONCLUSIVE_SCORE")
        except Exception as exc:
            if isinstance(exc, VisionError):
                raise
            raise VisionError(f"Passive PAD inference failed: {exc}") from exc

    def _context_box(self, bbox: tuple[float, ...], width: int, height: int) -> tuple[int, int, int, int] | None:
        x1, y1, x2, y2 = bbox
        face_width, face_height = x2 - x1, y2 - y1
        scale = min((height - 1) / face_height, (width - 1) / face_width, self.crop_scale)
        if scale < self.min_crop_scale:
            return None
        center_x, center_y = (x1 + x2) / 2, (y1 + y2) / 2
        left, top = center_x - face_width * scale / 2, center_y - face_height * scale / 2
        right, bottom = center_x + face_width * scale / 2, center_y + face_height * scale / 2
        if left < 0:
            right -= left
            left = 0
        if top < 0:
            bottom -= top
            top = 0
        if right > width - 1:
            left -= right - width + 1
            right = width - 1
        if bottom > height - 1:
            top -= bottom - height + 1
            bottom = height - 1
        left, top, right, bottom = int(left), int(top), int(right), int(bottom)
        # Bounds are inclusive as in upstream CropImage. Account for integer
        # quantization when checking the effective crop and full-face coverage.
        if (
            left < 0 or top < 0 or right >= width or bottom >= height or left >= right or top >= bottom
            or left > x1 or top > y1 or right + 1 < x2 or bottom + 1 < y2
            or min((right - left + 1) / face_width, (bottom - top + 1) / face_height) < self.min_crop_scale
        ):
            return None
        return left, top, right, bottom
