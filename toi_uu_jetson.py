import math
import os
import threading
import time

import numpy as np


def _so(ten, mac_dinh):
    return float(os.environ.get(ten, mac_dinh))


class CamNhanNen:
    def __init__(self, mat, nguoi, clock, chu_ky_ms=120, tuoi_toi_da_ms=700):
        if not math.isfinite(chu_ky_ms) or chu_ky_ms < 0:
            raise ValueError("Chu ky luong nen phai huu han va khong am")
        if not math.isfinite(tuoi_toi_da_ms) or tuoi_toi_da_ms <= 0:
            raise ValueError("Tuoi ket qua luong nen phai huu han va duong")
        self.mat = mat
        self.nguoi = nguoi
        self.clock = clock
        self.chu_ky = chu_ky_ms / 1000
        self.tuoi_toi_da = tuoi_toi_da_ms / 1000
        self.khoa = threading.Condition()
        self.viec = None
        self.dang_chay = False
        self.lan_cuoi = -1e9
        self.goi = None
        self.hien_tai = None
        self.loi = None
        self.dong = False
        self.ms = 0.0
        self.tuoi = None
        self.so_lan = 0
        self.luong = threading.Thread(target=self._vong, name="cam-nhan-nen", daemon=True)
        self.luong.start()

    def _vong(self):
        try:
            self._xu_ly()
        finally:
            # MediaPipe/face resources must outlive their in-flight inference.
            for vat in (self.nguoi, self.mat):
                dong = getattr(vat, "close", None)
                if callable(dong):
                    try:
                        dong()
                    except Exception:
                        pass

    def _xu_ly(self):
        while True:
            with self.khoa:
                while self.viec is None and not self.dong:
                    self.khoa.wait()
                if self.dong:
                    return
                frame, dem, ts = self.viec
                self.viec = None
            bat_dau = time.perf_counter()
            ket = {}

            def chay_mat():
                try:
                    ket["mat"] = self.mat.process(frame, dem, ts)
                except Exception as loi:
                    ket["loi"] = loi

            phu = None
            if self.mat is not None:
                phu = threading.Thread(target=chay_mat, daemon=True)
                phu.start()
            try:
                ket["nguoi"] = self.nguoi.detect(frame, ts)
            except Exception as loi:
                ket["loi"] = loi
            if phu is not None:
                phu.join()
            with self.khoa:
                self.ms = 0.8 * self.ms + 0.2 * (time.perf_counter() - bat_dau) * 1000 if self.so_lan else (time.perf_counter() - bat_dau) * 1000
                self.so_lan += 1
                if "loi" in ket:
                    self.loi = ket["loi"]
                else:
                    self.goi = (ts / 1000, ket.get("mat"), ket["nguoi"])
                self.dang_chay = False
                self.khoa.notify_all()

    def cap_nhat(self, frame, dem, ts):
        now = self.clock()
        with self.khoa:
            if self.dong:
                raise RuntimeError("Luong nen da dong")
            if self.loi is not None:
                loi, self.loi = self.loi, None
                raise loi
            if not self.dang_chay and now - self.lan_cuoi >= self.chu_ky:
                self.viec = (frame.copy(), dem, ts)
                self.dang_chay = True
                self.lan_cuoi = now
                self.khoa.notify_all()
            goi = self.goi
            self.tuoi = None if goi is None else now - goi[0]
            self.hien_tai = goi if goi is not None and 0 <= self.tuoi <= self.tuoi_toi_da else None

    def cho_xong(self, giay=5):
        with self.khoa:
            self.khoa.wait_for(lambda: not self.dang_chay, giay)

    def close(self):
        with self.khoa:
            self.dong = True
            self.viec = None
            self.khoa.notify_all()
        self.luong.join(timeout=3)


class MatTuNen:
    def __init__(self, nen, trang_thai_rong):
        self.nen = nen
        self.rong = trang_thai_rong

    def process(self, frame, dem, ts):
        self.nen.cap_nhat(frame, dem, ts)
        goi = self.nen.hien_tai
        return goi[1] if goi is not None and goi[1] is not None else self.rong

    def close(self):
        pass


class NguoiTuNen:
    def __init__(self, nen, tu_cap_nhat):
        self.nen = nen
        self.tu_cap_nhat = tu_cap_nhat
        self.dem = 0

    def detect(self, frame, ts):
        if self.tu_cap_nhat:
            self.dem += 1
            self.nen.cap_nhat(frame, self.dem, ts)
        goi = self.nen.hien_tai
        return goi[2] if goi is not None else []

    def close(self):
        self.nen.close()


