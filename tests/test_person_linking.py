import numpy as np

from helpers import face, hand, person, pose, settings
from tonghop.linking import FaceBox, StableBox, choose_hand, link_faces
from tonghop.person import PersonDetector, PersonTracker, bbox_from_keypoints


def test_bbox_covers_head_and_raised_wrist():
    k = pose(center_x=0.5, head_y=0.3, right_wrist=(0.25, 0.12))
    box = bbox_from_keypoints(k)
    assert box[0] < 0.25 and box[1] < 0.12 and box[2] > 0.62 and box[3] > 0.7
    assert 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1


def test_bbox_rejects_too_few_visible_points():
    k = pose()
    k[:, 2] = 0.1
    assert bbox_from_keypoints(k) is None
    assert bbox_from_keypoints(np.zeros((17, 3))) is None


def test_tracker_keeps_ids_and_resets_on_crossing():
    tracker = PersonTracker(0.3, 400, 0.6)
    a, b = (0.1, 0.1, 0.4, 0.9), (0.6, 0.1, 0.9, 0.9)
    assert tracker.assign([a, b], 0) == [1, 2]
    assert tracker.assign([(0.62, 0.1, 0.92, 0.9), (0.12, 0.1, 0.42, 0.9)], 50) == [2, 1]
    crossed = tracker.assign([(0.3, 0.1, 0.6, 0.9), (0.32, 0.1, 0.62, 0.9)], 100)
    assert set(crossed).isdisjoint({1, 2})


def test_tracker_forgets_after_gap():
    tracker = PersonTracker(0.3, 400, 0.6)
    box = (0.1, 0.1, 0.4, 0.9)
    assert tracker.assign([box], 0) == [1]
    assert tracker.assign([], 200) == []
    assert tracker.assign([box], 350) == [1]
    assert tracker.assign([box], 1000) == [2]


def test_detector_builds_people_from_backend_keypoints():
    class Backend:
        def detect(self, frame, timestamp_ms):
            return [pose(center_x=0.3), pose(center_x=0.75)]
    detector = PersonDetector(Backend(), settings()["person"])
    people = detector.detect(None, 10)
    assert [p.person_id for p in people] == [1, 2]
    assert people[0].right_wrist() is not None


def test_face_links_to_the_person_whose_head_is_inside():
    a, b = person(1, center_x=0.3), person(2, center_x=0.75)
    faces = [FaceBox((7, 0), face(center=(0.3, 0.25)).bbox), FaceBox((8, 0), face(center=(0.75, 0.25)).bbox)]
    links = link_faces(faces, [a, b])
    assert links[(7, 0)][0] is a and links[(8, 0)][0] is b


def test_face_without_body_or_with_two_heads_is_not_linked():
    a, b = person(1, center_x=0.5), person(2, center_x=0.52)
    lonely = FaceBox((1, 0), face(center=(0.1, 0.8)).bbox)
    shared = FaceBox((2, 0), face(center=(0.51, 0.25)).bbox)
    links = link_faces([lonely, shared], [a, b])
    assert links[(1, 0)] == (None, "no_person")
    assert links[(2, 0)] == (None, "ambiguous_person")


def test_right_hand_of_controller_is_chosen():
    target = person(1, center_x=0.5, right_wrist=(0.33, 0.45))
    chosen, reason, _ = choose_hand([hand((0.33, 0.46))], target, [], settings()["hand"], 4 / 3)
    assert chosen is not None and reason == "owner_verified"


def test_hand_of_another_person_is_never_chosen():
    target = person(1, center_x=0.3, right_wrist=(0.13, 0.7))
    other = person(2, center_x=0.7, right_wrist=(0.5, 0.4))
    config = settings()["hand"]
    far = hand((0.5, 0.41))
    assert choose_hand([far], target, [other], config, 4 / 3)[:2] == (None, "hand_near_other_person")
    reaching = hand((0.16, 0.68))
    intruder = person(2, center_x=0.45, right_wrist=(0.17, 0.69))
    assert choose_hand([reaching], target, [intruder], config, 4 / 3)[:2] == (None, "hand_near_other_person")


def test_left_label_low_score_and_missing_wrist_are_rejected():
    target = person(1, center_x=0.5, right_wrist=(0.33, 0.45))
    config = settings()["hand"]
    assert choose_hand([hand((0.33, 0.46), side="Left")], target, [], config)[1] == "side_label_mismatch"
    assert choose_hand([hand((0.33, 0.46), score=0.5)], target, [], config)[1] == "low_handedness_score"
    assert choose_hand([hand((0.9, 0.9), side="Left")], target, [], config)[1] == "hand_missing"
    target.keypoints[16, 2] = 0.1
    chosen, reason, info = choose_hand([hand((0.33, 0.46))], target, [], config)
    assert chosen is not None and info["pose_confirmed"] is False
    assert choose_hand([hand((0.33, 0.46), palm=0.04)], target, [], config)[1] == "hand_too_small_for_controller"


def test_two_right_hands_near_the_wrist_are_ambiguous():
    target = person(1, center_x=0.5, right_wrist=(0.33, 0.45))
    result = choose_hand([hand((0.33, 0.46)), hand((0.34, 0.45))], target, [], settings()["hand"])
    assert result[:2] == (None, "ambiguous_hands")


