"""Video input adapters. Importing this package does not open a camera."""

from .base import CameraError, VideoSource
from .webcam import WebcamSource

__all__ = ["CameraError", "VideoSource", "WebcamSource"]
