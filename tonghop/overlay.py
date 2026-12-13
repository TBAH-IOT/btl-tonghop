from __future__ import annotations

from .person import RIGHT_WRIST, SKELETON

COLORS = {"TRUE": (60, 200, 60), "FALSE": (50, 50, 230), "SPOOF": (50, 50, 230),
          "PENDING": (0, 200, 240), "UNKNOWN": (160, 160, 160)}
HAND_LINES = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
              (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17))


def _label(cv2, image, text, x, y, color):
    (width, height), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    y = max(height + 6, y)
    x = max(0, min(x, image.shape[1] - width - 6))
    cv2.rectangle(image, (x, y - height - 6), (x + width + 6, y), color, -1)
    cv2.putText(image, text, (x + 3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (15, 15, 15), 1, cv2.LINE_AA)


def draw(frame, view):
    import cv2
    mirror = bool(view.get("mirror"))
    image = cv2.flip(frame, 1) if mirror else frame.copy()
    height, width = image.shape[:2]

    def px(x, y):
        x = 1.0 - x if mirror else x
        return int(round(x * (width - 1))), int(round(y * (height - 1)))

    def box(b):
        (x0, y0), (x1, y1) = px(b[0], b[1]), px(b[2], b[3])
        return (min(x0, x1), y0), (max(x0, x1), y1)

    grant = view.get("grant")
    controller = getattr(grant, "person", None)
    for person in view.get("persons", ()):
        top_left, bottom_right = box(person.bbox)
        if person is controller:
            cv2.rectangle(image, top_left, bottom_right, (60, 200, 60), 3)
            _label(cv2, image, f"NGUOI DIEU KHIEN: {grant.identity}", top_left[0], top_left[1], (60, 200, 60))
            for a, b in SKELETON:
                if person.keypoints[a][2] >= 0.5 and person.keypoints[b][2] >= 0.5:
                    cv2.line(image, px(*person.keypoints[a][:2]), px(*person.keypoints[b][:2]), (60, 200, 60), 1, cv2.LINE_AA)
            if person.keypoints[RIGHT_WRIST][2] >= 0.5:
                cv2.circle(image, px(*person.keypoints[RIGHT_WRIST][:2]), 9, (255, 220, 0), 2, cv2.LINE_AA)
        else:
            cv2.rectangle(image, top_left, bottom_right, (170, 170, 170), 1)
            _label(cv2, image, f"Nguoi {person.person_id}", top_left[0], top_left[1], (170, 170, 170))
    crop = view.get("crop")
    if crop is not None:
        top_left, bottom_right = box(crop)
        cv2.rectangle(image, top_left, bottom_right, (255, 160, 60), 1)
    for face in view.get("faces", ()):
        color = COLORS.get(face.label, (160, 160, 160))
        top_left, bottom_right = box(face.bbox)
        cv2.rectangle(image, top_left, bottom_right, color, 2)
        name = face.identity if face.identity != "UNKNOWN" else ""
        _label(cv2, image, f"{face.label} {name}".strip(), top_left[0], bottom_right[1] + 20, color)
    selected = view.get("selected")
    for hand in view.get("hands", ()):
        chosen = hand is selected
        color = (60, 200, 60) if chosen else (150, 150, 150)
        points = [px(float(p[0]), float(p[1])) for p in hand.points]
        for a, b in HAND_LINES:
            cv2.line(image, points[a], points[b], color, 1, cv2.LINE_AA)
        if chosen:
            cv2.circle(image, points[8], 8, (0, 255, 255) if view.get("ink") else (0, 180, 255), -1, cv2.LINE_AA)
    strokes = view.get("strokes") or []
    stroke_color = (255, 255, 255) if view.get("recorder_state") != "REVIEW" else (120, 255, 120)
    for stroke in strokes:
        points = [(int(round(x * height)), int(round(y * height))) for x, y in stroke]
        for a, b in zip(points, points[1:]):
            cv2.line(image, a, b, (20, 20, 20), 7, cv2.LINE_AA)
        for a, b in zip(points, points[1:]):
            cv2.line(image, a, b, stroke_color, 3, cv2.LINE_AA)
        if len(points) == 1:
            cv2.circle(image, points[0], 3, stroke_color, -1, cv2.LINE_AA)
    return image
