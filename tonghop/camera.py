from __future__ import annotations

import os
import sys
import threading
import time


class Camera:
    def __init__(self, source, width=640, height=480):
        import cv2
        self.cv2 = cv2
        text = str(source)
        self.is_file = not text.isdigit() and os.path.isfile(text)
        if text.isdigit():
            index = int(text)
            self.capture = cv2.VideoCapture(index, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(index)
            if not self.capture.isOpened() and sys.platform == "win32":
                self.capture = cv2.VideoCapture(index)
            self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        else:
            self.capture = cv2.VideoCapture(text)
        if not self.capture.isOpened():
            raise RuntimeError("Không mở được camera hoặc nguồn video")
        self.capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        fps = self.capture.get(cv2.CAP_PROP_FPS)
        self.interval = 1.0 / fps if self.is_file and fps and fps > 1 else 0.0
        self.lock = threading.Lock()
        self.latest = None
        self.running = True
        self.error = None
        self.thread = threading.Thread(target=self._capture, name="tonghop-camera", daemon=True)
        self.thread.start()

    def _capture(self):
        frame_id = 0
        try:
            while self.running:
                started = time.monotonic()
                ok, frame = self.capture.read()
                if not ok or frame is None:
                    self.error = "Hết video" if self.is_file else "Camera ngừng trả frame"
                    break
                frame_id += 1
                with self.lock:
                    self.latest = (frame_id, time.monotonic(), frame)
                if self.interval:
                    time.sleep(max(0.0, self.interval - (time.monotonic() - started)))
        except Exception as error:
            self.error = f"{type(error).__name__}: {error}"
        finally:
            self.capture.release()
            self.running = False

    def read(self, after_id):
        with self.lock:
            if self.latest is not None and self.latest[0] > after_id:
                return self.latest
            return None

    def close(self):
        self.running = False
        self.thread.join(timeout=2)
