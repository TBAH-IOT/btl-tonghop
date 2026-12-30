import unittest

from src.core.types import FaceTrack, TrackIdentity, TrackVerdict
from src.ui.crowd_labels import CrowdDisplaySettings, CrowdLabelPresentation


class CrowdLabelPresentationTests(unittest.TestCase):
    def setUp(self):
        self.ui = CrowdLabelPresentation()

    def step(self, number, label, epoch=0, quality='GOOD', tracking='ACTIVE', identity='xuan_huan'):
        track = FaceTrack(1, (10, 10, 100, 100), .99, quality, (), number*100,
                          tracking_status=tracking, continuity_epoch=epoch)
        result = self.ui.update(number, number*100, (track,),
                                (TrackIdentity(1, epoch, identity),),
                                (TrackVerdict(1, epoch, label, identity, 'EVIDENCE'),))
        return result[(1, epoch)]

    def test_true_requires_continuous_current_positive_evidence_then_uses_green_label(self):
        for number in range(1, 6):
            self.assertEqual(self.step(number, 'TRUE').label, 'FALSE')
        self.assertEqual(self.step(6, 'TRUE').label, 'TRUE')
        self.assertEqual(self.step(7, 'TRUE').label, 'TRUE')

    def test_single_frame_true_burst_never_becomes_display_true(self):
        self.assertEqual(self.step(1, 'TRUE').label, 'FALSE')
        self.assertEqual(self.step(2, 'UNKNOWN').label, 'FALSE')
        self.assertEqual(self.step(3, 'TRUE').label, 'FALSE')

    def test_unknown_and_spoof_revoke_true_immediately_without_holding_green(self):
        for number in range(1, 7):
            self.step(number, 'TRUE')
        unknown = self.step(7, 'UNKNOWN')
        self.assertEqual(unknown.label, 'FALSE')
        self.assertEqual(unknown.confirmed_label, 'TRUE')
        self.assertEqual(self.step(8, 'SPOOF').label, 'SPOOF')
        self.assertEqual(self.ui._confirmed[(1, 0)], 'SPOOF')
        self.assertEqual(self.step(9, 'TRUE').label, 'FALSE')
        for number in range(10, 17):
            self.assertEqual(self.step(number, 'TRUE').confirmed_label, 'SPOOF')
            self.assertEqual(self.ui._positive_since, {})

    def test_confirmed_nonmember_survives_unknown_but_is_cleared_on_track_loss(self):
        self.assertEqual(self.step(1, 'FALSE').confirmed_label, 'FALSE')
        self.assertEqual(self.step(2, 'UNKNOWN').confirmed_label, 'FALSE')
        self.assertIsNone(self.step(3, 'UNKNOWN', tracking='MISSING').confirmed_label)
        self.assertIsNone(self.step(4, 'UNKNOWN').confirmed_label)

    def test_confirmed_positive_does_not_transfer_to_reused_epoch(self):
        for number in range(1, 7):
            self.step(number, 'TRUE')
        self.assertIsNone(self.step(7, 'UNKNOWN', epoch=1).confirmed_label)

    def test_epoch_missing_quality_and_unknown_identity_cannot_reuse_positive_history(self):
        for kwargs in ({'epoch': 1}, {'quality': 'UNCERTAIN'}, {'tracking': 'MISSING'},
                       {'identity': 'UNKNOWN'}):
            with self.subTest(kwargs=kwargs):
                self.ui = CrowdLabelPresentation()
                for number in range(1, 7):
                    self.step(number, 'TRUE')
                self.assertEqual(self.step(7, 'TRUE', **kwargs).label, 'FALSE')

    def test_timestamp_gap_and_reordered_frames_cannot_preserve_true(self):
        for number in range(1, 7):
            self.step(number, 'TRUE')
        self.assertEqual(self.step(12, 'TRUE').label, 'FALSE')
        self.assertEqual(self.step(11, 'TRUE').label, 'FALSE')

    def test_false_unknown_and_pending_all_display_rejection_preserving_input(self):
        for number, label in enumerate(('FALSE', 'UNKNOWN', 'PENDING', 'ERROR'), 1):
            self.assertEqual(self.step(number, label).label, 'FALSE')

    def test_no_track_and_old_epoch_verdict_never_create_a_display_face(self):
        self.assertEqual(self.ui.update(1, 100, (), (), (TrackVerdict(1, 0, 'TRUE'),)), {})
        track = FaceTrack(1, (10, 10, 100, 100), .99, 'GOOD', (), 200, continuity_epoch=1)
        result = self.ui.update(2, 200, (track,), (TrackIdentity(1, 0, 'xuan_huan'),),
                                (TrackVerdict(1, 0, 'TRUE', 'xuan_huan'),))
        self.assertEqual(result[(1, 1)].label, 'FALSE')

    def test_invalid_settings_rejected(self):
        for kwargs in ({'true_confirmation_ms': -1}, {'true_confirmation_ms': True},
                       {'max_observation_gap_ms': 0}):
            with self.assertRaises(ValueError):
                CrowdDisplaySettings(**kwargs)


if __name__ == '__main__':
    unittest.main()
