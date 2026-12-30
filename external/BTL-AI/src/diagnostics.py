"""Machine facts; device FPS is not a measured benchmark."""

from datetime import datetime, timezone
import glob
from importlib import metadata
import os
from pathlib import Path
import platform
import shutil
import sys


def environment_report() -> dict:
    versions = {}
    for package in ("opencv-python", "numpy", "PyYAML"):
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = None
    camera_devices = sorted(glob.glob("/dev/video*"))
    kernel_cameras = sorted(Path("/sys/class/video4linux").glob("video*"))
    return {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(), "machine": platform.machine(),
        "python": sys.version, "python_executable": sys.executable,
        "cpu_logical_count": os.cpu_count(), "packages": versions,
        "camera_devices": camera_devices,
        "kernel_camera_devices": [str(path) for path in kernel_cameras],
        "display": {key: os.environ.get(key) for key in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE")},
        "nvidia_smi_available": shutil.which("nvidia-smi") is not None,
        "gpu_compute": "NOT_BENCHMARKED",
        "camera_access": "NOT_TESTED" if camera_devices else "NO_DEVICE_VISIBLE",
        "note": "Không có /dev/video* có thể do sandbox; không kết luận laptop không có webcam.",
    }
