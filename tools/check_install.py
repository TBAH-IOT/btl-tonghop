from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    problems = []
    for module in ("numpy", "cv2", "yaml", "PIL", "mediapipe", "torch", "torchvision"):
        try:
            __import__(module)
        except Exception as error:
            problems.append(f"Thiếu thư viện {module}: {error}")
    from tonghop.settings import load_settings, resolve
    settings = load_settings(ROOT / "config/system.json")
    air = resolve(settings["repos"]["airwrite"])
    face = resolve(settings["repos"]["face"])
    if not (air / "airwrite" / "spi_engine.py").is_file():
        problems.append(f"Chưa có repo airwrite-ai-spi tại {air}")
    if not (face / "src" / "vision" / "pipeline.py").is_file():
        problems.append(f"Chưa có repo BTL-AI tại {face} (chỉ cần khi bật xác thực khuôn mặt)")
    for key in ("hand", "person"):
        path = resolve(settings[key]["model"])
        if not path.is_file():
            problems.append(f"Chưa có model {path}")
    if not problems:
        try:
            import numpy as np
            from tonghop.settings import use_repos
            face_root, _ = use_repos(settings)
            from tonghop.face_gate import FaceGate
            gate = FaceGate(face_root, settings["face"])
            gate.process(np.zeros((480, 640, 3), np.uint8), 1, 1)
            print("Thành viên trong gallery khuôn mặt:", ", ".join(gate.members))
            gate.close()
        except Exception as error:
            problems.append(f"Khối khuôn mặt chưa chạy được: {error}")
    if problems:
        print("CHƯA SẴN SÀNG:")
        for problem in problems:
            print(" -", problem)
        return 1
    print("Mọi thứ đã sẵn sàng.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
