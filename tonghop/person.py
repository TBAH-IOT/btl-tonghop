from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

NOSE, LEFT_EYE, RIGHT_EYE, LEFT_EAR, RIGHT_EAR = 0, 2, 5, 7, 8
LEFT_SHOULDER, RIGHT_SHOULDER, LEFT_ELBOW, RIGHT_ELBOW = 11, 12, 13, 14
LEFT_WRIST, RIGHT_WRIST, LEFT_HIP, RIGHT_HIP = 15, 16, 23, 24
HEAD_POINTS = tuple(range(0, 11))
SKELETON = ((11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24))


@dataclass(frozen=True)
class Person:
    person_id: int
    bbox: tuple
    keypoints: np.ndarray

    def point(self, index, min_visibility=0.5):
        x, y, visibility = (float(v) for v in self.keypoints[index])
        if not (math.isfinite(x) and math.isfinite(y)) or visibility < min_visibility:
            return None
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            return None
        return x, y

    def head(self, min_visibility=0.5):
        nose = self.point(NOSE, min_visibility)
        if nose is not None:
            return nose
        points = [p for p in (self.point(i, min_visibility) for i in HEAD_POINTS) if p is not None]
        if len(points) < 2:
            return None
        return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)

    def right_wrist(self, min_visibility=0.5):
        return self.point(RIGHT_WRIST, min_visibility)

    def left_wrist(self, min_visibility=0.5):
        return self.point(LEFT_WRIST, min_visibility)


def bbox_from_keypoints(keypoints, min_visibility=0.5, pad_x=0.12, pad_top=0.15, pad_bottom=0.04):
    keypoints = np.asarray(keypoints, dtype=float)
    if keypoints.shape != (33, 3) or not np.isfinite(keypoints).all():
        return None
    visible = keypoints[keypoints[:, 2] >= min_visibility]
    if len(visible) < 5:
        return None
    xs, ys = np.clip(visible[:, 0], 0, 1), np.clip(visible[:, 1], 0, 1)
    x0, x1, y0, y1 = float(xs.min()), float(xs.max()), float(ys.min()), float(ys.max())
    width, height = x1 - x0, y1 - y0
    if width < 0.02 or height < 0.02:
        return None
    nose = keypoints[NOSE]
    shoulders = [keypoints[i] for i in (LEFT_SHOULDER, RIGHT_SHOULDER) if keypoints[i, 2] >= min_visibility]
    if nose[2] >= min_visibility and shoulders:
        neck = sum(float(s[1]) for s in shoulders) / len(shoulders) - float(nose[1])
        if neck > 0:
            y0 = min(y0, float(nose[1]) - 0.9 * neck)
    x0, x1 = x0 - pad_x * width, x1 + pad_x * width
    y0, y1 = y0 - pad_top * height, y1 + pad_bottom * height
    box = (max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1))
    if box[2] - box[0] < 0.02 or box[3] - box[1] < 0.02:
        return None
    return box


def iou(a, b):
    left, top = max(a[0], b[0]), max(a[1], b[1])
    right, bottom = min(a[2], b[2]), min(a[3], b[3])
    if right <= left or bottom <= top:
        return 0.0
    inter = (right - left) * (bottom - top)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


class PersonTracker:
    def __init__(self, min_iou=0.3, gap_ms=400, crossing_iou=0.6):
        self.min_iou, self.gap_ms, self.crossing_iou = min_iou, gap_ms, crossing_iou
        self.tracks = {}
        self.next_id = 1

    def reset(self):
        self.tracks = {}

    def assign(self, boxes, now_ms):
        self.tracks = {k: v for k, v in self.tracks.items() if now_ms - v[1] <= self.gap_ms}
        pairs = sorted(((iou(box, old[0]), index, track_id)
                        for index, box in enumerate(boxes)
                        for track_id, old in self.tracks.items()), reverse=True)
        result, used = {}, set()
        for score, index, track_id in pairs:
            if score < self.min_iou:
                break
            if index in result or track_id in used:
                continue
            result[index] = track_id
            used.add(track_id)
        crossing = set()
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                if iou(boxes[i], boxes[j]) >= self.crossing_iou:
                    crossing.update((i, j))
        ids = []
        for index, box in enumerate(boxes):
            if index in crossing or index not in result:
                if index in crossing and index in result:
                    self.tracks.pop(result[index], None)
                track_id = self.next_id
                self.next_id += 1
            else:
                track_id = result[index]
            self.tracks[track_id] = (box, now_ms)
            ids.append(track_id)
        return ids


class MediaPipePose:
    def __init__(self, model_path, max_people=4, min_detection_confidence=0.5,
                 min_presence_confidence=0.5, min_tracking_confidence=0.5):
        import mediapipe as mp
        self.mp = mp
        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_poses=max_people,
            min_pose_detection_confidence=min_detection_confidence,
            min_pose_presence_confidence=min_presence_confidence,
            min_tracking_confidence=min_tracking_confidence)
        self.landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(options)
        self.timestamp = -1

    def detect(self, frame_bgr, timestamp_ms):
        import cv2
        rgb = np.ascontiguousarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        self.timestamp = max(self.timestamp + 1, int(timestamp_ms))
        result = self.landmarker.detect_for_video(
            self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), self.timestamp)
        poses = []
        for landmarks in result.pose_landmarks or []:
            if len(landmarks) != 33:
                continue
            rows = [(p.x, p.y, 1.0 if p.visibility is None else p.visibility) for p in landmarks]
            array = np.array(rows, dtype=float)
            if np.isfinite(array).all():
                poses.append(array)
        return poses

    def close(self):
        self.landmarker.close()


class PersonDetector:
    def __init__(self, backend, config):
        self.backend = backend
        self.min_visibility = config["min_visibility"]
        self.tracker = PersonTracker(config["track_min_iou"], config["track_gap_ms"], config["crossing_iou"])

    def detect(self, frame_bgr, timestamp_ms):
        found = []
        for keypoints in self.backend.detect(frame_bgr, timestamp_ms):
            box = bbox_from_keypoints(keypoints, self.min_visibility)
            if box is None:
                continue
            if any(iou(box, other[0]) > 0.85 for other in found):
                continue
            found.append((box, keypoints))
        ids = self.tracker.assign([box for box, _ in found], int(timestamp_ms))
        return [Person(person_id, box, keypoints) for person_id, (box, keypoints) in zip(ids, found)]

    def close(self):
        close = getattr(self.backend, "close", None)
        if callable(close):
            close()
