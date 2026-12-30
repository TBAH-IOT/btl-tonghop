"""Deterministic pose/timestamp scenarios; no person, image, model or camera."""

from dataclasses import FrozenInstanceError, replace
import unittest
from unittest.mock import Mock, patch

from src.config import ChallengeConfig
from src.core.types import FaceDetection
from src.vision.active_challenge import ActiveChallenge


def face(pose="CENTER", **kwargs):
    nose = {"CENTER": 20., "LEFT": 14., "RIGHT": 26., "TRANSITION": 22.}[pose]
    return FaceDetection((0., 0., 50., 60.), .99,
                         ((10., 20.), (30., 20.), (nose, 32.), (15., 45.), (25., 45.)),
                         **kwargs)


class ActiveChallengeTests(unittest.TestCase):
    def setUp(self):
        self.config = ChallengeConfig(hold_frames=3, hold_ms=200, step_timeout_ms=1000,
                                      session_timeout_ms=6000, max_observation_gap_ms=300,
                                      valid_for_ms=500)
        self.turns = ("LEFT", "RIGHT", "LEFT")
        self.chooser = Mock(side_effect=self.turns)
        self.challenge = ActiveChallenge(self.config, self.chooser)
        self.now = 0

    def hold(self, pose):
        results = []
        for _ in range(3):
            results.append(self.challenge.observe(face(pose), self.now))
            self.now += 100
        return results

    def pass_challenge(self):
        steps = ("CENTER", "LEFT", "CENTER", "RIGHT", "CENTER", "LEFT", "CENTER")
        results = [self.hold(pose)[-1] for pose in steps]
        self.assertEqual(results[-1].status, "PASSED")
        return results[-1]

    def test_random_seven_step_sequence_reveals_only_current_prompt(self):
        expected = ("LEFT", "CENTER", "RIGHT", "CENTER", "LEFT", "CENTER", "")
        for index, (pose, next_prompt) in enumerate(zip(
            ("CENTER", "LEFT", "CENTER", "RIGHT", "CENTER", "LEFT", "CENTER"), expected
        )):
            results = self.hold(pose)
            self.assertEqual(results[0].step_index, index)
            self.assertEqual(results[1].step_index, index)
            self.assertEqual(results[-1].step_index, index + 1)
            self.assertEqual(results[-1].prompt, next_prompt)
            self.assertEqual(results[-1].total_steps, 7)
            self.assertEqual(results[-1].status, "PASSED" if index == 6 else "ACTIVE")
        self.assertEqual(self.chooser.call_count, 3)
        self.chooser.assert_called_with(("LEFT", "RIGHT"))
        self.assertFalse(hasattr(results[-1], "sequence"))
        with self.assertRaises(FrozenInstanceError):
            results[-1].status = "PASSED"

    def test_default_chooser_is_secrets_choice(self):
        with patch("src.vision.active_challenge.secrets.choice", return_value="RIGHT") as choose:
            challenge = ActiveChallenge(self.config)
        for timestamp in (0, 100, 200):
            result = challenge.observe(face(), timestamp)
        self.assertEqual(result.prompt, "RIGHT")
        self.assertEqual(choose.call_count, 3)

    def test_static_center_photo_or_no_action_never_passes(self):
        statuses = []
        for timestamp in range(0, 1501, 100):
            result = self.challenge.observe(face(), timestamp)
            statuses.append(result.status)
        self.assertNotIn("PASSED", statuses)
        self.assertEqual(result.status, "FAILED")
        self.assertEqual(result.reason, "STEP_TIMEOUT")
        self.assertEqual(result.prompt, "")

    def test_initial_turn_cannot_skip_initial_center(self):
        for timestamp in range(0, 1001, 100):
            result = self.challenge.observe(face("LEFT"), timestamp)
        self.assertEqual(result.status, "FAILED")
        self.assertEqual(result.step_index, 0)

    def test_wrong_order_and_old_target_reset_hold_without_immediate_failure(self):
        self.hold("CENTER")
        self.assertEqual(self.hold("RIGHT")[-1].step_index, 1)
        completed = self.hold("LEFT")[-1]
        self.assertEqual(completed.prompt, "CENTER")
        old_target = self.challenge.observe(face("LEFT"), self.now)
        self.now += 100
        self.assertEqual(old_target.status, "ACTIVE")
        self.assertEqual(old_target.reason, "WAITING_FOR_POSE")
        self.assertEqual(old_target.step_index, 2)
        self.assertEqual(self.hold("CENTER")[-1].step_index, 3)

    def test_both_frame_count_and_elapsed_hold_are_required(self):
        for timestamp in (0, 10, 20):
            result = self.challenge.observe(face(), timestamp)
        self.assertEqual(result.step_index, 0)
        self.assertEqual(self.challenge.observe(face(), 200).step_index, 1)
        other = ActiveChallenge(replace(self.config, hold_frames=4), lambda _: "LEFT")
        for timestamp in (0, 100, 200):
            result = other.observe(face(), timestamp)
        self.assertEqual(result.step_index, 0)
        self.assertEqual(other.observe(face(), 300).step_index, 1)

    def test_wrong_pose_breaks_a_partially_completed_hold(self):
        self.challenge.observe(face(), 0)
        self.challenge.observe(face(), 100)
        self.challenge.observe(face("TRANSITION"), 150)
        for timestamp in (200, 300):
            self.assertEqual(self.challenge.observe(face(), timestamp).step_index, 0)
        self.assertEqual(self.challenge.observe(face(), 400).step_index, 1)

    def test_duplicate_timestamp_cannot_add_frames_or_start_next_step(self):
        first = self.challenge.observe(face(), 0)
        for _ in range(5):
            duplicate = self.challenge.observe(face(), 0)
        self.assertEqual(duplicate.step_index, first.step_index)
        self.assertEqual(duplicate.reason, "DUPLICATE_TIMESTAMP")
        self.challenge.observe(face(), 100)
        advanced = self.challenge.observe(face(), 200)
        self.assertEqual(advanced.prompt, "LEFT")
        for _ in range(5):
            self.assertEqual(self.challenge.observe(face("LEFT"), 200).step_index, 1)
        self.assertEqual(self.challenge.observe(face("LEFT"), 300).step_index, 1)
        self.assertEqual(self.challenge.observe(face("LEFT"), 400).step_index, 1)
        self.assertEqual(self.challenge.observe(face("LEFT"), 500).step_index, 2)

    def test_session_and_step_deadlines_cannot_be_reset_by_wrong_poses(self):
        short = ActiveChallenge(replace(self.config, session_timeout_ms=1000), lambda _: "LEFT")
        steps = ("CENTER", "CENTER", "CENTER", "LEFT", "LEFT", "LEFT", "CENTER", "CENTER", "CENTER", "LEFT", "LEFT")
        for timestamp, pose in enumerate(steps):
            result = short.observe(face(pose), timestamp * 100)
        self.assertEqual(result.status, "FAILED")
        self.assertEqual(result.reason, "SESSION_TIMEOUT")
        for timestamp in range(0, 1001, 100):
            result = self.challenge.observe(face("RIGHT"), timestamp)
        self.assertEqual(result.reason, "STEP_TIMEOUT")

    def test_pass_ttl_is_fixed_and_expires_at_exact_deadline(self):
        result = self.pass_challenge()
        deadline = result.valid_until_ms
        while self.now < deadline:
            still_passed = self.challenge.observe(face(), self.now)
            self.assertEqual(still_passed.status, "PASSED")
            self.assertEqual(still_passed.valid_until_ms, deadline)
            self.now += 100
        expired = self.challenge.observe(face(), deadline)
        self.assertEqual(expired.status, "EXPIRED")
        self.assertEqual(expired.prompt, "")
        self.assertIsNone(expired.valid_until_ms)
        self.assertEqual(self.challenge.observe(face(), deadline + 1), expired)

    def test_quality_invalid_landmarks_and_missing_detection_fail_immediately(self):
        malformed = [
            face(quality_status="UNCERTAIN", quality_reasons=("BLUR",)),
            replace(face(), landmarks=()), replace(face(), landmarks=((10., 20.),) * 5),
            replace(face(), landmarks=((10., 20.), (30., 20.), (float("nan"), 30.), (15., 45.), (25., 45.))),
            None,
        ]
        for detection in malformed:
            with self.subTest(detection=detection):
                challenge = ActiveChallenge(self.config, lambda _: "LEFT")
                result = challenge.observe(detection, 0)
                self.assertEqual(result.status, "FAILED")
                self.assertEqual(result.prompt, "")
                self.assertIsNone(result.valid_until_ms)
                self.assertEqual(challenge.observe(face(), 100), result)

    def test_gap_nonmonotonic_and_invalid_timestamps_fail(self):
        for timestamp, reason in ((301, "OBSERVATION_GAP"), (-1, "INVALID_TIMESTAMP"),
                                  (True, "INVALID_TIMESTAMP"), (1.0, "INVALID_TIMESTAMP")):
            with self.subTest(timestamp=timestamp):
                challenge = ActiveChallenge(self.config, lambda _: "LEFT")
                challenge.observe(face(), 0)
                self.assertEqual(challenge.observe(face(), timestamp).reason, reason)
        self.challenge.observe(face(), 100)
        result = self.challenge.observe(face(), 99)
        self.assertEqual(result.status, "FAILED")
        self.assertEqual(result.reason, "NON_MONOTONIC_TIMESTAMP")

    def test_pass_still_fails_on_quality_gap_timestamp_or_landmark_error(self):
        for fault in ("quality", "gap", "timestamp", "landmarks"):
            with self.subTest(fault=fault):
                self.setUp()
                passed = self.pass_challenge()
                timestamp = self.now
                detection = face()
                if fault == "quality":
                    detection = face(quality_status="UNCERTAIN")
                elif fault == "gap":
                    timestamp = self.now - 100 + self.config.max_observation_gap_ms + 1
                elif fault == "timestamp":
                    timestamp = self.now - 101
                else:
                    detection = replace(face(), landmarks=())
                self.assertLess(timestamp, passed.valid_until_ms)
                result = self.challenge.observe(detection, timestamp)
                self.assertEqual(result.status, "FAILED")
                self.assertIsNone(result.valid_until_ms)

    def test_invalid_configuration_or_chooser_is_rejected(self):
        for changes in ({"turns": 0}, {"hold_frames": True}, {"hold_ms": 0},
                        {"center_threshold": .15}, {"turn_threshold": float("nan")},
                        {"hold_ms": 1000}, {"session_timeout_ms": 900},
                        {"max_observation_gap_ms": 0}, {"retry_cooldown_ms": -1}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ActiveChallenge(replace(self.config, **changes))
        for chooser in (42, lambda _: "CENTER"):
            with self.subTest(chooser=chooser), self.assertRaises(ValueError):
                ActiveChallenge(self.config, chooser)


if __name__ == "__main__":
    unittest.main()
