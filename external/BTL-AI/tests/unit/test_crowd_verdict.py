"""EXAMPLE_ONLY evidence combinations, not physical crowd/PAD accuracy."""
from dataclasses import replace
import unittest

from src.config import ROOT, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, TrackAuthorization, TrackIdentity, TrackLiveness
from src.vision.crowd_verdict import classify_frame


class CrowdVerdictTests(unittest.TestCase):
    def automatic(self, **changes):
        analysis = replace(self.analysis,
            liveness=(replace(self.live, status='UNCERTAIN', challenge_status='DISABLED', valid_until_ms=None),),
            authorizations=(TrackAuthorization(1, 0, reason='DISPLAY_ONLY_NO_CONTROL'),))
        return classify_frame(self.frame, replace(analysis, **changes), self.config, now_ms=1000, automatic=True)[0]

    def test_automatic_true_needs_no_challenge_but_never_means_control(self):
        self.assertEqual(self.automatic().label, 'TRUE')
        self.assertEqual(self.automatic().reason, 'AUTOMATIC_MEMBER_PAD_LIVE_NO_CONTROL')
        self.assertNotEqual(self.automatic(authorizations=(self.auth,)).label, 'TRUE')
        self.assertNotEqual(self.automatic(authorizations=()).label, 'TRUE')

    def test_automatic_retains_quality_conflict_gray_and_expiry_refusals(self):
        for live in (replace(self.live, challenge_status='DISABLED', pad_spoof_veto=True),
                     replace(self.live, challenge_status='DISABLED', passive_status='UNCERTAIN', live_score=.5),
                     replace(self.live, challenge_status='DISABLED', pad_valid_until_ms=1000)):
            self.assertNotEqual(self.automatic(liveness=(live,)).label, 'TRUE')
        self.assertNotEqual(self.automatic(tracks=(replace(self.track, quality_status='UNCERTAIN'),)).label, 'TRUE')

    def test_automatic_matching_photo_still_spoof_and_nonmember_still_false(self):
        photo = replace(self.live, status='SPOOF', passive_status='SPOOF', live_score=.01,
                        pad_temporal_status='SPOOF', pad_spoof_veto=True, challenge_status='CANCELLED')
        self.assertEqual(self.automatic(liveness=(photo,)).label, 'SPOOF')
        self.assertEqual(self.automatic(identities=(TrackIdentity(1, 0, 'UNKNOWN', .1, 'BELOW_THRESHOLD', 0, 5),)).label, 'FALSE')

    def setUp(self):
        self.config = load_config(ROOT / 'config/crowd_auth.yaml')
        self.frame = Frame(10, 1000, None)
        self.face = FaceDetection((50., 100., 110., 180.), .99, blur_score=100.)
        self.track = FaceTrack(1, self.face.bbox, .99, 'GOOD', (), 1000)
        self.identity = TrackIdentity(1, 0, 'xuan_huan', .9, 'MATCHED', 5)
        self.live = TrackLiveness(1, 0, status='LIVE', passive_status='LIVE', live_score=.99,
            challenge_status='PASSED', valid_until_ms=9000, pad_temporal_status='LIVE',
            pad_valid_until_ms=1500)
        self.auth = TrackAuthorization(1, 0, 'xuan_huan', 'VERIFIED', valid_until_ms=9000)
        self.analysis = FaceAnalysis((self.face,), (self.track,), (self.identity,), stage=4,
                                    liveness=(self.live,), authorizations=(self.auth,))

    def verdict(self, *, now=1000, **changes):
        return classify_frame(self.frame, replace(self.analysis, **changes), self.config, now_ms=now)[0]

    def test_true_requires_current_member_pad_challenge_and_policy(self):
        self.assertEqual(self.verdict().label, 'TRUE')
        for changes in [dict(authorizations=()), dict(liveness=(replace(self.live, challenge_status='ACTIVE'),)),
                        dict(identities=(replace(self.identity, stable_frames=1),)),
                        dict(authorizations=(replace(self.auth, identity='anh_hao'),))]:
            self.assertNotEqual(self.verdict(**changes).label, 'TRUE')

    def test_false_needs_sustained_below_threshold_not_just_unknown(self):
        outsider = TrackIdentity(1, 0, 'UNKNOWN', .1, 'BELOW_THRESHOLD', 0, 5)
        self.assertEqual(self.verdict(identities=(outsider,)).label, 'FALSE')
        for other in [replace(outsider, nonmember_stable_frames=1), replace(outsider, reason='INSUFFICIENT_MARGIN'),
                      replace(outsider, reason='NOT_ENROLLED'), replace(outsider, score=.9)]:
            self.assertNotEqual(self.verdict(identities=(other,)).label, 'FALSE')

    def test_spoof_has_priority_over_matching_member_and_authorization(self):
        spoof = replace(self.live, status='SPOOF', passive_status='SPOOF', live_score=.01,
                        pad_temporal_status='SPOOF', pad_spoof_veto=True)
        self.assertEqual(self.verdict(liveness=(spoof,)).label, 'SPOOF')
        self.assertEqual(self.verdict(liveness=(spoof,), identities=(), authorizations=()).label, 'SPOOF')

    def test_single_negative_and_conflict_never_become_true_or_false(self):
        for pad in [replace(self.live, pad_temporal_status='UNKNOWN', pad_spoof_veto=True),
                    replace(self.live, passive_status='UNCERTAIN', live_score=.5),
                    replace(self.live, passive_status='UNCERTAIN', live_score=None)]:
            self.assertEqual(self.verdict(liveness=(pad,)).label, 'UNKNOWN')

    def test_expired_temporal_evidence_wins_over_long_challenge_deadline(self):
        self.assertEqual(self.verdict(now=1500).label, 'UNKNOWN')
        self.assertNotEqual(self.verdict(liveness=(replace(self.live, valid_until_ms=1000),)).label, 'TRUE')

    def test_missed_epoch_missing_and_poor_faces_never_keep_green(self):
        for changes in [dict(tracks=(replace(self.track, continuity_epoch=1),)),
                        dict(tracks=(replace(self.track, tracking_status='MISSING'),)),
                        dict(tracks=(replace(self.track, last_seen_ms=999),)),
                        dict(detections=(replace(self.face, quality_status='UNCERTAIN', quality_reasons=('BLUR',)),)),
                        dict(detections=())]:
            self.assertEqual(self.verdict(**changes).label, 'UNKNOWN')

    def test_duplicate_claims_or_associations_do_not_choose_a_winner(self):
        self.assertEqual(self.verdict(identities=(self.identity, self.identity)).label, 'UNKNOWN')
        self.assertEqual(self.verdict(detections=(self.face, self.face)).label, 'UNKNOWN')
        other = replace(self.identity, track_id=2)
        self.assertEqual(self.verdict(identities=(self.identity, other)).reason, 'DUPLICATE_MEMBER_CLAIM')

    def test_no_spoof_label_from_malformed_or_expired_negative_metadata(self):
        spoof = replace(self.live, pad_temporal_status='SPOOF', pad_spoof_veto=True)
        for pad in [spoof, replace(spoof, live_score=None), replace(spoof, passive_status='SPOOF', live_score=.1, pad_valid_until_ms=1000)]:
            self.assertEqual(self.verdict(liveness=(pad,)).label, 'UNKNOWN')
