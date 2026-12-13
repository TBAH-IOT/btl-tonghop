from __future__ import annotations

import math
from dataclasses import dataclass

from .person import (LEFT_EAR, LEFT_SHOULDER, LEFT_WRIST, RIGHT_EAR, RIGHT_ELBOW, RIGHT_SHOULDER,
                     RIGHT_WRIST)


@dataclass(frozen=True)
class FaceBox:
    key: tuple
    bbox: tuple


def _center(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def _contains(box, point, margin):
    dx, dy = (box[2] - box[0]) * margin, (box[3] - box[1]) * margin
    return box[0] - dx <= point[0] <= box[2] + dx and box[1] - dy <= point[1] <= box[3] + dy


def link_faces(faces, persons, min_visibility=0.5, margin=0.25, aspect=1.0):
    claims = {face.key: [] for face in faces}
    for person in persons:
        head = person.head(min_visibility)
        if head is None:
            continue
        inside = [face for face in faces if _contains(face.bbox, head, margin)]
        if not inside:
            continue
        if len(inside) > 1:
            ranked = sorted(inside, key=lambda f: math.hypot((_center(f.bbox)[0] - head[0]) * aspect,
                                                           _center(f.bbox)[1] - head[1]))
            first = math.hypot((_center(ranked[0].bbox)[0] - head[0]) * aspect, _center(ranked[0].bbox)[1] - head[1])
            second = math.hypot((_center(ranked[1].bbox)[0] - head[0]) * aspect, _center(ranked[1].bbox)[1] - head[1])
            if first > 0.6 * second:
                for face in inside:
                    claims[face.key].append(None)
                continue
            inside = ranked[:1]
        claims[inside[0].key].append(person)
    links = {}
    for face in faces:
        owners = claims[face.key]
        if len(owners) == 1 and owners[0] is not None:
            links[face.key] = (owners[0], "linked")
        elif not owners:
            links[face.key] = (None, "no_person")
        else:
            links[face.key] = (None, "ambiguous_person")
    return links


def _span(a, b, aspect):
    return math.hypot((float(a[0]) - float(b[0])) * aspect, float(a[1]) - float(b[1]))


def hand_size(hand, aspect=1.0):
    points = hand.points
    return max(_span(points[0], points[9], aspect), 1.2 * _span(points[5], points[17], aspect))


def expected_palm(target, own_face, aspect=1.0, min_visibility=0.5):
    estimates = []
    left, right = target.point(LEFT_SHOULDER, min_visibility), target.point(RIGHT_SHOULDER, min_visibility)
    if left is not None and right is not None:
        estimates.append(0.25 * _span(left, right, aspect))
    left, right = target.point(LEFT_EAR, min_visibility), target.point(RIGHT_EAR, min_visibility)
    if left is not None and right is not None:
        estimates.append(0.62 * _span(left, right, aspect))
    if own_face is not None:
        estimates.append(0.62 * (own_face[2] - own_face[0]) * aspect)
    return max(estimates) if estimates else None


def palm_center(hand, aspect=1.0):
    points = [hand.points[i] for i in (0, 5, 9, 13, 17)]
    return (sum(float(p[0]) for p in points) / 5 * aspect, sum(float(p[1]) for p in points) / 5)


def assess_hand(hand, target, others, config, aspect=1.0, min_visibility=0.5, own_face=None, other_faces=()):
    info = {"scale_ratio": None, "pose_confirmed": False, "score": None}
    base = (float(hand.points[0][0]), float(hand.points[0][1]))
    size = hand_size(hand, aspect)
    x0, y0, x1, y1 = target.bbox
    scale = max(math.hypot((x1 - x0) * aspect, y1 - y0), 1e-6)
    radius = config["owner_wrist_radius"]

    def distance(a, b):
        return _span(a, b, aspect) / scale

    pose_wrist = target.right_wrist(max(min_visibility, config["min_wrist_visibility"]))
    confirmed = False
    if pose_wrist is not None and distance(base, pose_wrist) <= radius:
        elbow = target.point(RIGHT_ELBOW, min_visibility)
        if elbow is not None:
            forearm = _span(elbow, pose_wrist, aspect)
            confirmed = forearm < 1e-6 or size / forearm >= config["min_hand_forearm_ratio"]
    info["pose_confirmed"] = confirmed
    own_distance = distance(base, pose_wrist) if confirmed else None
    if confirmed:
        own_left = target.left_wrist(min_visibility)
        if own_left is not None and distance(base, own_left) < own_distance:
            return False, "left_hand", info
    for other in others:
        for index in (LEFT_WRIST, RIGHT_WRIST):
            point = other.point(index, min_visibility)
            if point is None:
                continue
            d = distance(base, point)
            if d <= (own_distance + config["cross_person_margin"] if confirmed else radius):
                return False, "hand_near_other_person", info
    expected = expected_palm(target, own_face, aspect, min_visibility)
    ratio = None
    if expected:
        ratio = size / expected
        info["scale_ratio"] = ratio
        minimum = config["min_scale_ratio"] if confirmed else config["min_scale_ratio_unconfirmed"]
        if ratio < minimum:
            return False, "hand_too_small_for_controller", info
        if ratio > config["max_scale_ratio"]:
            return False, "hand_too_large_for_controller", info
    elif not confirmed:
        return False, "no_scale_reference", info
    if not confirmed:
        left = target.point(LEFT_SHOULDER, min_visibility)
        right = target.point(RIGHT_SHOULDER, min_visibility)
        if left is not None and right is not None:
            if _span(base, right, aspect) > config["reach_shoulder_widths"] * _span(left, right, aspect):
                return False, "hand_out_of_reach", info
        elif own_face is not None:
            center = ((own_face[0] + own_face[2]) / 2, (own_face[1] + own_face[3]) / 2)
            if _span(base, center, aspect) > config["other_face_reach"] * (own_face[2] - own_face[0]) * aspect:
                return False, "hand_out_of_reach", info
    typical = config["typical_scale_ratio"]
    own_fit = abs(math.log(max(ratio, 1e-6) / typical)) if ratio is not None else None
    for face in other_faces:
        width = (face[2] - face[0]) * aspect
        if width <= 0 or size <= 0:
            continue
        center = ((face[0] + face[2]) / 2, (face[1] + face[3]) / 2)
        if _span(base, center, aspect) > config["other_face_reach"] * width:
            continue
        fit = abs(math.log(size / (0.62 * width) / typical))
        if own_fit is None or fit + config["other_face_margin"] < own_fit:
            return False, "hand_matches_other_face", info
    info["score"] = (own_fit or 0.0) + (0.0 if confirmed else config["unconfirmed_penalty"])
    return True, "owner_verified", info


def choose_hand(hands, target, others, config, aspect=1.0, min_visibility=0.5, own_face=None, other_faces=(),
                gestures=None, sticky=None):
    info = {"scale_ratio": None, "pose_confirmed": None, "score": None, "candidates": 0,
            "wrist_visibility": float(target.keypoints[RIGHT_WRIST][2])}
    pose_wrist = target.right_wrist(max(min_visibility, config["min_wrist_visibility"]))
    x0, y0, x1, y1 = target.bbox
    scale = max(math.hypot((x1 - x0) * aspect, y1 - y0), 1e-6)
    accepted, rejected, wrong_side, low_score = [], [], False, False
    for index, hand in enumerate(hands):
        base = (float(hand.points[0][0]), float(hand.points[0][1]))
        near = pose_wrist is not None and _span(base, pose_wrist, aspect) / scale <= config["owner_wrist_radius"]
        if hand.side != config["expected_side"]:
            wrong_side = wrong_side or near
            continue
        if hand.score < config["min_handedness_score"]:
            low_score = True
            continue
        ok, reason, detail = assess_hand(hand, target, others, config, aspect, min_visibility, own_face, other_faces)
        if ok:
            drawing = gestures is not None and gestures[index] == "DRAW"
            accepted.append(((0 if drawing else 1, 0 if hand is sticky else 1), detail["score"], hand, detail))
        else:
            rejected.append((reason, detail))
    info["candidates"] = len(accepted)
    if not accepted:
        if rejected:
            info.update(rejected[0][1])
            return None, rejected[0][0], info
        if wrong_side:
            own_left = target.left_wrist(min_visibility)
            if own_left is None or _span(own_left, pose_wrist, aspect) / scale > config["owner_wrist_radius"]:
                return None, "side_label_mismatch", info
        return None, "low_handedness_score" if low_score else "hand_missing", info
    accepted.sort(key=lambda item: (item[0], item[1]))
    best = accepted[0]
    if len(accepted) > 1:
        second = accepted[1]
        if second[0] == best[0] and second[1] - best[1] < config["score_ambiguity_margin"]:
            return None, "ambiguous_hands", info
    info.update(best[3])
    return best[2], "owner_verified", info


class HandLock:
    def __init__(self, gap_ms=500, radius=0.25, ambiguity=0.04):
        self.gap, self.radius, self.ambiguity = gap_ms / 1000, radius, ambiguity
        self.center = None
        self.size = None
        self.seen = None

    @property
    def active(self):
        return self.center is not None

    def clear(self):
        self.center = self.size = self.seen = None

    def set(self, hand, now, aspect=1.0):
        self.center, self.size, self.seen = palm_center(hand, aspect), hand_size(hand, aspect), now

    def match(self, hands, now, aspect=1.0):
        if not self.active:
            return None
        if now - self.seen > self.gap:
            self.clear()
            return None
        ranked = []
        for hand in hands:
            size = hand_size(hand, aspect)
            if self.size > 0 and not 0.55 <= size / self.size <= 1.8:
                continue
            center = palm_center(hand, aspect)
            d = math.hypot(center[0] - self.center[0], center[1] - self.center[1])
            if d <= self.radius:
                ranked.append((d, hand))
        if not ranked:
            return None
        ranked.sort(key=lambda item: item[0])
        if len(ranked) > 1 and ranked[1][0] - ranked[0][0] < self.ambiguity:
            return None
        hand = ranked[0][1]
        size = hand_size(hand, aspect)
        self.center, self.seen = palm_center(hand, aspect), now
        self.size = 0.7 * self.size + 0.3 * size
        return hand


class StableBox:
    def __init__(self, pad=0.12, pad_top=0.15, shrink_ratio=1.8):
        self.pad, self.pad_top, self.shrink_ratio = pad, pad_top, shrink_ratio
        self.box = None

    def reset(self):
        self.box = None

    def _padded(self, box):
        width, height = box[2] - box[0], box[3] - box[1]
        return (max(0.0, box[0] - self.pad * width), max(0.0, box[1] - self.pad_top * height),
                min(1.0, box[2] + self.pad * width), min(1.0, box[3] + self.pad * height))

    def update(self, box):
        padded = self._padded(box)
        current = self.box
        if current is not None:
            inside = (current[0] <= box[0] and current[1] <= box[1]
                      and current[2] >= box[2] and current[3] >= box[3])
            area = (current[2] - current[0]) * (current[3] - current[1])
            wanted = (padded[2] - padded[0]) * (padded[3] - padded[1])
            if inside and area <= self.shrink_ratio * wanted:
                return current
        self.box = padded
        return padded
