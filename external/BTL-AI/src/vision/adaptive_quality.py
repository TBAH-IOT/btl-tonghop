"""Optional current-image detection retries and PAD quality diagnostics.

No feature is enabled by default. Retrying YuNet at another resolution is an
experimental detector change, not evidence of lower false acceptance. Every PAD
call still receives the original BGR image and the unchanged PassivePAD cropper,
thresholds and preprocessing. No old frame, tracked box, padding or fabricated
context is used. A larger detector input cannot restore missing image detail.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import math
from numbers import Real
from types import SimpleNamespace

import cv2
import numpy as np

from src.config import AppConfig
from src.core.types import FaceDetection, PADResult
from src.vision.face_detector import FaceDetector, VisionError
from src.vision.passive_pad import PassivePAD


@dataclass(frozen=True)
class AdaptiveQualityConfig:
    multiscale_retry: bool = False
    retry_scales: tuple[float, ...] = (1.5, 2.0)
    merge_iou: float = .5
    max_retry_pixels: int = 8_000_000


def _finite(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise VisionError(f"{name} must be a finite number")
    try:
        value = float(value)
    except (OverflowError, ValueError) as exc:
        raise VisionError(f"{name} must be a finite number") from exc
    if not math.isfinite(value):
        raise VisionError(f"{name} must be a finite number")
    return value


def validate_quality_options(options):
    """Validate experimental detector settings without loading a model."""
    if not isinstance(options, AdaptiveQualityConfig) or type(options.multiscale_retry) is not bool:
        raise ValueError("options must be AdaptiveQualityConfig with a boolean retry switch")
    if (not isinstance(options.retry_scales, tuple) or not 1 <= len(options.retry_scales) <= 3
            or any(isinstance(scale, bool) or not isinstance(scale, Real) for scale in options.retry_scales)
            or len(set(options.retry_scales)) != len(options.retry_scales)):
        raise ValueError("retry_scales must contain one to three unique numeric scales")
    if any(not 1 < _finite(scale, "retry scale") <= 4 for scale in options.retry_scales):
        raise ValueError("Retry scales must be in (1,4]")
    if not .5 <= _finite(options.merge_iou, "merge_iou") <= 1:
        raise ValueError("merge_iou must be in [.5,1]")
    if type(options.max_retry_pixels) is not int or options.max_retry_pixels < 1:
        raise ValueError("max_retry_pixels must be a positive integer")
    return options


def _image(image):
    if (not isinstance(image, np.ndarray) or image.dtype != np.uint8 or image.ndim != 3
            or image.shape[2] != 3 or image.shape[0] < 1 or image.shape[1] < 1):
        raise VisionError("Adaptive quality requires a nonempty uint8 BGR HxWx3 image")
    return image.shape[1], image.shape[0]


def _detection(face, width, height):
    if not isinstance(face, FaceDetection) or not isinstance(face.bbox, (tuple, list)) or len(face.bbox) != 4:
        raise VisionError("Adaptive quality requires FaceDetection with xyxy bbox")
    box = tuple(_finite(value, "bbox") for value in face.bbox)
    if not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height):
        raise VisionError("Face box must be inside the current image")
    if not 0 <= _finite(face.confidence, "confidence") <= 1:
        raise VisionError("Face confidence must be in [0,1]")
    if face.quality_status not in ("GOOD", "UNCERTAIN"):
        raise VisionError("Invalid face quality status")
    if not isinstance(face.quality_reasons, (tuple, list)) or any(
            not isinstance(reason, str) or not reason for reason in face.quality_reasons):
        raise VisionError("Invalid face quality reasons")
    if face.blur_score is not None and _finite(face.blur_score, "blur_score") < 0:
        raise VisionError("Face blur_score must be nonnegative")
    if not isinstance(face.landmarks, (tuple, list)) or len(face.landmarks) not in (0, 5):
        raise VisionError("Face landmarks must be empty or contain five pairs")
    for point in face.landmarks:
        if not isinstance(point, (tuple, list)) or len(point) != 2:
            raise VisionError("Face landmarks must contain xy pairs")
        for value in point:
            _finite(value, "landmark")
    return box


def quality_guidance(reasons=(), *, insufficient_context=False, no_face=False):
    """Return display-safe advice, never a weaker gate or an acceptance decision."""
    if no_face:
        return ["DUA MOT MAT RO VAO GIUA KHUNG"]
    guidance = []
    if insufficient_context:
        guidance.append("LUI RA XA; GIU DAU O GIUA KHUNG")
    messages = {"SMALL_FACE": "DEN GAN HON; GIU TRON VUNG QUANH MAT",
                "BLUR": "GIU MAT YEN; TANG ANH SANG DEU",
                "LOW_CONFIDENCE": "NHIN THANG; TRANH LOA VA PHAN CHIEU",
                "FRAME_EDGE": "GIU TRON MAT O GIUA KHUNG"}
    for reason in reasons:
        if reason in messages and not (insufficient_context and reason == "SMALL_FACE"):
            guidance.append(messages[reason])
    return list(dict.fromkeys(guidance))


class AdaptiveQuality:
    """Source-agnostic FaceDetector/PassivePAD adapter with isolated ablations.

    ``detector`` and ``pad`` may inject the existing public detect/check contracts.
    Retried boxes/landmarks are projected to the original image; all four YuNet
    quality gates are remeasured there. Duplicates retain the first geometry,
    minimum confidence and the union of quality reasons, never the best PAD score.
    Every baseline face and every distinct retry face survives merging. Overlap
    ambiguity is retained as uncertain rather than hiding an extra person.

    diagnostics() returns a copy of metadata for the latest detect/current check;
    it never stores images, embeddings, PAD input tensors or prior observations.
    Calling detect() always clears the previous check, including on NO_FACE/error.
    """

    def __init__(self, config: AppConfig, *, options=AdaptiveQualityConfig(), detector=None, pad=None):
        if not isinstance(config, AppConfig) or config.face_detector is None or config.pad is None:
            raise ValueError("AdaptiveQuality needs AppConfig with face_detector and pad")
        validate_quality_options(options)
        self.config, self.options = config, options
        self.detector = detector if detector is not None else FaceDetector(config.face_detector)
        self.pad = pad if pad is not None else PassivePAD(config.pad)
        if not callable(getattr(self.detector, "detect", None)) or not callable(getattr(self.pad, "check", None)):
            raise ValueError("AdaptiveQuality needs detect/check implementations")
        self._cropper = SimpleNamespace(crop_scale=config.pad.crop_scale, min_crop_scale=config.pad.min_crop_scale)
        self._diagnostics = {"options": asdict(options), "detection": None, "check": None}

    def diagnostics(self):
        return deepcopy(self._diagnostics)

    def _describe(self, image, face):
        width, height = _image(image)
        box = _detection(face, width, height)
        x1, y1, x2, y2 = box
        fw, fh = x2 - x1, y2 - y1
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        requested = [cx - fw * self.config.pad.crop_scale / 2, cy - fh * self.config.pad.crop_scale / 2,
                     cx + fw * self.config.pad.crop_scale / 2, cy + fh * self.config.pad.crop_scale / 2]
        context = PassivePAD._context_box(self._cropper, box, width, height)
        effective = None if context is None else [context[0], context[1], context[2] + 1, context[3] + 1]
        return {"bbox_original": list(box), "confidence": float(face.confidence),
                "quality_status": face.quality_status, "quality_reasons": list(face.quality_reasons),
                "blur_score": None if face.blur_score is None else float(face.blur_score),
                "face_size_original": [fw, fh], "requested_crop_scale": self.config.pad.crop_scale,
                "minimum_crop_scale": self.config.pad.min_crop_scale,
                "requested_crop_xyxy": requested, "effective_crop_xyxy": effective,
                "effective_crop_scale": None if effective is None else
                    [(effective[2] - effective[0]) / fw, (effective[3] - effective[1]) / fh],
                "context_status": "AVAILABLE" if context is not None else "INSUFFICIENT_CONTEXT",
                "crop_coordinates": "original image; half-open xyxy; no padding/warping",
                "guidance": quality_guidance(face.quality_reasons, insufficient_context=context is None)}

    def _project(self, face, scale, image):
        width, height = _image(image)
        raw = tuple(float(value) / scale for value in face.bbox)
        box = (max(0., raw[0]), max(0., raw[1]), min(float(width), raw[2]), min(float(height), raw[3]))
        x1, y1, x2, y2 = box
        if x1 >= x2 or y1 >= y2:
            raise VisionError("Retry detection projects outside the original image")
        roi = image[math.floor(y1):math.ceil(y2), math.floor(x1):math.ceil(x2)]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if not math.isfinite(blur) or blur < 0:
            raise VisionError("Invalid sharpness measurement on the original image")
        reasons = []
        quality = self.config.face_detector
        if min(x2 - x1, y2 - y1) < quality.min_face_size:
            reasons.append("SMALL_FACE")
        if blur < quality.min_blur_variance:
            reasons.append("BLUR")
        if face.confidence < quality.min_quality_score:
            reasons.append("LOW_CONFIDENCE")
        if (raw[0] <= 0 or raw[1] <= 0 or raw[2] >= width or raw[3] >= height
                or "FRAME_EDGE" in face.quality_reasons):
            reasons.append("FRAME_EDGE")
        return FaceDetection(box, float(face.confidence),
                             tuple((float(x) / scale, float(y) / scale) for x, y in face.landmarks),
                             "UNCERTAIN" if reasons else "GOOD", tuple(reasons), blur)

    @staticmethod
    def _iou(first, second):
        intersection = max(0., min(first[2], second[2]) - max(first[0], second[0])) * max(
            0., min(first[3], second[3]) - max(first[1], second[1]))
        union = (first[2] - first[0]) * (first[3] - first[1]) + (second[2] - second[0]) * (second[3] - second[1]) - intersection
        return intersection / union

    def _merge_batch(self, results, candidates):
        # Never collapse two faces returned by the SAME detector invocation.
        # Only mutual one-to-one matches between different scales are duplicates.
        matches = [[index for index, face in enumerate(results)
                    if self._iou(face.bbox, candidate.bbox) >= self.options.merge_iou]
                   for candidate in candidates]
        claims = {index: sum(index in choices for choices in matches) for index in range(len(results))}
        for candidate, choices in zip(candidates, matches):
            if len(choices) == 1 and claims[choices[0]] == 1:
                index = choices[0]
                old = results[index]
                reasons = tuple(dict.fromkeys((*old.quality_reasons, *candidate.quality_reasons)))
                results[index] = replace(old, confidence=min(old.confidence, candidate.confidence),
                                         quality_status="UNCERTAIN" if reasons or old.quality_status != "GOOD"
                                         or candidate.quality_status != "GOOD" else "GOOD", quality_reasons=reasons)
            else:
                if choices:
                    candidate = replace(candidate, quality_status="UNCERTAIN", quality_reasons=tuple(
                        dict.fromkeys((*candidate.quality_reasons, "SCALE_ASSOCIATION_UNCERTAIN"))))
                    for index in choices:
                        old = results[index]
                        results[index] = replace(old, quality_status="UNCERTAIN", quality_reasons=tuple(
                            dict.fromkeys((*old.quality_reasons, "SCALE_ASSOCIATION_UNCERTAIN"))))
                results.append(candidate)

    def detect(self, image):
        # Clear previous metadata before validation/inference so failed/empty
        # frames cannot accidentally display stale quality or an old PAD crop.
        self._diagnostics = {"options": asdict(self.options), "detection": None, "check": None}
        width, height = _image(image)
        metadata = {"image_size": [width, height], "retry_trigger": None, "retries": [], "faces": []}
        self._diagnostics["detection"] = metadata
        try:
            baseline = self.detector.detect(image)
            if not isinstance(baseline, list):
                raise VisionError("Detector must return a list of current detections")
            for face in baseline:
                _detection(face, width, height)
            results = list(baseline)
            trigger = "NO_FACE" if not baseline else ("SMALL_FACE" if any("SMALL_FACE" in face.quality_reasons for face in baseline) else None)
            if self.options.multiscale_retry and trigger:
                metadata["retry_trigger"] = trigger
                for scale in self.options.retry_scales:
                    dimensions = (round(width * scale), round(height * scale))
                    run = {"scale": scale, "input_size": list(dimensions), "status": "SKIPPED_PIXEL_LIMIT", "faces": 0}
                    metadata["retries"].append(run)
                    if dimensions[0] * dimensions[1] > self.options.max_retry_pixels:
                        continue
                    resized = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
                    retry = self.detector.detect(resized)
                    if not isinstance(retry, list):
                        raise VisionError("Retry detector must return a list")
                    projected = []
                    for face in retry:
                        _detection(face, resized.shape[1], resized.shape[0])
                        projected.append(self._project(face, scale, image))
                    self._merge_batch(results, projected)
                    run.update(status="PROCESSED", faces=len(retry))
            metadata["faces"] = [self._describe(image, face) for face in results]
            metadata["guidance"] = quality_guidance(no_face=not results)
            return results
        except Exception as exc:
            metadata.update(faces=[], error=f"{type(exc).__name__}: {exc}")
            if isinstance(exc, VisionError):
                raise
            raise VisionError(f"Adaptive quality detection failed: {exc}") from exc

    def check(self, image, detection):
        self._diagnostics["check"] = None
        metadata = self._describe(image, detection)
        # A standalone caller cannot bypass a gate by labelling contradictory
        # metadata GOOD. Recheck original pixels, adding restrictions only.
        measured = self._project(detection, 1., image)
        reasons = tuple(dict.fromkeys((*detection.quality_reasons, *measured.quality_reasons)))
        reported_reasons = list(detection.quality_reasons)
        if reasons != tuple(detection.quality_reasons):
            detection = replace(detection, quality_status="UNCERTAIN", quality_reasons=reasons,
                                blur_score=measured.blur_score)
            metadata = self._describe(image, detection)
        metadata.update(reported_quality_reasons=reported_reasons, current_blur_score=measured.blur_score)
        self._diagnostics["check"] = metadata
        try:
            result = self.pad.check(image, detection)
            if not isinstance(result, PADResult) or result.status not in ("LIVE", "SPOOF", "UNCERTAIN"):
                raise VisionError("PAD returned an invalid result")
            if result.live_score is not None and not 0 <= _finite(result.live_score, "PAD score") <= 1:
                raise VisionError("PAD score must be in [0,1]")
            if not isinstance(result.reason, str) or not result.reason:
                raise VisionError("PAD reason must be a nonempty string")
            if result.live_score is not None:
                expected = "LIVE" if result.live_score >= self.config.pad.live_threshold else (
                    "SPOOF" if result.live_score <= self.config.pad.spoof_threshold else "UNCERTAIN")
                if result.status != expected:
                    raise VisionError("PAD result contradicts the unchanged thresholds")
            if result.status in ("LIVE", "SPOOF"):
                if (result.live_score is None or detection.quality_status != "GOOD" or detection.quality_reasons
                        or metadata["effective_crop_xyxy"] is None):
                    raise VisionError("Binary PAD result lacks current quality/context/score")
            metadata.update(pad_status=result.status, pad_reason=result.reason)
            return result
        except Exception as exc:
            metadata["error"] = f"{type(exc).__name__}: {exc}"
            if isinstance(exc, VisionError):
                raise
            raise VisionError(f"Adaptive quality PAD failed: {exc}") from exc
