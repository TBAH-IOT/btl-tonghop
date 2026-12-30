"""Laptop webcam adapter; OpenCV is imported only when opening the source."""

from copy import deepcopy
import importlib
import math
from numbers import Integral, Real
import time
from typing import Any, Callable

from src.core.types import Frame

from .base import CameraError, VideoSource


class WebcamSource(VideoSource):
    """Read nonempty uint8 BGR images using a local OpenCV capture device.

    Requested resolution and FPS are hints to the driver. ``info()`` reports the
    driver's values separately, including unknown values and rejected requests.
    The actual returned image size can differ from both requested and reported
    dimensions. Read/acquisition/setup errors release the device, and recovery
    requires an explicit ``open()``. Each explicit opening starts frame IDs at 0.
    Opening an already-open source is an error; closing it repeatedly is safe.

    ``capture_factory(device, backend_id)`` and ``clock_ns()`` allow testing
    without access to physical hardware. The default clock is monotonic and its
    timestamps describe arrival time, including any driver buffering delay.
    """

    _BACKENDS = {
        "auto": "CAP_ANY",
        "v4l2": "CAP_V4L2",
        "dshow": "CAP_DSHOW",
        "msmf": "CAP_MSMF",
        "avfoundation": "CAP_AVFOUNDATION",
    }

    def __init__(
        self,
        device: int = 0,
        width: int = 640,
        height: int = 480,
        fps: float = 30,
        backend: str = "auto",
        capture_factory: Callable[[int, int], Any] | None = None,
        clock_ns: Callable[[], int] = time.monotonic_ns,
        pixel_format: str | None = None,
    ) -> None:
        for name, value, minimum in (
            ("device", device, 0),
            ("width", width, 1),
            ("height", height, 1),
        ):
            if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")
        if (
            isinstance(fps, bool)
            or not isinstance(fps, Real)
            or not math.isfinite(fps)
            or fps <= 0
        ):
            raise ValueError("fps must be a finite positive number")
        if not isinstance(backend, str) or backend not in self._BACKENDS:
            raise ValueError(f"backend must be one of {', '.join(self._BACKENDS)}")
        if capture_factory is not None and not callable(capture_factory):
            raise ValueError("capture_factory must be callable")
        if not callable(clock_ns):
            raise ValueError("clock_ns must be callable")
        if pixel_format not in (None, 'MJPG', 'YUYV'):
            raise ValueError('pixel_format must be None, MJPG or YUYV')

        self.device = int(device)
        self.width = int(width)
        self.height = int(height)
        self.fps = float(fps)
        self.backend = backend
        self.pixel_format = pixel_format
        self._capture_factory = capture_factory
        self._clock_ns = clock_ns
        self._capture: Any = None
        self._numpy: Any = None
        self._next_frame_id = 0
        self._last_timestamp_ms: int | None = None
        self._metadata = self._initial_metadata()

    def _initial_metadata(self) -> dict[str, Any]:
        metadata = {
            "device": self.device,
            "backend": {"requested": self.backend, "reported": None},
            "requested": {"width": self.width, "height": self.height, "fps": self.fps},
            "reported": {"width": None, "height": None, "fps": None},
            "warnings": [],
        }
        if self.pixel_format is not None:
            metadata['pixel_format'] = dict(requested=self.pixel_format, reported=None)
        return metadata

    @property
    def is_open(self) -> bool:
        """Whether this adapter currently owns an opened capture handle."""
        return self._capture is not None

    def info(self) -> dict[str, Any]:
        """Return an independent snapshot, never substitute hints for measurements."""
        result = deepcopy(self._metadata)
        result["is_open"] = self.is_open
        return result

    def open(self) -> None:
        if self.is_open:
            raise CameraError("Webcam is already open; close it before opening again")
        self._metadata = self._initial_metadata()
        try:
            cv2 = importlib.import_module("cv2")
            self._numpy = importlib.import_module("numpy")
            factory = self._capture_factory if self._capture_factory is not None else cv2.VideoCapture
            backend_id = getattr(cv2, self._BACKENDS[self.backend])
            self._capture = factory(self.device, backend_id)
            if self._capture is None or not self._capture.isOpened():
                raise CameraError(f"Cannot open webcam device {self.device} ({self.backend})")
            if self.pixel_format is not None:
                fourcc = sum(ord(char) << (8 * index) for index, char in enumerate(self.pixel_format))
                if not self._capture.set(cv2.CAP_PROP_FOURCC, fourcc):
                    raise CameraError(f'Driver rejected requested pixel format {self.pixel_format}')

            requested_properties = (
                ("width", self.width, cv2.CAP_PROP_FRAME_WIDTH),
                ("height", self.height, cv2.CAP_PROP_FRAME_HEIGHT),
                ("fps", self.fps, cv2.CAP_PROP_FPS),
            )
            for name, value, property_id in requested_properties:
                if not self._capture.set(property_id, value):
                    self._metadata["warnings"].append(f"Driver rejected requested {name}={value}")
            # Width/height negotiation is coupled: report only after all sets.
            # Reading width before setting height can report the previous mode.
            for name, value, property_id in requested_properties:
                reported = float(self._capture.get(property_id))
                if not math.isfinite(reported) or reported <= 0:
                    self._metadata["warnings"].append(f"Driver did not report valid {name}")
                    continue
                self._metadata["reported"][name] = reported
                if not math.isclose(reported, value, rel_tol=0.01, abs_tol=0.01):
                    self._metadata["warnings"].append(
                        f"Requested {name}={value}; driver reports {reported}"
                    )
            if self.pixel_format is not None:
                code = float(self._capture.get(cv2.CAP_PROP_FOURCC))
                if not math.isfinite(code) or not code.is_integer() or not 0 <= code < 2**32:
                    raise CameraError('Driver reported an invalid pixel format')
                actual_format = ''.join(chr((int(code) >> (8 * index)) & 255) for index in range(4))
                self._metadata['pixel_format']['reported'] = actual_format
                if actual_format != self.pixel_format:
                    raise CameraError(f'Driver did not negotiate requested pixel format {self.pixel_format}')

            backend_name = getattr(self._capture, "getBackendName", None)
            if backend_name is not None:
                self._metadata["backend"]["reported"] = backend_name()
            else:
                self._metadata["warnings"].append("Driver does not expose its backend name")
            self._next_frame_id = 0
            self._last_timestamp_ms = None
        except BaseException as exc:
            self._close_after_error()
            if not isinstance(exc, Exception):
                raise
            if isinstance(exc, CameraError):
                raise
            if isinstance(exc, ImportError):
                raise CameraError("Webcam dependencies unavailable; install requirements-laptop.txt") from exc
            raise CameraError(f"Webcam acquisition/setup failed: {exc}") from exc

    def read(self) -> Frame:
        if not self.is_open:
            raise CameraError("Webcam is closed; call open() explicitly before read()")
        try:
            success, image = self._capture.read()
            if not success:
                raise CameraError("Webcam did not return a frame; source has been closed")
            arrival_ns = self._clock_ns()
            if isinstance(arrival_ns, bool) or not isinstance(arrival_ns, Integral) or arrival_ns < 0:
                raise CameraError("Monotonic clock must return nonnegative integer nanoseconds")
            timestamp_ms = int(arrival_ns) // 1_000_000
            if self._last_timestamp_ms is not None and timestamp_ms < self._last_timestamp_ms:
                raise CameraError("Monotonic arrival timestamp moved backwards")
            if (
                not isinstance(image, self._numpy.ndarray)
                or image.ndim != 3
                or image.shape[0] <= 0
                or image.shape[1] <= 0
                or image.shape[2] != 3
                or image.dtype != self._numpy.uint8
            ):
                raise CameraError("Webcam returned an invalid image; expected nonempty uint8 BGR HxWx3")

            frame = Frame(self._next_frame_id, timestamp_ms, image)
            self._next_frame_id += 1
            self._last_timestamp_ms = timestamp_ms
            return frame
        except BaseException as exc:
            self._close_after_error()
            if not isinstance(exc, Exception):
                raise
            if isinstance(exc, CameraError):
                raise
            raise CameraError(f"Webcam read failed: {exc}") from exc

    def close(self) -> None:
        """Forget the handle even if its driver raises while releasing it."""
        capture, self._capture = self._capture, None
        if capture is not None:
            try:
                capture.release()
            except Exception as exc:
                raise CameraError(f"Webcam release failed: {exc}") from exc

    def _close_after_error(self) -> None:
        try:
            self.close()
        except CameraError as exc:
            # Preserve the original acquisition/read error while recording cleanup failure.
            self._metadata["warnings"].append(str(exc))