def test_hand_near_own_left_wrist_is_rejected():
    target = person(1, center_x=0.5, right_wrist=(0.45, 0.5), left_wrist=(0.5, 0.5))
    assert choose_hand([hand((0.5, 0.5))], target, [], settings()["hand"])[1] == "left_hand"


def test_stable_box_only_moves_when_needed():
    stable = StableBox()
    first = stable.update((0.3, 0.2, 0.6, 0.9))
    assert stable.update((0.31, 0.21, 0.6, 0.9)) == first
    assert stable.update((0.05, 0.2, 0.35, 0.9)) != first


def test_small_hand_of_person_behind_is_rejected_even_when_pose_puts_the_wrist_there():
    front = person(1, center_x=0.35, head_y=0.3, size=0.2, right_wrist=(0.72, 0.38))
    config = settings()["hand"]
    behind = hand((0.72, 0.38), palm=0.06)
    chosen, reason, info = choose_hand([behind], front, [], config, 4 / 3)
    assert chosen is None and reason == "hand_too_small_for_controller" and info["scale_ratio"] < 0.7
    own = hand((0.72, 0.38), palm=0.14)
    assert choose_hand([own], front, [], config, 4 / 3)[1] == "owner_verified"


def test_hand_that_fits_another_face_better_is_rejected():
    front = person(1, center_x=0.35, head_y=0.3, size=0.2, right_wrist=(0.72, 0.38))
    config = settings()["hand"]
    back_face = (0.61, 0.29, 0.7423, 0.45)
    borderline = hand((0.72, 0.38), palm=0.094)
    assert choose_hand([borderline], front, [], config, 4 / 3)[1] == "owner_verified"
    assert choose_hand([borderline], front, [], config, 4 / 3, other_faces=[back_face])[1] == "hand_matches_other_face"
    own = hand((0.72, 0.38), palm=0.14)
    assert choose_hand([own], front, [], config, 4 / 3, other_faces=[back_face])[1] == "owner_verified"
    far_face = (0.0, 0.8, 0.05, 0.86)
    assert choose_hand([borderline], front, [], config, 4 / 3, other_faces=[far_face])[1] == "owner_verified"


def test_pose_arm_that_is_too_long_for_the_hand_does_not_confirm_it():
    front = person(1, center_x=0.35, head_y=0.3, size=0.2, right_wrist=(0.72, 0.38))
    chosen, reason, info = choose_hand([hand((0.72, 0.38), palm=0.08)], front, [], settings()["hand"], 4 / 3)
    assert chosen is None and reason == "hand_too_small_for_controller" and info["pose_confirmed"] is False
    near = person(1, center_x=0.5, right_wrist=(0.33, 0.45))
    chosen, reason, info = choose_hand([hand((0.33, 0.46))], near, [], settings()["hand"], 4 / 3)
    assert chosen is not None and info["pose_confirmed"] is True


def test_low_confidence_wrist_from_pose_is_not_trusted():
    target = person(1, center_x=0.5, right_wrist=(0.33, 0.45))
    target.keypoints[16, 2] = 0.6
    chosen, reason, info = choose_hand([hand((0.33, 0.46))], target, [], settings()["hand"])
    assert chosen is not None and info["pose_confirmed"] is False and info["wrist_visibility"] == 0.6


def test_own_writing_hand_wins_over_open_hand_that_pose_points_at():
    front = person(1, center_x=0.35, head_y=0.3, size=0.2, right_wrist=(0.72, 0.38))
    config = settings()["hand"]
    behind = hand((0.72, 0.38), palm=0.094, pose_name="OPEN")
    own = hand((0.55, 0.75), palm=0.11)
    chosen, reason, _ = choose_hand([behind, own], front, [], config, 4 / 3, gestures=["OPEN", "DRAW"])
    assert chosen is own and reason == "owner_verified"
    chosen, reason, _ = choose_hand([behind, own], front, [], config, 4 / 3, gestures=["DRAW", "OPEN"])
    assert chosen is behind
    twin = hand((0.5, 0.75), palm=0.11)
    assert choose_hand([own, twin], front, [], config, 4 / 3, gestures=["DRAW", "DRAW"])[1] == "ambiguous_hands"
    chosen, _, _ = choose_hand([own, twin], front, [], config, 4 / 3, gestures=["DRAW", "DRAW"], sticky=twin)
    assert chosen is twin


def test_hand_lock_follows_one_hand_and_ignores_others():
    from tonghop.linking import HandLock
    lock = HandLock(gap_ms=500, radius=0.25)
    mine = hand((0.4, 0.5))
    lock.set(mine, 0.0)
    moved, intruder = hand((0.43, 0.52)), hand((0.8, 0.3))
    assert lock.match([intruder, moved], 0.05) is moved
    assert lock.match([intruder], 0.1) is None and lock.active
    assert lock.match([hand((0.45, 0.53)), intruder], 0.15) is not intruder
    close_a, close_b = hand((0.46, 0.53)), hand((0.44, 0.53))
    lock.set(hand((0.45, 0.53)), 0.2)
    assert lock.match([close_a, close_b], 0.25) is None and lock.active
    assert lock.match([hand((0.45, 0.53), palm=0.2)], 0.3) is None
    assert lock.match([hand((0.45, 0.53))], 1.0) is None and not lock.active
