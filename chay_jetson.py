import argparse
import ast
import os
import re
import shlex
import subprocess
import sys
import threading
import time

import cv2

cv2.setNumThreads(int(os.environ.get("BTL_CV_LUONG", "2")))

RONG = int(os.environ.get("BTL_RONG", "640"))


def doc_chuoi_gst():
    if os.environ.get("BTL_GST"):
        return os.environ["BTL_GST"]
    path = os.path.expanduser(os.environ.get("BTL_GST_FILE", "~/test_cam.py"))
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in ast.walk(tree):
        value = getattr(node, "value", None) if isinstance(node, ast.Constant) else getattr(node, "s", None)
        if isinstance(value, str) and "appsink" in value:
            return value
    raise SystemExit("Khong tim thay chuoi GStreamer co 'appsink' trong " + path)


def chinh_gst(s):
    s = s.strip()
    tail = s[s.rfind("appsink"):]
    them = []
    for k, v in (("drop", "true"), ("max-buffers", "1"), ("sync", "false")):
        if k + "=" not in tail:
            them.append(k + "=" + v)
    if them:
        s = s + " " + " ".join(them)
    return s


CAO = int(os.environ.get("BTL_CAO", "360"))


def an_mat_khau(s):
    return re.sub(r"//[^@/\s]+@", "//***@", s)


def pipeline_ong(s):
    parts = [p.strip() for p in s.split("!")]
    duoi = "video/x-raw,format=BGRx,width=%d,height=%d ! videoconvert ! video/x-raw,format=BGR ! fdsink fd=1 sync=false" % (RONG, CAO)
    for i, p in enumerate(parts):
        if p.startswith("nvvidconv"):
            return " ! ".join(parts[:i + 1]) + " ! " + duoi
    for i, p in enumerate(parts):
        if p.startswith("video/x-raw") or p.startswith("videoconvert") or p.startswith("appsink"):
            return " ! ".join(parts[:i]) + " ! videoconvert ! videoscale ! video/x-raw,format=BGR,width=%d,height=%d ! fdsink fd=1 sync=false" % (RONG, CAO)
    return " ! ".join(parts) + " ! " + duoi


class OngGst:
    def __init__(self, gst):
        import numpy as np
        self.np = np
        self.size = RONG * CAO * 3
        cmd = ["gst-launch-1.0", "-q"] + shlex.split(pipeline_ong(gst))
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=self.size * 2)
        threading.Thread(target=self._in_loi, daemon=True).start()
        self.dau = None
        ket_qua = {}
        t = threading.Thread(target=lambda: ket_qua.update(f=self._doc()), daemon=True)
        t.start()
        t.join(20)
        self.dau = ket_qua.get("f")
        self.mo = self.dau is not None
        if not self.mo:
            print("[gst] khong nhan duoc frame dau tien trong 20 giay", flush=True)
            self.release()

    def _in_loi(self):
        for line in self.proc.stderr:
            text = line.decode("utf-8", "replace").strip()
            if text:
                print("[gst-loi] " + an_mat_khau(text), flush=True)

    def _doc(self):
        data = self.proc.stdout.read(self.size)
        if not data or len(data) < self.size:
            return None
        return self.np.frombuffer(data, dtype=self.np.uint8).reshape(CAO, RONG, 3).copy()

    def isOpened(self):
        return self.mo

    def read(self):
        if self.dau is not None:
            f, self.dau = self.dau, None
            return True, f
        if self.proc.poll() is not None:
            return False, None
        f = self._doc()
        return (f is not None), f

    def set(self, *args):
        return False

    def get(self, *args):
        return 0.0

    def release(self):
        self.mo = False
        try:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait(timeout=3)
        except Exception:
            pass


_mo_goc = cv2.VideoCapture


def _mo(source, *args):
    if isinstance(source, str) and "!" in source:
        return OngGst(source)
    return _mo_goc(source, *args)


from tonghop import camera as cam_mod

Camera = cam_mod.Camera
_init_goc = Camera.__init__
THONG_KE = {"doc": 0, "loi": 0, "mo_lai": 0, "kich_thuoc": None}


def _init(self, source, *args, **kwargs):
    self._nguon = source
    _init_goc(self, source, *args, **kwargs)


def _mo_lai(self):
    if not self.running:
        return
    try:
        self.capture.release()
    except Exception:
        pass
    time.sleep(1.0)
    if not self.running:
        return
    src = self._nguon
    if isinstance(src, str) and src.isdigit():
        src = int(src)
    self.capture = cv2.VideoCapture(src)
    THONG_KE["mo_lai"] += 1
    print("[camera] mat hinh, da mo lai luong lan %d" % THONG_KE["mo_lai"], flush=True)


def _capture(self):
    frame_id = 0
    loi_lien = 0
    try:
        while self.running:
            started = time.monotonic()
            ok, frame = self.capture.read()
            if not ok or frame is None:
                if getattr(self, "is_file", False):
                    self.error = "Het video"
                    break
                THONG_KE["loi"] += 1
                loi_lien += 1
                if loi_lien >= 5:
                    _mo_lai(self)
                    loi_lien = 0
                else:
                    time.sleep(0.05)
                continue
            loi_lien = 0
            h, w = frame.shape[:2]
            THONG_KE["kich_thuoc"] = "%dx%d" % (w, h)
            if w > RONG:
                frame = cv2.resize(frame, (RONG, int(h * RONG / w)), interpolation=cv2.INTER_AREA)
            frame_id += 1
            THONG_KE["doc"] += 1
            with self.lock:
                self.latest = (frame_id, time.monotonic(), frame)
            interval = getattr(self, "interval", 0.0)
            if interval:
                time.sleep(max(0.0, interval - (time.monotonic() - started)))
    except Exception as error:
        self.error = "Loi camera: %r" % (error,)
        print("[camera] " + self.error, flush=True)
    finally:
        self.capture.release()
        self.running = False


