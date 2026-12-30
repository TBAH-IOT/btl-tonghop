from types import SimpleNamespace

import pytest

import chay_jetson as jetson


def test_capture_releases_camera_and_signals_end_of_video():
    released = []
    camera = SimpleNamespace(running=True, is_file=True, error=None,
                             capture=SimpleNamespace(read=lambda: (False, None),
                                                     release=lambda: released.append(True)))
    jetson._capture(camera)
    assert not camera.running and camera.error == "Het video"
    assert released == [True]


def test_capture_exception_releases_camera():
    released = []

    def read():
        raise RuntimeError("camera disconnected")

    camera = SimpleNamespace(running=True, error=None,
                             capture=SimpleNamespace(read=read, release=lambda: released.append(True)))
    jetson._capture(camera)
    assert not camera.running and "camera disconnected" in camera.error
    assert released == [True]


@pytest.mark.parametrize("source_args", [["--source", "0"], ["--source=video.mp4"]])
def test_explicit_source_does_not_require_gstreamer_file(monkeypatch, source_args):
    import tonghop.server
    calls = []
    monkeypatch.setattr(jetson, "doc_chuoi_gst", lambda: pytest.fail("unexpected GST file access"))
    monkeypatch.setattr(jetson, "cai_camera", lambda: None)
    monkeypatch.setattr(jetson, "dung_onnx", lambda **kw: None)
    monkeypatch.setattr(jetson.threading, "Thread", lambda **kw: SimpleNamespace(start=lambda: None))
    monkeypatch.setenv("BTL_TOI_UU", "0")
    monkeypatch.setattr(tonghop.server, "main", lambda args: calls.append(args) or 2)
    assert jetson.main(source_args) == 2
    assert calls and all(arg in calls[0] for arg in source_args)


def test_gstreamer_pipeline_masks_credentials_and_keeps_hardware_decoder():
    gst = "rtspsrc location=rtsp://user:password@192.0.2.1/live ! rtph264depay ! h264parse ! nvv4l2decoder ! nvvidconv ! video/x-raw ! appsink"
    pipeline = jetson.pipeline_ong(gst)
    assert "nvv4l2decoder" in pipeline and "fdsink fd=1" in pipeline
    assert "appsink" not in pipeline
    assert "password" not in jetson.an_mat_khau(pipeline)


def test_gst_release_waits_for_child_process():
    events = []
    camera = object.__new__(jetson.OngGst)
    camera.proc = SimpleNamespace(poll=lambda: None,
                                  kill=lambda: events.append("kill"),
                                  wait=lambda **kw: events.append("wait"))
    camera.release()
    assert events == ["kill", "wait"] and not camera.isOpened()


def test_camera_does_not_reopen_after_shutdown(monkeypatch):
    monkeypatch.setattr(jetson.cv2, "VideoCapture", lambda *args: pytest.fail("camera reopened after shutdown"))
    camera = SimpleNamespace(running=False)
    jetson._mo_lai(camera)
