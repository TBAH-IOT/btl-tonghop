"""Adversarial metadata checks; these are not real presentation trials."""
from dataclasses import replace
import unittest

from src.auth.negative_evidence import current_spoof_keys
from src.auth.policy import AuthorizationPolicy
from src.config import ROOT, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, TrackIdentity, TrackLiveness
from src.vision.crowd_verdict import classify_frame


class SpoofIsolationTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(ROOT / 'config/crowd_auth.yaml')
        self.faces = tuple(FaceDetection((x, 100., x+50, 170.), .99) for x in (50., 400.))
        self.tracks = tuple(FaceTrack(i, f.bbox, .99, 'GOOD', (), 1000) for i, f in enumerate(self.faces, 1))
        self.ids = tuple(TrackIdentity(i, 0, 'xuan_huan', .99, 'MATCHED', 5) for i in (1, 2))
        self.real = TrackLiveness(1, 0, status='LIVE', passive_status='LIVE', live_score=.99,
            challenge_status='PASSED', step_index=7, total_steps=7, valid_until_ms=9000,
            pad_temporal_status='LIVE', pad_valid_until_ms=1400)
        self.spoof = TrackLiveness(2, 0, status='SPOOF', passive_status='SPOOF', live_score=.01,
            challenge_status='CANCELLED', reason='SUSTAINED_SPOOF', pad_temporal_status='SPOOF',
            pad_spoof_veto=True, pad_valid_until_ms=1400)
        self.analysis = FaceAnalysis(self.faces, self.tracks, self.ids, stage=4,
                                    liveness=(self.real, self.spoof))

    def keys(self, **changes):
        return current_spoof_keys(replace(self.analysis, **changes), self.cfg, timestamp_ms=1000, now_ms=1000)

    def evaluate(self, analysis=None, *, candidate=True):
        analysis = analysis or self.analysis
        policy = AuthorizationPolicy(self.cfg, isolate_confirmed_spoof=candidate)
        auth = policy.evaluate(10, 1000, analysis, now_ms=1000)
        labeled = classify_frame(Frame(10, 1000, None), replace(analysis, authorizations=auth),
                                 self.cfg, now_ms=1000, isolate_confirmed_spoof=candidate)
        return auth, labeled

    def test_only_candidate_isolates_current_sustained_spoof_claim(self):
        self.assertEqual(self.keys(), {(2, 0)})
        old, labels = self.evaluate(candidate=False)
        self.assertEqual(old[0].reason, 'IDENTITY_COLLISION')
        self.assertEqual([v.label for v in labels], ['UNKNOWN', 'SPOOF'])
        auth, labels = self.evaluate()
        self.assertEqual([v.label for v in labels], ['TRUE', 'SPOOF'])
        self.assertEqual(auth[0].auth_status, 'VERIFIED')
        self.assertFalse(auth[1].can_control)

    def test_spoof_claim_does_not_substitute_for_real_challenge(self):
        pending = replace(self.real, status='UNCERTAIN', challenge_status='ACTIVE', prompt='CENTER',
                          valid_until_ms=None, step_index=0)
        auth, labels = self.evaluate(replace(self.analysis, liveness=(pending, self.spoof)))
        self.assertEqual(auth[0].auth_status, 'CHALLENGE')
        self.assertEqual([v.label for v in labels], ['PENDING', 'SPOOF'])
        self.assertFalse(any(a.can_control for a in auth))

    def test_unreliable_negative_never_removes_duplicate_claim(self):
        mutations = [dict(status='UNCERTAIN'), dict(passive_status='UNCERTAIN', live_score=.5),
            dict(live_score=.99), dict(live_score=None), dict(live_score=float('nan')),
            dict(pad_temporal_status='UNKNOWN'), dict(pad_spoof_veto=False), dict(pad_spoof_veto=1),
            dict(reason='CONFLICTING_PAD_EVIDENCE'), dict(pad_valid_until_ms=1000),
            dict(pad_valid_until_ms=100000), dict(pad_valid_until_ms=True),
            dict(challenge_status='PASSED'), dict(valid_until_ms=9000), dict(prompt='CENTER'),
            dict(step_index=1), dict(total_steps=7), dict(continuity_epoch=1)]
        for fields in mutations:
            with self.subTest(fields=fields):
                self.assertFalse(self.keys(liveness=(self.real, replace(self.spoof, **fields))))

    def test_negative_requires_current_good_unique_face_association(self):
        for changed in [replace(self.tracks[1], tracking_status='REACQUIRED'),
                        replace(self.tracks[1], last_seen_ms=999),
                        replace(self.tracks[1], quality_status='UNCERTAIN'),
                        replace(self.tracks[1], quality_reasons=('BLUR',)),
                        replace(self.tracks[1], confidence=.8)]:
            self.assertFalse(self.keys(tracks=(self.tracks[0], changed)))
        self.assertFalse(self.keys(detections=(self.faces[0],)))
        self.assertFalse(self.keys(detections=(*self.faces, self.faces[1])))
        self.assertFalse(self.keys(tracks=(*self.tracks, self.tracks[1])))
        self.assertFalse(self.keys(identities=(*self.ids, self.ids[1])))
        self.assertFalse(self.keys(liveness=(self.real,)))
        self.assertFalse(current_spoof_keys(self.analysis, self.cfg, timestamp_ms=1000, now_ms=1501))

    def test_uncertain_negative_keeps_both_claims_locked(self):
        for negative in [replace(self.spoof, live_score=None, passive_status='UNCERTAIN'),
                         replace(self.spoof, pad_valid_until_ms=1000),
                         replace(self.spoof, reason='LOW_QUALITY')]:
            auth, labels = self.evaluate(replace(self.analysis, liveness=(self.real, negative)))
            self.assertEqual(auth[0].reason, 'IDENTITY_COLLISION')
            self.assertFalse(any(a.can_control for a in auth))
            self.assertNotIn('TRUE', [v.label for v in labels])

    def test_own_veto_or_stale_temporal_live_cannot_get_permission(self):
        for fields in [dict(pad_spoof_veto=True), dict(pad_temporal_status='UNKNOWN'),
                       dict(pad_valid_until_ms=1000), dict(pad_valid_until_ms=100000)]:
            auth, labels = self.evaluate(replace(self.analysis, liveness=(replace(self.real, **fields), self.spoof)))
            self.assertEqual(auth[0].reason, 'PAD_NOT_CURRENT_LIVE')
            self.assertNotIn('TRUE', [v.label for v in labels])

    def test_reappearing_duplicate_revokes_and_blocks_old_challenge(self):
        policy = AuthorizationPolicy(self.cfg, isolate_confirmed_spoof=True)
        def step(timestamp, negative):
            a = replace(self.analysis, tracks=tuple(replace(t, last_seen_ms=timestamp) for t in self.tracks),
                        liveness=(replace(self.real, pad_valid_until_ms=timestamp+400),
                                  replace(negative, pad_valid_until_ms=timestamp+400)))
            return policy.evaluate(timestamp, timestamp, a, now_ms=timestamp)
        self.assertEqual(step(1000, self.spoof)[0].auth_status, 'VERIFIED')
        self.assertTrue(step(1100, self.spoof)[0].can_control)
        ambiguous = replace(self.spoof, status='UNCERTAIN', reason='CONFLICTING_PAD_EVIDENCE',
                            passive_status='UNCERTAIN', live_score=.5, pad_temporal_status='UNKNOWN')
        revoked = step(1200, ambiguous)[0]
        self.assertEqual(revoked.reason, 'IDENTITY_COLLISION')
        self.assertTrue(revoked.safe_stop_required)
        self.assertEqual(step(1300, self.spoof)[0].reason, 'REAUTH_REQUIRED')

    def test_two_live_claims_still_cannot_choose_a_winner(self):
        other = replace(self.real, track_id=2)
        auth, labels = self.evaluate(replace(self.analysis, liveness=(self.real, other)))
        self.assertTrue(all(a.reason == 'IDENTITY_COLLISION' for a in auth))
        self.assertNotIn('TRUE', [v.label for v in labels])

    def test_enabling_candidate_requires_boolean(self):
        with self.assertRaises(ValueError):
            AuthorizationPolicy(self.cfg, isolate_confirmed_spoof=1)