def _dong_camera(self):
    self.running = False
    if isinstance(self.capture, OngGst):
        self.capture.release()
    self.thread.join(timeout=3)


def dung_onnx(spi_real=False):
    if os.environ.get("BTL_TORCH") == "1":
        print("[chu] BTL_TORCH=1, dung PyTorch nhu cu", flush=True)
        return
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "external", "airwrite-ai-spi")
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        import onnxruntime
    except ImportError:
        print("[chu] chua cai onnxruntime, van dung PyTorch", flush=True)
        return
    from airwrite import recognition
    from phan_loai_onnx import OnnxClassifier, onnx_paths
    goc = recognition.DrawingRecognizer.__init__
    can_xac_nhan = spi_real

    def init(self, specifications, device="cpu", threads=2, classifier_factory=None):
        specs = list(specifications)
        thieu = [s for s in specs if not all(p.exists() for p in onnx_paths(s["checkpoint"]))]
        if thieu:
            print("[chu] thieu file .onnx/.npz canh %s, van dung PyTorch" % thieu[0]["checkpoint"], flush=True)
            return goc(self, specs, device, threads, classifier_factory)
        nho = os.environ.get("BTL_CHU_NHO") == "1"
        print("[chu] dung ONNX Runtime, khong nap PyTorch" + (" (ban thu nho)" if nho else ""), flush=True)
        return goc(self, specs, device, threads,
                   lambda spec: OnnxClassifier(spec["checkpoint"], spec["calibration"],
                                               require_confirmed=can_xac_nhan, threads=threads, nho=nho))

    recognition.DrawingRecognizer.__init__ = init


if not hasattr(Camera, "_capture"):
    raise SystemExit("tonghop/camera.py khong tuong thich voi ban toi uu Jetson")


def cai_camera():
    cv2.VideoCapture = _mo
    Camera.__init__ = _init
    Camera._capture = _capture
    Camera.close = _dong_camera


def ram_trong():
    try:
        info = {}
        for line in open("/proc/meminfo"):
            k, v = line.split(":", 1)
            info[k] = int(v.split()[0]) // 1024
        return "RAM trong %d MB, swap dung %d MB" % (
            info.get("MemAvailable", 0), info.get("SwapTotal", 0) - info.get("SwapFree", 0))
    except Exception:
        return ""


ENGINE = []


def toc_do_ai():
    if not ENGINE:
        return "chua chay"
    e = ENGINE[0]
    st = e.state
    if not st.get("ready"):
        return "dang khoi dong"
    nen = getattr(e, "cam_nhan_nen", None)
    return "%.1f fps, %.0f ms/khung%s" % (st.get("fps") or 0, st.get("processing_ms") or 0,
                                          ", nen %.0f ms" % nen.ms if nen is not None else "")


def in_thong_ke():
    truoc = 0
    while True:
        time.sleep(5)
        doc = THONG_KE["doc"]
        fps = (doc - truoc) / 5.0
        truoc = doc
        tai = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0
        print("[do] AI %s | camera %.1f fps | goc %s | loi doc %d | mo lai %d | tai CPU %.1f/%d | %s | torch %s" % (
            toc_do_ai(), fps, THONG_KE["kich_thuoc"], THONG_KE["loi"], THONG_KE["mo_lai"],
            tai, os.cpu_count() or 0, ram_trong(), "CO" if "torch" in sys.modules else "khong"), flush=True)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" in args or "-h" in args:
        from tonghop.server import main as chay
        return chay(args)
    camtest = bool(args and args[0] == "camtest")
    if camtest:
        args.pop(0)
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--source")
    parser.add_argument("--config")
    parser.add_argument("--face")
    parser.add_argument("--spi", action="store_true")
    options, _ = parser.parse_known_args(args)
    # An explicit webcam/video/RTSP source does not require ~/test_cam.py.
    source = options.source
    if source is None and (os.environ.get("BTL_GST") or os.environ.get("BTL_GST_FILE")
                           or os.path.isfile(os.path.expanduser("~/test_cam.py"))):
        source = chinh_gst(doc_chuoi_gst())
        args += ["--source", source]
    if source is not None and "!" in source:
        print("[gst] " + an_mat_khau(pipeline_ong(source)), flush=True)
    cai_camera()
    threading.Thread(target=in_thong_ke, daemon=True).start()
    if camtest:
        if source is None:
            from tonghop.settings import load_settings
            st = load_settings(options.config)
            source = os.environ.get(st["camera"]["rtsp_env"]) or st["camera"]["source"]
        cam = Camera(source)
        print("Chi chay camera 40 giay, khong co AI...", flush=True)
        try:
            time.sleep(40)
        finally:
            cam.close()
        print("Xong camtest.", flush=True)
        return 0
    if options.config is None:
        root = os.path.dirname(os.path.abspath(__file__))
        cfg = os.path.join(root, "config", "jetson.json")
        if not os.path.isfile(cfg):
            cfg = os.path.join(root, "config", "system.json")
        args = ["--config", cfg] + args
    if options.face is None:
        args += ["--face", "off"]
    dung_onnx(spi_real=options.spi)
    if os.environ.get("BTL_TOI_UU", "1") != "0":
        import toi_uu_jetson
        toi_uu_jetson.gan_vao_he_thong(ENGINE.append)
    from tonghop.server import main as chay
    return chay(args)


if __name__ == "__main__":
    raise SystemExit(main())
