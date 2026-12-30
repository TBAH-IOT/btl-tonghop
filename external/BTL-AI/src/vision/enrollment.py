"""Collect diverse local face templates; enrollment does not prove liveness.

The operator must put the designated member alone in front of the webcam. The
first accepted embedding is an anchor against mixing subjects within a session,
not evidence that this initial person is an authorized member. LEFT/RIGHT refer
to nose displacement in the original image, not calibrated head-pose angles.
"""

import math
from numbers import Integral, Real

import numpy as np

from src.config import EnrollmentConfig
from src.core.types import FaceDetection
from src.vision.face_detector import VisionError


class EnrollmentCollector:
    POSES = ("LEFT", "CENTER", "RIGHT")

    def __init__(self, config: EnrollmentConfig, encoder):
        if not isinstance(config, EnrollmentConfig):
            raise ValueError("config must be EnrollmentConfig")
        for name, minimum in (("samples_per_pose", 1), ("sample_interval_ms", 0)):
            value = getattr(config, name)
            if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        for name in ("duplicate_cosine_threshold", "min_subject_similarity", "yaw_threshold", "timeout_seconds"):
            value = getattr(config, name)
            if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        if not -1 <= config.min_subject_similarity <= 1:
            raise ValueError("min_subject_similarity must be in [-1, 1]")
        if not -1 < config.duplicate_cosine_threshold <= 1:
            raise ValueError("duplicate_cosine_threshold must be in (-1, 1]")
        if config.yaw_threshold <= 0 or config.timeout_seconds <= 0:
            raise ValueError("yaw_threshold and timeout_seconds must be positive")
        if not callable(getattr(encoder, "encode", None)):
            raise ValueError("encoder must provide encode(image, detection)")
        self.config = config
        self.encoder = encoder
        self.samples: list[np.ndarray] = []
        self.pose_counts = {pose: 0 for pose in self.POSES}
        self._anchor: np.ndarray | None = None
        self._last_timestamp_ms: int | None = None
        self._last_accepted_ms: int | None = None
        self._aborted = False
        self.message = self._progress("Only the designated member in view; turn slightly to each side")

    @property
    def complete(self) -> bool:
        return all(count >= self.config.samples_per_pose for count in self.pose_counts.values())

    def _progress(self, text: str) -> str:
        counts = " | ".join(f"{pose} {self.pose_counts[pose]}/{self.config.samples_per_pose}" for pose in self.POSES)
        return f"{counts} | {text}"

    def _pose(self, detection: FaceDetection) -> str | None:
        try:
            points = np.asarray(detection.landmarks)
            if (points.shape != (5, 2) or not np.issubdtype(points.dtype, np.number)
                    or np.iscomplexobj(points) or not np.isfinite(points).all()):
                return None
            points = points.astype(np.float64)
        except (TypeError, ValueError, OverflowError):
            return None
        eye_distance = abs(float(points[1, 0] - points[0, 0]))
        if eye_distance <= 1e-6:
            return None
        offset = (float(points[2, 0]) - float((points[0, 0] + points[1, 0]) / 2)) / eye_distance
        if not math.isfinite(offset):
            return None
        if offset < -self.config.yaw_threshold:
            return "LEFT"
        if offset > self.config.yaw_threshold:
            return "RIGHT"
        return "CENTER"

    @staticmethod
    def _vector(value) -> np.ndarray:
        try:
            vector = np.asarray(value)
            if (vector.shape != (128,) or not np.issubdtype(vector.dtype, np.number)
                    or np.iscomplexobj(vector) or not np.isfinite(vector).all()):
                raise VisionError("Enrollment embedding must be a finite real 128-vector")
            vector = vector.astype(np.float64)
        except (TypeError, ValueError, OverflowError) as exc:
            raise VisionError("Enrollment encoder returned an invalid embedding") from exc
        norm = float(np.linalg.norm(vector))
        if not math.isfinite(norm) or norm <= 0:
            raise VisionError("Enrollment embedding must have a nonzero finite norm")
        result = np.array(vector / norm, dtype=np.float32, copy=True)
        result.setflags(write=False)
        return result

    @staticmethod
    def _cosine(left: np.ndarray, right: np.ndarray) -> float:
        a, b = left.astype(np.float64), right.astype(np.float64)
        return float(np.clip(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)), -1, 1))

    def consider(self, image, detections: list[FaceDetection], timestamp_ms: int) -> bool:
        if (isinstance(timestamp_ms, bool) or not isinstance(timestamp_ms, Integral)
                or timestamp_ms < 0):
            raise ValueError("timestamp_ms must be a nonnegative integer")
        timestamp_ms = int(timestamp_ms)
        if self._last_timestamp_ms is not None and timestamp_ms < self._last_timestamp_ms:
            raise ValueError("Enrollment timestamp must not move backwards")
        if not isinstance(detections, list) or any(not isinstance(face, FaceDetection) for face in detections):
            raise ValueError("detections must be a list of FaceDetection values")
        if self._aborted:
            raise VisionError("Enrollment was aborted; restart with the designated member alone")
        self._last_timestamp_ms = timestamp_ms
        if self.complete:
            self.message = self._progress("Complete; no liveness or control permission granted")
            return False
        if len(detections) != 1:
            self.message = self._progress("Show exactly one face" if detections else "No face; look at the camera")
            return False
        detection = detections[0]
        if detection.quality_status != "GOOD":
            self.message = self._progress("Improve sharpness, light and face position")
            return False
        pose = self._pose(detection)
        if pose is None:
            self.message = self._progress("Face landmarks unavailable; look at the camera")
            return False
        if self.pose_counts[pose] >= self.config.samples_per_pose:
            needed = "/".join(p for p in self.POSES if self.pose_counts[p] < self.config.samples_per_pose)
            self.message = self._progress(f"{pose} complete; vary pose for {needed}")
            return False
        if self._last_accepted_ms is not None and timestamp_ms - self._last_accepted_ms < self.config.sample_interval_ms:
            self.message = self._progress("Hold briefly; vary expression or distance between samples")
            return False
        vector = self._vector(self.encoder.encode(image, detection))
        if self._anchor is not None and self._cosine(self._anchor, vector) < self.config.min_subject_similarity:
            self._aborted = True
            self.message = self._progress("Subject changed; enrollment aborted, restart")
            raise VisionError("Face differs from the first enrollment sample; possible subject switch. No gallery was saved")
        if any(self._cosine(sample, vector) >= self.config.duplicate_cosine_threshold for sample in self.samples):
            self.message = self._progress("Sample too similar; vary pose, expression or distance slightly")
            return False
        if self._anchor is None:
            self._anchor = vector.copy()
            self._anchor.setflags(write=False)
        self.samples.append(vector)
        self.pose_counts[pose] += 1
        self._last_accepted_ms = timestamp_ms
        self.message = self._progress("Complete; no liveness or control permission granted" if self.complete
                                      else f"Accepted {pose}; turn slightly and vary expression")
        return True
