"""Real challenge/policy with numeric poses and realistic inference delay."""
from dataclasses import replace
import unittest
from unittest.mock import Mock

import numpy as np

from evaluation.pad_settings import load_optimization
from src.auth.policy import AuthorizationPolicy
from src.config import ROOT, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, PADResult, TrackIdentity
from src.vision.active_challenge import ActiveChallenge
from src.vision.crowd_verdict import classify_frame
from src.vision.track_liveness import TrackLivenessChecker


class ChallengeDeadlineTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(ROOT / 'config/crowd_auth.yaml')
        self.optimization = load_optimization(ROOT / 'config/pad_optimization.yaml', 'temporal_negative_latch')
        self.pad = Mock()
        self.pad.check.return_value = PADResult('LIVE', .99, 'EXAMPLE_ONLY')
        self.now = 0
        self.delay = 42
        self.source_ms = 0
        self.last_pose = 'CENTER'
        self.checker = TrackLivenessChecker(self.config, self.optimization, pad=self.pad,
            challenge_factory=lambda config: ActiveChallenge(config, chooser=lambda choices: 'LEFT'),
            clock_ms=lambda: self.now)
        self.policy = AuthorizationPolicy(self.config)

    def observation(self, pose='CENTER', *, step=100, evaluate=True):
        self.source_ms += step
        self.now = self.source_ms + self.delay
        nose = {'CENTER': 140., 'LEFT': 132., 'RIGHT': 148.}[pose]
        face = FaceDetection((100., 100., 180., 190.), .99,
            ((120., 120.), (160., 120.), (nose, 140.), (125., 170.), (155., 170.)), blur_score=100.)
        frame = Frame(self.source_ms, self.source_ms, np.zeros((480, 640, 3), np.uint8))
        track = FaceTrack(1, face.bbox, .99, 'GOOD', (), frame.timestamp_ms)
        identity = TrackIdentity(1, 0, 'xuan_huan', .99, 'MATCHED', 5)
        live = self.checker.evaluate(frame, [face], [track], [identity])
        analysis = FaceAnalysis((face,), (track,), (identity,), stage=4, liveness=live)
        if evaluate:
            analysis = replace(analysis, authorizations=self.policy.evaluate(frame.frame_id, frame.timestamp_ms, analysis, now_ms=self.now))
        return frame, analysis

    def complete_challenge(self):
        for pose in ('CENTER', 'LEFT', 'CENTER', 'LEFT', 'CENTER', 'LEFT', 'CENTER'):
            for _ in range(4):
                frame, analysis = self.observation(pose)
        return frame, analysis

    def test_42ms_inference_delay_cannot_make_a_real_passed_challenge_invalid(self):
        frame, analysis = self.complete_challenge()
        self.assertEqual(analysis.liveness[0].challenge_status, 'PASSED')
        self.assertEqual(analysis.liveness[0].valid_until_ms, frame.timestamp_ms + self.config.challenge.valid_for_ms)
        self.assertEqual(analysis.authorizations[0].auth_status, 'VERIFIED')
        self.assertEqual(classify_frame(frame, analysis, self.config, now_ms=self.now)[0].label, 'TRUE')
        _, following = self.observation()
        self.assertTrue(following.authorizations[0].can_control)

    def test_deadline_does_not_slide_with_variable_processing_delay(self):
        frame, analysis = self.complete_challenge()
        deadline = analysis.liveness[0].valid_until_ms
        for delay in (42, 100, 50, 200):
            self.delay = delay
            _, analysis = self.observation(step=300)
            self.assertEqual(analysis.liveness[0].valid_until_ms, deadline)
            self.assertLessEqual(deadline, frame.timestamp_ms + self.config.challenge.valid_for_ms)

    def test_source_validity_expires_during_inference_without_crashing_or_granting(self):
        frame, analysis = self.complete_challenge()
        deadline = analysis.liveness[0].valid_until_ms
        while self.source_ms + 100 < deadline - self.delay:
            self.observation()
        frame, analysis = self.observation(step=deadline - self.delay - self.source_ms)
        self.assertEqual(self.now, deadline)
        self.assertNotEqual(analysis.liveness[0].status, 'LIVE')
        self.assertEqual(analysis.liveness[0].challenge_status, 'EXPIRED')
        self.assertFalse(analysis.authorizations[0].can_control)

    def test_policy_still_rejects_an_inflated_deadline(self):
        frame, analysis = self.complete_challenge()
        following, result = self.observation(evaluate=False)
        bad = replace(result.liveness[0], valid_until_ms=following.timestamp_ms + self.config.challenge.valid_for_ms + 1)
        result = replace(result, liveness=(bad,))
        auth = self.policy.evaluate(following.frame_id, following.timestamp_ms, result, now_ms=self.now)
        self.assertEqual(auth[0].reason, 'INVALID_LIVENESS_DEADLINE')
        self.assertFalse(auth[0].can_control)

    def test_spoof_after_pass_keeps_veto_and_revokes_permission(self):
        self.complete_challenge()
        self.observation()
        self.pad.check.return_value = PADResult('SPOOF', .01, 'EXAMPLE_ONLY')
        frame, result = self.observation()
        self.assertTrue(result.liveness[0].pad_spoof_veto)
        self.assertNotEqual(classify_frame(frame, result, self.config, now_ms=self.now)[0].label, 'TRUE')
        self.assertFalse(result.authorizations[0].can_control)
