"""EXAMPLE_ONLY forensic fixtures; synthetic tests are not PAD trials."""

import json
from pathlib import Path
import stat
import tempfile
import unittest

from evaluation.pad_trial_diagnosis import (diagnose_trial, input_hashes, negative_bursts,
                                            write_diagnosis)
from src.vision.temporal_decision import TemporalConfig
from tests.unit import test_pad_report as report_fixtures


class TrialDiagnosisTests(unittest.TestCase):
    def setUp(self):
        self.fixture = report_fixtures.PADReportTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.temporal_profile()

    def save(self, labels):
        trial, frames = self.fixture.temporal_fixture(labels)
        for row in frames:
            diagnostic = json.loads(row['quality_json'])
            diagnostic['quality']['check'] = dict(quality_status='GOOD', context_status='AVAILABLE',
                confidence=.95, current_blur_score=100, face_size_original=[100,120],
                effective_crop_scale=[2.7,2.7])
            row['quality_json'] = json.dumps(diagnostic)
        self.fixture.save_temporal([trial], frames)
        return trial, frames

    def test_single_frame_veto_is_distinct_from_later_reliable_burst(self):
        trial, _ = self.save(['SPOOF','LIVE','LIVE','LIVE','LIVE','SPOOF','SPOOF','SPOOF','SPOOF'])
        before = input_hashes(self.fixture.directory)
        summary, audit = diagnose_trial(self.fixture.directory, trial['trial_id'])
        self.assertEqual(summary['first_spoof_veto']['frame_idx'], 0)
        self.assertEqual(summary['negative_bursts'][0]['frames'], 1)
        self.assertIsNone(summary['negative_bursts'][0]['first_confirmable_frame'])
        self.assertEqual(summary['negative_bursts'][1]['first_confirmable_frame'], 8)
        self.assertFalse(summary['negative_latch_ever'])
        self.assertEqual(summary['confirmed_bursts_before_first_live'], [])
        self.assertEqual(audit[-1]['stable_live_frames'], 0)
        self.assertEqual(audit[-1]['stable_spoof_frames'], 0)
        self.assertEqual(summary['final']['reason'], 'CONFLICTING_PAD_EVIDENCE')
        self.assertEqual(input_hashes(self.fixture.directory), before)

    def test_stable_negative_latch_is_identified_when_it_really_occurs(self):
        trial, _ = self.save(['SPOOF']*5)
        summary, _ = diagnose_trial(self.fixture.directory, trial['trial_id'])
        self.assertTrue(summary['negative_latch_ever'])
        self.assertEqual(summary['final']['status'], 'SPOOF')

    def test_unscored_unknown_remains_quality_nonresponse(self):
        trial, _ = self.save(['UNKNOWN']*5)
        summary, _ = diagnose_trial(self.fixture.directory, trial['trial_id'])
        self.assertEqual(summary['scored_frames'], 0)
        self.assertEqual(summary['low_quality_frames'], 5)
        self.assertIsNone(summary['first_spoof_veto'])
        self.assertFalse(summary['negative_latch_ever'])

    def test_private_output_contains_all_prefixes_and_cannot_overwrite_source(self):
        trial, _ = self.save(['SPOOF','LIVE','LIVE','LIVE','LIVE'])
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)/'audit'
            write_diagnosis(self.fixture.directory, trial['trial_id'], output)
            self.assertEqual(len((output/'all_frames.csv').read_text().splitlines()), 6)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((output/'diagnosis.json').stat().st_mode), 0o600)
            with self.assertRaises(ValueError):
                write_diagnosis(self.fixture.directory, trial['trial_id'], output)
        with self.assertRaises(ValueError):
            write_diagnosis(self.fixture.directory, trial['trial_id'], self.fixture.directory/'new')

    def test_missing_trial_and_corrupt_raw_score_are_rejected(self):
        trial, frames = self.save(['LIVE']*5)
        with self.assertRaises(ValueError):
            diagnose_trial(self.fixture.directory, 'MISSING')
        frames[0]['pad_score'] = .1
        self.fixture.save_temporal([trial], frames)
        with self.assertRaises(ValueError):
            diagnose_trial(self.fixture.directory, trial['trial_id'])

    def test_burst_needs_elapsed_time_not_just_frame_count(self):
        rows = [dict(timestamp_ms=ts, pad_label='SPOOF', pad_score=.1, face_count=1,
                     frame_idx=i, reason='EXAMPLE_ONLY') for i,ts in enumerate((0,50,100,150))]
        burst = negative_bursts(rows, TemporalConfig())[0]
        self.assertEqual(burst['frames'], 4)
        self.assertIsNone(burst['first_confirmable_frame'])

    def test_clock_gap_breaks_even_consecutive_spoof(self):
        rows = [dict(timestamp_ms=ts, pad_label='SPOOF', pad_score=.1, face_count=1,
                     frame_idx=i, reason='EXAMPLE_ONLY') for i,ts in enumerate((0,100,600,700))]
        self.assertEqual(len(negative_bursts(rows, TemporalConfig())), 2)


if __name__ == '__main__':
    unittest.main()
