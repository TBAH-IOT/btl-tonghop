"""Capture interface independent of recognition and authorization."""

from abc import ABC, abstractmethod
from types import TracebackType
from typing import Self

from src.core.types import Frame


class CameraError(RuntimeError):
    """A capture source cannot provide a usable image safely."""


class VideoSource(ABC):
    """Explicitly opened source with no implicit reconnect or replay behavior."""

    @abstractmethod
    def open(self) -> None:
        """Acquire the source, raising CameraError on failure."""

    @abstractmethod
    def read(self) -> Frame:
        """Read a fresh frame or raise CameraError; never return stale images."""

    @abstractmethod
    def close(self) -> None:
        """Release the source; calling close again must be harmless."""

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        self.close()
        return False