def tao_do_mot_tay(day_du, duong_dan):
    mp = day_du.mp
    vision = mp.tasks.vision
    mot = object.__new__(type(day_du))
    mot.mp = mp
    mot.timestamp = -1
    mot.detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(duong_dan)),
        running_mode=vision.RunningMode.VIDEO, num_hands=1,
        min_hand_detection_confidence=0.6, min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.6))
    return mot


class TayNhanh:
    def __init__(self, engine, day_du, mot_tay, linking, cua_so=4.0, nghi_ms=300):
        self.engine = engine
        self.day_du = day_du
        self.mot_tay = mot_tay
        self.linking = linking
        self.cua_so = cua_so
        self.nghi = nghi_ms / 1000
        self.cam_den = -1e9
        self.dem_nhanh = 0
        self.dem_day_du = 0

    def _dang_viet(self):
        e = self.engine
        khoa = getattr(e, "hand_lock", None)
        if khoa is None or not khoa.active:
            return None
        return khoa if e.recorder.state != "READY" or e.controls.key == "start" else None

    def detect(self, frame, bbox, captured_at):
        khoa = self._dang_viet()
        if khoa is not None and captured_at >= self.cam_den and captured_at - khoa.seen <= khoa.gap:
            cao, rong = frame.shape[:2]
            ti_le = rong / cao
            cx, cy = khoa.center[0] / ti_le * rong, khoa.center[1] * cao
            nua = max(self.cua_so * khoa.size, khoa.radius) * cao
            x0, x1 = max(0, int(cx - nua)), min(rong, int(cx + nua))
            y0, y1 = max(0, int(cy - nua)), min(cao, int(cy + nua))
            if x1 > x0 and y1 > y0:
                che = np.zeros_like(frame)
                che[y0:y1, x0:x1] = frame[y0:y1, x0:x1]
                tay = self.mot_tay.detect(che, bbox, captured_at)
                self.dem_nhanh += 1
                for t in tay:
                    co = self.linking.hand_size(t, ti_le)
                    tam = self.linking.palm_center(t, ti_le)
                    gan = math.hypot(tam[0] - khoa.center[0], tam[1] - khoa.center[1]) <= khoa.radius
                    if gan and khoa.size > 0 and 0.55 <= co / khoa.size <= 1.8:
                        return tay
                self.cam_den = captured_at + self.nghi
        self.dem_day_du += 1
        return self.day_du.detect(frame, bbox, captured_at)

    def close(self):
        self.mot_tay.close()
        self.day_du.close()


def ap_dung(engine, duong_dan_tay=None):
    from tonghop import linking
    from tonghop.face_gate import FaceState
    ghi = []
    if os.environ.get("BTL_NEN", "1") != "0":
        o_mat = "face_gate" if engine.face_gate is not None else "plain_faces"
        mat = getattr(engine, o_mat, None)
        nguoi = engine.person_detector
        theo_doi = getattr(nguoi, "tracker", None)
        if theo_doi is not None:
            theo_doi.gap_ms = max(theo_doi.gap_ms, 700)
        nen = CamNhanNen(mat, nguoi, engine.clock, _so("BTL_NEN_MS", 0 if engine.face_gate is not None else 120), _so("BTL_NEN_TUOI_MS", 700))
        if mat is not None:
            setattr(engine, o_mat, MatTuNen(nen, FaceState((), None)))
        engine.person_detector = NguoiTuNen(nen, mat is None)
        engine.cam_nhan_nen = nen
        ghi.append("mat + Pose chay luong rieng")
    if (os.environ.get("BTL_MOT_TAY", "1") != "0" and duong_dan_tay is not None
            and getattr(engine, "hand_lock", None) is not None
            and hasattr(linking, "hand_size") and hasattr(linking, "palm_center")):
        day_du = engine.hand_detector
        engine.hand_detector = TayNhanh(engine, day_du, tao_do_mot_tay(day_du, duong_dan_tay), linking)
        ghi.append("chi theo mot tay khi dang viet")
    return ghi


def gan_vao_he_thong(khi_co_engine=None):
    from tonghop import engine as mod
    from tonghop.settings import resolve
    goc = mod.build_engine

    def build_engine(settings, *args, **kwargs):
        engine = goc(settings, *args, **kwargs)
        try:
            ghi = ap_dung(engine, resolve(settings["hand"]["model"]))
        except Exception:
            engine.close()
            raise
        print("[toi-uu] " + (" | ".join(ghi) if ghi else "dang tat"), flush=True)
        if khi_co_engine is not None:
            khi_co_engine(engine)
        return engine

    mod.build_engine = build_engine
