import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

import toi_uu_jetson as tu


class Mat:
    def __init__(self, cho=0.0):
        self.cho = cho
        self.goi = []

    def process(self, frame, dem, ts):
        time.sleep(self.cho)
        self.goi.append(ts)
        return ("mat", ts)


class Nguoi:
    def __init__(self, cho=0.0):
        self.cho = cho
        self.loi = None

    def detect(self, frame, ts):
        time.sleep(self.cho)
        if self.loi:
            raise self.loi
        return [("nguoi", ts)]


KHUNG = np.zeros((36, 64, 3), np.uint8)


def ts():
    return int(time.monotonic() * 1000)


def test_mat_va_nguoi_luon_cung_mot_khung():
    nen = tu.CamNhanNen(Mat(0.02), Nguoi(0.005), time.monotonic, 0, 700)
    for i in range(60):
        nen.cap_nhat(KHUNG, i, ts())
        if nen.hien_tai:
            assert nen.hien_tai[1][1] == nen.hien_tai[2][0][1]
        time.sleep(0.004)
    assert nen.so_lan > 5
    nen.close()


def test_khong_chan_luong_chinh():
    nen = tu.CamNhanNen(Mat(0.3), Nguoi(0.3), time.monotonic, 0, 700)
    dau = time.monotonic()
    for i in range(20):
        nen.cap_nhat(KHUNG, i, ts())
    assert time.monotonic() - dau < 0.1
    nen.close()


def test_ket_qua_qua_cu_bi_bo():
    gio = SimpleNamespace(t=100.0)
    nen = tu.CamNhanNen(None, Nguoi(), lambda: gio.t, 0, 700)
    nguoi = tu.NguoiTuNen(nen, True)
    assert nguoi.detect(KHUNG, 100000) == []
    nen.cho_xong()
    nen.chu_ky = 1e9
    gio.t = 100.6
    assert nguoi.detect(KHUNG, 100600)
    gio.t = 100.8
    assert nguoi.detect(KHUNG, 100800) == []
    nguoi.close()


def test_loi_o_luong_nen_duoc_bao_ra():
    n = Nguoi()
    n.loi = RuntimeError("hong model")
    nen = tu.CamNhanNen(None, n, time.monotonic, 0, 700)
    nen.cap_nhat(KHUNG, 1, ts())
    nen.cho_xong()
    with pytest.raises(RuntimeError, match="hong model"):
        nen.cap_nhat(KHUNG, 2, ts())
    nen.close()


def tay_nhanh(ket_qua, trang_thai="DRAWING"):
    from tonghop import linking
    from tonghop.linking import HandLock
    from helpers import hand
    khoa = HandLock()
    that = hand((0.5, 0.5))
    khoa.set(that, 10.0, 64 / 36)
    engine = SimpleNamespace(hand_lock=khoa, recorder=SimpleNamespace(state=trang_thai), controls=SimpleNamespace(key=None))
    dem = {"mot": 0, "du": 0}
    mot = SimpleNamespace(detect=lambda *a: dem.__setitem__("mot", dem["mot"] + 1) or [ket_qua(hand)])
    du = SimpleNamespace(detect=lambda *a: dem.__setitem__("du", dem["du"] + 1) or [that])
    return tu.TayNhanh(engine, du, mot, linking), dem


def test_dang_viet_thi_dung_ban_mot_tay():
    t, dem = tay_nhanh(lambda hand: hand((0.52, 0.5)))
    t.detect(KHUNG, (0, 0, 1, 1), 10.05)
    assert dem == {"mot": 1, "du": 0}


def test_tay_la_o_xa_thi_quay_ve_ban_day_du():
    t, dem = tay_nhanh(lambda hand: hand((0.9, 0.2)))
    t.detect(KHUNG, (0, 0, 1, 1), 10.05)
    t.detect(KHUNG, (0, 0, 1, 1), 10.10)
    assert dem == {"mot": 1, "du": 2}


def test_chua_viet_thi_luon_quet_day_du():
    t, dem = tay_nhanh(lambda hand: hand((0.52, 0.5)), "READY")
    t.detect(KHUNG, (0, 0, 1, 1), 10.05)
    assert dem == {"mot": 0, "du": 1}


def test_khong_dong_model_khi_suy_luan_chua_xong(monkeypatch):
    bat_dau, tiep_tuc, da_dong = threading.Event(), threading.Event(), threading.Event()

    def detect(frame, timestamp):
        bat_dau.set()
        assert tiep_tuc.wait(5)
        assert not da_dong.is_set()
        return []

    nguoi = SimpleNamespace(detect=detect, close=da_dong.set)
    nen = tu.CamNhanNen(None, nguoi, time.monotonic, 0, 700)
    nen.cap_nhat(KHUNG, 1, ts())
    try:
        assert bat_dau.wait(2)
        with monkeypatch.context() as patch:
            # Simulate close() reaching its join timeout during slow inference.
            patch.setattr(nen.luong, "join", lambda **kw: None)
            nen.close()
        assert not da_dong.is_set()
    finally:
        tiep_tuc.set()
        nen.close()
    assert da_dong.is_set() and not nen.luong.is_alive()


def test_ket_qua_tu_tuong_lai_khong_duoc_cap_quyen():
    nen = tu.CamNhanNen(None, Nguoi(), lambda: 100.0, 0, 700)
    try:
        nen.cap_nhat(KHUNG, 1, 101000)
        nen.cho_xong()
        nen.cap_nhat(KHUNG, 2, 101001)
        assert nen.hien_tai is None
    finally:
        nen.close()


@pytest.mark.parametrize("tuoi", [0, -1, float("inf"), float("nan")])
def test_tuoi_ket_qua_khong_hop_le_bi_chan(tuoi):
    with pytest.raises(ValueError):
        tu.CamNhanNen(None, Nguoi(), time.monotonic, tuoi_toi_da_ms=tuoi)
