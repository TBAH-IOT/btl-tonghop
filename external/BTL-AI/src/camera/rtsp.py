"""RTSP source with host-arrival Frame contract and bounded FFmpeg read hints."""
from urllib.parse import urlsplit
from src.camera.webcam import WebcamSource
from src.camera.base import CameraError

class RTSPSource(WebcamSource):
    def __init__(self,url,*,width=640,height=480,fps=30,timeout_ms=2000,capture_factory=None,clock_ns=None):
        if not isinstance(url,str) or urlsplit(url).scheme not in ('rtsp','rtsps') or not urlsplit(url).hostname:
            raise ValueError('An RTSP URI is required; provide credentials via environment')
        if type(timeout_ms) is not int or timeout_ms<1:raise ValueError('timeout_ms must be positive')
        def factory(device,backend):
            import cv2
            try:
                if capture_factory:return capture_factory(url,timeout_ms)
                return cv2.VideoCapture(url,cv2.CAP_FFMPEG,[cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,timeout_ms,cv2.CAP_PROP_READ_TIMEOUT_MSEC,timeout_ms])
            except Exception:raise CameraError('RTSP backend initialization failed; URI redacted') from None
        kwargs={} if clock_ns is None else {'clock_ns':clock_ns}
        super().__init__(device=0,backend='auto',width=width,height=height,fps=fps,capture_factory=factory,**kwargs)
    def info(self):
        result=super().info();result.pop('device',None)
        result.update(source='RTSP',uri='REDACTED',sensor_timestamp='NOT_AVAILABLE',reconnect='DISABLED; new session requires new authentication')
        return result
