from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "hand_landmarker.task": {
        "urls": ["https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"],
        "sha256": "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1",
    },
    "pose_landmarker_lite.task": {
        "urls": ["https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task",
                 "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"],
        "sha256": None,
    },
}


def fetch(name, spec):
    target = ROOT / "models" / name
    if target.is_file() and target.stat().st_size > 1_000_000:
        print(f"Đã có {name}")
        return True
    target.parent.mkdir(parents=True, exist_ok=True)
    for url in spec["urls"]:
        try:
            print(f"Đang tải {name} từ {url}")
            with urllib.request.urlopen(url, timeout=60) as response:
                data = response.read()
        except Exception as error:
            print(f"  Không tải được: {error}")
            continue
        digest = hashlib.sha256(data).hexdigest()
        if spec["sha256"] and digest != spec["sha256"]:
            print(f"  Sai mã kiểm tra SHA-256 ({digest}), bỏ qua")
            continue
        if len(data) < 1_000_000:
            print("  File quá nhỏ, bỏ qua")
            continue
        target.write_bytes(data)
        print(f"  Xong: {target} ({len(data)} byte, sha256 {digest[:16]}…)")
        return True
    return False


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ok = all([fetch(name, spec) for name, spec in MODELS.items()])
    if not ok:
        print("Chưa tải đủ model. Kiểm tra mạng rồi chạy lại.", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
