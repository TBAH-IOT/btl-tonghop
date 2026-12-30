"""Optional one-slot capture adapter; no synthetic/predicted frames are returned."""
import threading,time,math
from src.camera.base import VideoSource,CameraError

class LatestFrameSource(VideoSource):
    def __init__(self,source,*,timeout_seconds=2.,max_age_ms=500,clock_ms=None):
        if (type(timeout_seconds) not in (int,float) or not math.isfinite(timeout_seconds)
                or timeout_seconds<=0 or type(max_age_ms) is not int or max_age_ms<1):
            raise ValueError('Positive finite timeout and integer age required')
        self.source=source;self.timeout=timeout_seconds;self.max_age=max_age_ms
        self.clock_ms=clock_ms or (lambda:time.monotonic_ns()//1_000_000)
        self._cv=threading.Condition();self._thread=None;self._stopping=False;self._slot=None
        self._error=None;self.dropped=0;self._last_id=None
    def open(self):
        if self._thread is not None:raise CameraError('Latest source already opened')
        self.source.open();self._stopping=False;self._error=None;self._slot=None;self._last_id=None
        self._thread=threading.Thread(target=self._capture,daemon=True);self._thread.start()
    def _capture(self):
        try:
            while not self._stopping:
                frame=self.source.read()
                with self._cv:
                    if self._stopping:break
                    if self._slot is not None:self.dropped+=1
                    self._slot=frame;self._cv.notify_all()
        except BaseException as exc:
            with self._cv:self._error=type(exc).__name__;self._slot=None;self._cv.notify_all()
        finally:
            try:self.source.close()
            except Exception:
                with self._cv:self._error='SOURCE_CLOSE_FAILURE';self._cv.notify_all()
    def read(self):
        if self._thread is None:raise CameraError('Source not opened')
        deadline=time.monotonic()+self.timeout
        with self._cv:
            while self._slot is None and not self._error and not self._stopping:
                remaining=deadline-time.monotonic()
                if remaining<=0:raise CameraError('LATEST_SOURCE_TIMEOUT')
                self._cv.wait(remaining)
            if self._error or self._stopping:raise CameraError('Latest source unavailable: '+str(self._error))
            frame=self._slot;self._slot=None
            if self._last_id is not None and frame.frame_id<=self._last_id:raise CameraError('REPEATED_SOURCE_FRAME_ID')
            self._last_id=frame.frame_id
            age=self.clock_ms()-frame.timestamp_ms
            if not 0<=age<=self.max_age:raise CameraError('STALE_OR_FUTURE_SOURCE_FRAME')
            return frame
    def close(self):
        self._stopping=True
        with self._cv:self._cv.notify_all()
        if self._thread is not None:
            self._thread.join(self.timeout)
            if self._thread.is_alive():raise CameraError('Capture driver still blocked; process must exit, authorization revoked')
            self._thread=None
    def info(self):
        result=self.source.info()
        return dict(result,latest_frame_adapter={'queue_limit':1,'dropped_frames':self.dropped,
            'timestamp':'Host arrival, not camera exposure; does not prove RTSP decoder has no buffering'})
