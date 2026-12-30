"""EXAMPLE_ONLY source adapters; no RTSP network/camera is opened."""
import threading,unittest
from unittest.mock import Mock
import numpy as np
from src.camera.latest import LatestFrameSource
from src.camera.rtsp import RTSPSource
from src.camera.base import CameraError
from src.core.types import Frame
from tests.unit.test_webcam import FakeCapture

class Burst:
    def __init__(self):self.i=0;self.waiting=threading.Event();self.release=threading.Event();self.closed=False
    def open(self):pass
    def read(self):
        if self.i>=10:self.waiting.set();self.release.wait(1)
        f=Frame(self.i,1000,np.zeros((4,6,3),np.uint8));self.i+=1;return f
    def close(self):self.closed=True
    def info(self):return {'source':'EXAMPLE_ONLY'}

class StreamSourceTest(unittest.TestCase):
    def test_one_slot_drops_backlog_and_never_reuses_consumed_frame(self):
        raw=Burst();s=LatestFrameSource(raw,timeout_seconds=.05,clock_ms=lambda:1000)
        s.open()
        try:
            self.assertTrue(raw.waiting.wait(1));self.assertEqual(s.read().frame_id,9)
            self.assertEqual(s.info()['latest_frame_adapter']['dropped_frames'],9)
            with self.assertRaisesRegex(CameraError,'TIMEOUT'):s.read()
        finally:
            s._stopping=True;raw.release.set();s.close()
        self.assertTrue(raw.closed)
    def test_stale_and_future_host_arrival_rejected(self):
        for now in (999,1501):
            raw=Burst();s=LatestFrameSource(raw,timeout_seconds=.2,clock_ms=lambda:now);s.open()
            try:
                self.assertTrue(raw.waiting.wait(1))
                with self.assertRaisesRegex(CameraError,'STALE_OR_FUTURE'):s.read()
            finally:s._stopping=True;raw.release.set();s.close()
    def test_source_failure_never_returns_prior_slot(self):
        raw=Mock();raw.read.side_effect=RuntimeError('EXAMPLE_ONLY')
        s=LatestFrameSource(raw,timeout_seconds=.2);s.open()
        try:
            with self.assertRaises(CameraError):s.read()
        finally:s.close()
    def test_rtsp_keeps_frame_contract_and_redacts_uri(self):
        c=FakeCapture();s=RTSPSource('rtsp://test_user:EXAMPLE_ONLY@localhost/video',
            capture_factory=lambda uri,timeout:c,clock_ns=lambda:1234000000)
        s.open()
        try:
            f=s.read();self.assertEqual(f.frame_id,0);self.assertEqual(f.timestamp_ms,1234)
            self.assertNotIn('EXAMPLE_ONLY',str(s.info()));self.assertEqual(s.info()['source'],'RTSP')
        finally:s.close()
    def test_rtsp_invalid_uri_and_backend_failure(self):
        with self.assertRaises(ValueError):RTSPSource('file.mp4')
        def fail(*args):raise RuntimeError('secret')
        s=RTSPSource('rtsp://localhost/video',capture_factory=fail)
        with self.assertRaises(CameraError) as e:s.open()
        self.assertNotIn('secret',str(e.exception))
