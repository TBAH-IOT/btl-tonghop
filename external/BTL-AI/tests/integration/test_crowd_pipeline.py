"""Real tracker, matcher, temporal and authorization; synthetic detector/PAD inputs."""
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from evaluation.pad_settings import load_optimization
from src.auth.policy import AuthorizationPolicy
from src.config import ROOT, load_config
from src.core.types import FaceDetection, Frame, PADResult, TrackAuthorization
from src.vision.crowd_verdict import classify_frame
from src.vision.pipeline import FacePipeline
from src.vision.track_liveness import TrackLivenessChecker
from src.vision.tracker import FaceTracker


class CrowdPipelineTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(ROOT / 'config/crowd_auth.yaml')
        self.opt = load_optimization(ROOT / 'config/pad_optimization.yaml', 'temporal_negative_latch')
        self.now = 0
        self.faces = [FaceDetection((x, 150., x+50, 210.), .99,
            ((x+10, 165.), (x+40, 165.), (x+25, 180.), (x+15, 195.), (x+35, 195.)), blur_score=100.)
            for x in (60., 300., 530.)]
        self.detector = Mock()
        self.detector.detect.side_effect = lambda image: list(reversed(self.faces)) if self.now % 200 else self.faces
        self.encoder = Mock()
        self.encoder.encode.side_effect = lambda image, face: np.eye(128, dtype=np.float32)[{60.: 0, 300.: 2, 530.: 1}[face.bbox[0]]]
        pad = Mock()
        self.pad = pad
        pad.check.side_effect = lambda image, face: PADResult('SPOOF', .01, 'EXAMPLE_ONLY') if face.bbox[0] == 530 else PADResult('LIVE', .99, 'EXAMPLE_ONLY')
        challenge = Mock()
        self.challenge = challenge
        challenge.observe.return_value = SimpleNamespace(status='PASSED', valid_until_ms=10000,
            prompt='', step_index=7, total_steps=7, reason='EXAMPLE_ONLY_CHALLENGE')
        checker = TrackLivenessChecker(self.config, self.opt, pad=pad,
            challenge_factory=lambda config: challenge, clock_ms=lambda: self.now)
        gallery = {'xuan_huan': np.eye(128, dtype=np.float32)[:1], 'anh_hao': np.eye(128, dtype=np.float32)[1:2]}
        for handle in [patch('src.vision.pipeline.FaceDetector', return_value=self.detector),
                       patch('src.vision.face_recognizer.SFaceEncoder', return_value=self.encoder),
                       patch('src.vision.face_recognizer.load_gallery', return_value=gallery),
                       patch('src.vision.track_liveness.TrackLivenessChecker', return_value=checker)]:
            handle.start()
            self.addCleanup(handle.stop)
        self.pipeline = FacePipeline(self.config, optimization=self.opt)
        self.policy = AuthorizationPolicy(self.config)
        self.isolation = False

    def process(self):
        self.now += 100
        frame = Frame(self.now // 100, self.now, np.zeros((480, 640, 3), np.uint8))
        analysis = self.pipeline.process(frame)
        analysis = replace(analysis, authorizations=self.policy.evaluate(frame.frame_id, frame.timestamp_ms, analysis, now_ms=self.now))
        return analysis, classify_frame(frame, analysis, self.config, now_ms=self.now,
                                        isolate_confirmed_spoof=self.isolation)

    def test_candidate_three_faces_real_member_outsider_and_same_identity_photo(self):
        self.isolation = True
        self.policy = AuthorizationPolicy(self.config, isolate_confirmed_spoof=True)
        self.encoder.encode.side_effect = lambda image, face: np.eye(128, dtype=np.float32)[2 if face.bbox[0] == 300 else 0]
        for _ in range(8):
            analysis, verdicts = self.process()
        labels = {track.bbox[0]: next(v.label for v in verdicts if v.track_id == track.track_id) for track in analysis.tracks}
        self.assertEqual(labels, {60.: 'TRUE', 300.: 'FALSE', 530.: 'SPOOF'})
        self.assertEqual([a.track_id for a in analysis.authorizations if a.can_control], [1])
        # Loss of a reliable negative immediately restores the duplicate lock.
        self.pad.check.side_effect = lambda image, face: PADResult('UNCERTAIN', None, 'LOW_QUALITY') if face.bbox[0] == 530 else PADResult('LIVE', .99, 'EXAMPLE_ONLY')
        analysis, verdicts = self.process()
        self.assertNotIn('TRUE', [v.label for v in verdicts])
        self.assertFalse(any(a.can_control for a in analysis.authorizations))
        self.assertTrue(any(a.safe_stop_required for a in analysis.authorizations))

    def test_four_real_faces_plus_member_photo_never_share_permission(self):
        self.isolation = True
        self.policy = AuthorizationPolicy(self.config, isolate_confirmed_spoof=True)
        positions = (10., 140., 270., 400., 530.)
        self.faces = [replace(self.faces[0], bbox=(x, 150., x+50, 210.)) for x in positions]
        self.encoder.encode.side_effect = lambda image, face: np.eye(128, dtype=np.float32)[
            0 if face.bbox[0] in (10., 530.) else positions.index(face.bbox[0])+1]
        for _ in range(8):
            analysis, verdicts = self.process()
        labels = {track.bbox[0]: next(v.label for v in verdicts if v.track_id == track.track_id)
                  for track in analysis.tracks}
        self.assertEqual(labels, {10.: 'TRUE', 140.: 'FALSE', 270.: 'FALSE', 400.: 'FALSE', 530.: 'SPOOF'})
        self.assertEqual(len([a for a in analysis.authorizations if a.can_control]), 1)
        # Uncertain photo evidence must restore the duplicate-claim lock.
        self.pad.check.side_effect = lambda image, face: PADResult('UNCERTAIN', None, 'LOW_QUALITY') \
            if face.bbox[0] == 530 else PADResult('LIVE', .99, 'EXAMPLE_ONLY')
        analysis, verdicts = self.process()
        self.assertNotIn('TRUE', [v.label for v in verdicts])
        self.assertFalse(any(a.can_control for a in analysis.authorizations))

    def test_500ms_display_recovery_cannot_transfer_member_permission_to_outsider(self):
        self.pipeline.tracker = FaceTracker(replace(self.config.tracker, reacquire_max_ms=500))
        self.faces = self.faces[:1]
        for _ in range(8):
            analysis, verdicts = self.process()
        self.assertEqual(verdicts[0].label, 'TRUE')
        original = analysis.tracks[0]
        face = self.faces[0]
        self.faces = []
        analysis, verdicts = self.process()
        self.assertTrue(any(a.safe_stop_required for a in analysis.authorizations))
        self.now += 200  # Return 400ms after last seen, outside the old 300ms recovery.
        self.faces = [face]
        self.encoder.encode.side_effect = lambda image, detection: np.eye(128, dtype=np.float32)[2]
        analysis, verdicts = self.process()
        recovered = analysis.tracks[0]
        self.assertEqual(recovered.track_id, original.track_id)
        self.assertEqual(recovered.continuity_epoch, original.continuity_epoch+1)
        self.assertEqual(recovered.tracking_status, 'REACQUIRED')
        for _ in range(8):
            analysis, verdicts = self.process()
            self.assertNotIn('TRUE', [v.label for v in verdicts])
            self.assertFalse(any(a.can_control for a in analysis.authorizations))
        self.assertEqual(verdicts[0].label, 'FALSE')

    def test_automatic_labels_without_head_turns_keep_pad_and_duplicate_safety(self):
        self.pipeline.liveness_checker.active_challenge_enabled = False
        self.encoder.encode.side_effect = lambda image, face: np.eye(128, dtype=np.float32)[2 if face.bbox[0] == 300 else 0]

        def automatic_frame():
            self.now += 100
            frame = Frame(self.now//100, self.now, np.zeros((480, 640, 3), np.uint8))
            analysis = self.pipeline.process(frame)
            analysis = replace(analysis, authorizations=tuple(TrackAuthorization(t.track_id, t.continuity_epoch,
                               reason='DISPLAY_ONLY_NO_CONTROL') for t in analysis.tracks))
            verdicts = classify_frame(frame, analysis, self.config, now_ms=self.now,
                                      isolate_confirmed_spoof=True, automatic=True)
            self.assertFalse(any(a.can_control for a in analysis.authorizations))
            self.assertFalse(any(l.prompt or l.valid_until_ms for l in analysis.liveness))
            return verdicts

        for _ in range(8):
            verdicts = automatic_frame()
        self.assertEqual([v.label for v in verdicts], ['TRUE', 'FALSE', 'SPOOF'])
        self.challenge.observe.assert_not_called()
        self.pad.check.side_effect = lambda image, face: PADResult('UNCERTAIN', None, 'LOW_QUALITY') \
            if face.bbox[0] == 530 else PADResult('LIVE', .99, 'EXAMPLE_ONLY')
        self.assertNotIn('TRUE', [v.label for v in automatic_frame()])

    def test_candidate_real_leaves_photo_and_outsider_cannot_inherit_permission(self):
        self.isolation = True
        self.policy = AuthorizationPolicy(self.config, isolate_confirmed_spoof=True)
        self.encoder.encode.side_effect = lambda image, face: np.eye(128, dtype=np.float32)[2 if face.bbox[0] == 300 else 0]
        for _ in range(8):
            self.process()
        self.faces = self.faces[1:]
        for _ in range(3):
            analysis, verdicts = self.process()
            self.assertNotIn('TRUE', [v.label for v in verdicts])
            self.assertFalse(any(a.can_control for a in analysis.authorizations))

    def test_three_faces_keep_true_false_and_spoof_on_the_correct_boxes(self):
        for _ in range(7):
            analysis, verdicts = self.process()
        labels = {track.bbox[0]: next(v.label for v in verdicts if v.track_id == track.track_id) for track in analysis.tracks}
        self.assertEqual(labels, {60.: 'TRUE', 300.: 'FALSE', 530.: 'SPOOF'})
        self.assertEqual(sum(item.can_control for item in analysis.authorizations), 1)

    def test_member_leaves_outsider_cannot_inherit_true(self):
        for _ in range(7):
            self.process()
        self.faces = self.faces[1:]
        for _ in range(3):
            analysis, verdicts = self.process()
            self.assertNotIn('TRUE', [v.label for v in verdicts])
            self.assertFalse(any(a.can_control for a in analysis.authorizations))

    def test_real_member_and_spoof_claim_same_identity_never_transfer_permission(self):
        self.encoder.encode.side_effect = lambda image, face: np.eye(128, dtype=np.float32)[2 if face.bbox[0] == 300 else 0]
        for _ in range(7):
            analysis, verdicts = self.process()
        labels = {track.bbox[0]: next(v.label for v in verdicts if v.track_id == track.track_id) for track in analysis.tracks}
        self.assertEqual(labels[530.], 'SPOOF')
        self.assertNotEqual(labels[60.], 'TRUE')
        self.assertFalse(any(a.can_control for a in analysis.authorizations))

    def test_nonmatch_counter_resets_on_blur(self):
        for _ in range(7):
            self.process()
        self.faces[1] = replace(self.faces[1], quality_status='UNCERTAIN', quality_reasons=('BLUR',))
        analysis, verdicts = self.process()
        outsider = next(t for t in analysis.tracks if t.bbox[0] == 300.)
        identity = next(i for i in analysis.identities if i.track_id == outsider.track_id)
        self.assertEqual(identity.nonmember_stable_frames, 0)
        self.assertEqual(next(v.label for v in verdicts if v.track_id == outsider.track_id), 'UNKNOWN')

    def test_ambiguous_member_tie_is_unknown_and_breaks_nonmatch_stability(self):
        for _ in range(7):
            self.process()
        eye = np.eye(128, dtype=np.float32)
        self.encoder.encode.side_effect = lambda image, face: (eye[0] + eye[1]) / np.sqrt(2) if face.bbox[0] == 300. else eye[0 if face.bbox[0] == 60. else 1]
        analysis, verdicts = self.process()
        outsider = next(track for track in analysis.tracks if track.bbox[0] == 300.)
        identity = next(item for item in analysis.identities if item.track_id == outsider.track_id)
        self.assertEqual(identity.reason, 'INSUFFICIENT_MARGIN')
        self.assertEqual(identity.nonmember_stable_frames, 0)
        self.assertEqual(next(v.label for v in verdicts if v.track_id == outsider.track_id), 'UNKNOWN')
        self.encoder.encode.side_effect = lambda image, face: eye[{60.: 0, 300.: 2, 530.: 1}[face.bbox[0]]]
        analysis, verdicts = self.process()
        identity = next(item for item in analysis.identities if item.track_id == outsider.track_id)
        self.assertEqual(identity.nonmember_stable_frames, 1)
        self.assertNotEqual(next(v.label for v in verdicts if v.track_id == outsider.track_id), 'FALSE')
