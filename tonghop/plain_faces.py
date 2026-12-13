from __future__ import annotations

from .face_gate import FaceState, FaceView


class PlainFaceDetector:
    def __init__(self, model_path, score_threshold=0.8):
        import cv2
        self.detector = cv2.FaceDetectorYN.create(str(model_path), "", (320, 320), score_threshold, 0.3, 50)

    def process(self, image, frame_id, timestamp_ms):
        height, width = image.shape[:2]
        try:
            self.detector.setInputSize((width, height))
            _, rows = self.detector.detect(image)
        except Exception as error:
            return FaceState((), f"{type(error).__name__}: {error}")
        faces = []
        for index, row in enumerate(rows if rows is not None else ()):
            x, y, w, h = (float(v) for v in row[:4])
            x0, y0, x1, y1 = max(0.0, x), max(0.0, y), min(float(width), x + w), min(float(height), y + h)
            if x1 - x0 < 8 or y1 - y0 < 8:
                continue
            faces.append(FaceView((index, 0), (x0 / width, y0 / height, x1 / width, y1 / height),
                                  (int(x0), int(y0), int(x1), int(y1)), "UNKNOWN", "UNKNOWN",
                                  "DEMO_NO_IDENTITY", False, (x1 - x0) * (y1 - y0)))
        return FaceState(tuple(faces), None)
