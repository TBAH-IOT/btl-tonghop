import argparse
import json
import os
import platform
import sys
import time

GOC = os.path.dirname(os.path.abspath(__file__))
AIR = os.path.join(GOC, "external", "airwrite-ai-spi")
sys.path[:0] = [GOC, AIR]
MAU = os.path.join(AIR, "models", "experiments", "personalized_v5")


def main():
    parser = argparse.ArgumentParser(description="Kiem tra model ONNX va MediaPipe tren Jetson")
    parser.add_argument("--chi-chu", action="store_true", help="Chi doi chieu 36 mau chu, khong chay MediaPipe")
    args = parser.parse_args()
    import cv2
    import numpy as np
    import onnxruntime
    from airwrite.images import render
    from phan_loai_onnx import OnnxClassifier
    print("Python %s | %s | onnxruntime %s | OpenCV %s | %d nhan" % (
        platform.python_version(), platform.machine(), onnxruntime.__version__, cv2.__version__, os.cpu_count()))
    clf = OnnxClassifier(os.path.join(MAU, "classifier.pt"), os.path.join(MAU, "calibration.json"))
    sai = 0
    lech = 0.0
    ms = []
    with open(os.path.join(GOC, "mau_chuan.json"), encoding="utf-8") as f:
        mau = json.load(f)
    for m in mau:
        anh = render(m["strokes"])
        t = time.perf_counter()
        r = clf.predict(anh)
        ms.append((time.perf_counter() - t) * 1000)
        lech = max(lech, abs(r["score"] - m["score"]))
        if r["decision_label"] != m["decision_label"] or r["label"] != m["label"]:
            sai += 1
    print("Model chu: %d/%d mau trung ket qua PyTorch goc, lech diem toi da %.5f, %.1f ms/chu" % (
        len(mau) - sai, len(mau), lech, float(np.median(ms))))
    print("torch duoc nap: " + ("CO" if "torch" in sys.modules else "khong"))
    if args.chi_chu:
        print("DAT" if sai == 0 else "KHONG DAT: chay lai xuat_onnx.py")
        return 0 if sai == 0 else 1
    from tonghop.settings import load_settings, resolve
    cfg = os.path.join(GOC, "config", "jetson.json")
    if not os.path.isfile(cfg):
        cfg = os.path.join(GOC, "config", "system.json")
    st = load_settings(cfg)
    from airwrite.vision import HandDetector
    from tonghop.person import MediaPipePose
    khung = np.random.randint(0, 255, (360, 640, 3), np.uint8)
    for ten, tao, goi in (
            ("Pose", lambda: MediaPipePose(resolve(st["person"]["model"]), st["person"]["max_people"]),
             lambda d, i: d.detect(khung, i * 66)),
            ("Tay", lambda: HandDetector(resolve(st["hand"]["model"])), lambda d, i: d.detect(khung, (0, 0, 1, 1), i / 15))):
        d = tao()
        tg = []
        for i in range(1, 25):
            t = time.perf_counter()
            goi(d, i)
            tg.append((time.perf_counter() - t) * 1000)
        d.close()
        print("%s: %.0f ms/khung khi chua thay ai" % (ten, float(np.median(tg[4:]))))
    print("DAT" if sai == 0 else "KHONG DAT: chay lai xuat_onnx.py")
    return 0 if sai == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
