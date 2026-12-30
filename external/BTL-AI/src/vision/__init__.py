"""Vision backends independent of capture, identity and command transport."""

from .face_detector import FaceDetector, VisionError

__all__ = ["FaceDetector", "VisionError"]
