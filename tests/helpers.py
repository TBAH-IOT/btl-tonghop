import copy
from types import SimpleNamespace

import numpy as np

from tonghop.face_gate import FaceState, FaceView
from tonghop.person import Person, bbox_from_keypoints
from tonghop.settings import DEFAULTS


def pose(center_x=0.5, head_y=0.25, right_wrist=None, left_wrist=None, size=0.12):
    k = np.zeros((33, 3))
    k[:, 0], k[:, 1], k[:, 2] = center_x, head_y + 3 * size, 0.1
    for i in range(11):
        k[i] = (center_x + (i - 5) * size * 0.04, head_y + (0.02 if i > 8 else 0), 0.95)
    k[0] = (center_x, head_y, 0.99)
    k[11] = (center_x + size, head_y + size * 1.3, 0.95)
    k[12] = (center_x - size, head_y + size * 1.3, 0.95)
    k[13] = (center_x + size * 1.3, head_y + size * 2.6, 0.9)
    k[14] = (center_x - size * 1.3, head_y + size * 2.6, 0.9)
    rw = right_wrist or (center_x - size * 1.4, head_y + size * 3.6)
    lw = left_wrist or (center_x + size * 1.4, head_y + size * 3.6)
    k[16] = (*rw, 0.9)
    k[15] = (*lw, 0.9)
    k[23] = (center_x + size * 0.7, head_y + size * 4.2, 0.8)
    k[24] = (center_x - size * 0.7, head_y + size * 4.2, 0.8)
    return k


def person(person_id=1, **kwargs):
    k = pose(**kwargs)
    return Person(person_id, bbox_from_keypoints(k), k)


def face(key=(1, 0), center=(0.5, 0.25), label="TRUE", identity="xuan_huan", size=0.06, eligible=None):
    box = (center[0] - size, center[1] - size * 1.3, center[0] + size, center[1] + size * 1.3)
    return FaceView(key, box, tuple(int(v * 480) for v in box), label, identity, "TEST",
                    label == "TRUE" if eligible is None else eligible, size * size * 4)


def hand(wrist, tip=None, side="Right", score=0.95, pose_name="DRAW", palm=0.08):
    points = np.tile(np.asarray(wrist, dtype=float), (21, 1))
    for index, offset in ((5, -0.3), (9, 0.0), (13, 0.25), (17, 0.5)):
        points[index] = (wrist[0] + offset * palm, wrist[1] - palm)
    points[8] = tip if tip is not None else (wrist[0], wrist[1] - 0.1)
    return SimpleNamespace(points=points, side=side, score=score, world_points=None, pose=pose_name)


def settings(**overrides):
    result = copy.deepcopy(DEFAULTS)
    for section, values in overrides.items():
        result[section].update(values)
    return result


class Clock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now


class FakeFaceGate:
    def __init__(self):
        self.faces = ()

    def process(self, image, frame_id, timestamp_ms):
        return FaceState(tuple(self.faces), None)


class FakePose:
    def __init__(self):
        self.poses = []

    def detect(self, frame, timestamp_ms):
        return list(self.poses)


class FakeHands:
    def __init__(self):
        self.hands = []
        self.calls = []

    def detect(self, frame, bbox, captured_at):
        self.calls.append(bbox)
        return list(self.hands)


class FakeClassifier:
    def __init__(self, label="S", score=0.99, accepted=True):
        self.label, self.score, self.accepted = label, score, accepted
        self.calibration = {"threshold": 0.95, "margin": 0.9, "checkpoint_sha256": "test"}

    def predict(self, image, include_probabilities=False):
        return {"label": self.label, "score": self.score, "margin": 0.95 if self.accepted else 0.1,
                "accepted": self.accepted, "decision_label": self.label if self.accepted else "UNKNOWN",
                "probabilities": {self.label: self.score}}
