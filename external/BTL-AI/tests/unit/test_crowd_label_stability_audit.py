import unittest

from tools.audit_crowd_label_stability import summarize_frames, summarize_presentation


def frame(number, label, epoch=0, member=True):
    return dict(frame_id=number, timestamp_ms=number*100, detected_faces=3,
                tracks=[dict(track_id=1, continuity_epoch=epoch, tracking_status='ACTIVE',
                             quality_status='GOOD', quality_reasons=())],
                identities=[dict(track_id=1, continuity_epoch=epoch, identity='xuan_huan' if member else 'UNKNOWN')],
                verdicts=[dict(track_id=1, continuity_epoch=epoch, label=label, reason='TEST',
                               identity='xuan_huan' if member else 'UNKNOWN')],
                authorizations=[dict(can_control=False, auth_status='LOCKED', valid_until_ms=None)])


class CrowdLabelStabilityAuditTests(unittest.TestCase):
    def test_display_ablation_separates_historical_true_from_current_acceptance(self):
        from copy import deepcopy
        frames = [frame(i, 'TRUE') for i in range(1, 8)] + [frame(8, 'UNKNOWN'), frame(9, 'UNKNOWN')]
        original = deepcopy(frames)
        result = summarize_presentation(frames)
        current = result['positive_confirmation_500ms']
        historical = result['confirmed_result_with_current_status']
        self.assertEqual(current['current_display_observations'], {'FALSE': 7, 'TRUE': 2})
        self.assertEqual(historical['historical_true_but_currently_not_accepted'], 2)
        self.assertEqual(historical['additional_current_true_observations'], 0)
        self.assertEqual(frames, original)

    def test_unknown_missing_matches_and_all_track_labels_remain_in_denominators(self):
        result = summarize_frames([frame(1, 'TRUE'), frame(2, 'UNKNOWN'), frame(3, 'UNKNOWN', member=False)])
        self.assertEqual(result['label_observations'], {'TRUE': 1, 'UNKNOWN': 2})
        self.assertEqual(result['member_current_match_labels'], {'TRUE': 1, 'UNKNOWN': 1, 'NO_CURRENT_MATCH': 1})
        self.assertEqual(result['adjacent_member_true_unknown_changes_same_epoch'], 1)
        self.assertEqual(result['frames_at_least_three_detections_and_true'], 1)
        self.assertEqual(result['control_capable_observations'], 0)

    def test_epoch_changes_break_true_runs_and_are_not_scored_as_label_flicker(self):
        result = summarize_frames([frame(1, 'TRUE'), frame(2, 'TRUE'), frame(3, 'TRUE', epoch=1),
                                   frame(4, 'UNKNOWN', epoch=2)])
        self.assertEqual(result['longest_member_true_sampled_span_ms'], 100)
        self.assertEqual(result['adjacent_member_true_unknown_changes_same_epoch'], 0)

    def test_reordered_frames_are_rejected_instead_of_silently_sorted(self):
        with self.assertRaises(ValueError):
            summarize_frames([frame(2, 'TRUE'), frame(1, 'UNKNOWN')])


if __name__ == '__main__':
    unittest.main()
