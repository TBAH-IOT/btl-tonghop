"""Counterfactual safety tests, with EXAMPLE_ONLY presentation labels."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.pad_confirmation_ablation import (analyze_exploratory, analyze_run, replay,
                                                  write_comparison)
from evaluation.pad_protocol import write_json
from evaluation.pad_trial_diagnosis import input_hashes
from src.config import ROOT
from src.vision.temporal_decision import TemporalConfig
from tests.unit import test_pad_report as report_fixtures


class ConfirmationAblationTests(unittest.TestCase):
    def setUp(self):
        self.fixture=report_fixtures.PADReportTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.temporal_profile()

    def save(self, *, index=0, error=False):
        trial,frames=self.fixture.temporal_fixture(['SPOOF']+['LIVE']*6+['SPOOF']*4,index=index,error=error)
        self.fixture.save_temporal([trial],frames)
        return trial,frames

    def test_late_unknown_cannot_hide_new_probe_acceptance(self):
        self.save()
        before=input_hashes(self.fixture.directory)
        record,details,_=analyze_run(self.fixture.directory)
        by_name={row['variant']:row for row in details}
        self.assertTrue(all(row['final_decision']=='UNKNOWN' for row in details))
        self.assertTrue(by_name['confirm_probe']['ever_accepted_live'])
        self.assertGreater(by_name['confirm_probe']['pending_acceptance_prefixes'],0)
        self.assertFalse(by_name['confirm_guarded']['ever_accepted_live'])
        self.assertFalse(by_name['temporal_v2']['ever_accepted_live'])
        self.assertTrue(record['variants']['confirm_probe']['decision'].startswith('REJECT'))
        self.assertEqual(input_hashes(self.fixture.directory),before)

    def test_synthetic_attack_exposes_false_accept_risk_even_if_final_unknown(self):
        self.save(index=15)
        record,_,_=analyze_run(self.fixture.directory)
        self.assertEqual(record['variants']['temporal_v2']['all_attempts']['metrics']['attack_accept_rate_percent'],0)
        self.assertEqual(record['variants']['confirm_probe']['all_attempts']['metrics']['attack_accept_rate_percent'],100)
        self.assertEqual(record['variants']['confirm_probe']['new_attack_accepts_vs_old'],['T04_P01_001'])
        self.assertEqual(record['variants']['confirm_guarded']['new_attack_accepts_vs_old'],[])

    def test_error_and_original_sticky_are_retained(self):
        self.save(error=True)
        record,details,_=analyze_run(self.fixture.directory)
        for row in details:
            self.assertEqual(row['final_decision'],'ERROR')
        self.assertTrue(next(row for row in details if row['variant']=='confirm_probe')['ever_accepted_live'])
        self.assertEqual(record['variants']['confirm_guarded']['all_attempts']['counts']['nonresponse_trials'],1)

    def test_official_is_not_used_for_policy_tuning(self):
        self.save()
        config=self.fixture.config
        config['phase']='test'
        write_json(self.fixture.directory/'config.json',config)
        with self.assertRaisesRegex(ValueError,'never official'):
            analyze_run(self.fixture.directory)

    def test_output_is_new_private_and_source_hashes_do_not_change(self):
        self.save()
        before=input_hashes(self.fixture.directory)
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp)/'new'
            record=write_comparison([self.fixture.directory],output)
            self.assertEqual(record['status'],'OFFLINE_DIAGNOSIS_ONLY')
            self.assertEqual(output.stat().st_mode & 0o777,0o700)
            self.assertEqual((output/'prefix_comparison.csv').stat().st_mode & 0o777,0o600)
            with self.assertRaises(ValueError):
                write_comparison([self.fixture.directory],output)
        with self.assertRaises(ValueError):
            write_comparison([self.fixture.directory],self.fixture.directory/'nested')
        self.assertEqual(input_hashes(self.fixture.directory),before)

    def test_replay_does_not_need_ground_truth_to_make_decisions(self):
        sequence=[dict(frame_idx=i,timestamp_ms=ts,face_count=1,pad_label=label,
                       pad_score=.95 if label=='LIVE' else .1,reason='EXAMPLE_ONLY')
                  for i,(ts,label) in enumerate(((0,'SPOOF'),(100,'LIVE'),(225,'LIVE'),(350,'LIVE')))]
        prefixes=[]
        for label in ('LIVE','SPOOF'):
            trial=dict(run_id='EXAMPLE_ONLY',trial_id='EXAMPLE_ONLY',ground_truth=label,
                       attack_type='EXAMPLE_ONLY',final_decision='UNKNOWN',ever_accepted_live=False)
            _,_,history=replay('confirm_probe',TemporalConfig(),{'live_threshold':.9,'spoof_threshold':.2},trial,sequence,finish_ms=351)
            prefixes.append([(row['status'],row['reason'],row['ever_accepted_live']) for row in history])
        self.assertEqual(prefixes[0],prefixes[1])

    def test_exploratory_source_needs_recorded_replay_label_not_a_filename_guess(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'EXAMPLE_ONLY.jsonl'
            source.write_text(json.dumps(dict(event='face_frame',timestamp_ms=0,detected_faces=0))+'\n')
            write_json(source.with_suffix('.json'),{'session_id':source.stem,'test_case':'live'})
            with self.assertRaisesRegex(ValueError,'operator replay_video label'):
                analyze_exploratory(source,TemporalConfig())

    def test_all_143_recorded_numeric_prefixes_regress_without_original_csv_edits(self):
        # Numeric historical regression fixture, not 143 independent PAD trials.
        path=ROOT/'docs/evidence/pad-veto-step1-all-frames.csv'
        with path.open(newline='') as stream:
            source=list(csv.DictReader(stream))
        frames=[dict(frame_idx=int(row['frame_idx']),timestamp_ms=int(row['arrival_ms']),
            decision_timestamp_ms=int(row['decision_timestamp_ms']),face_count=1,pad_label=row['raw_label'],
            pad_score=float(row['raw_score']),reason=row['raw_reason'],
            _temporal_input=dict(label=row['raw_label'],score=float(row['raw_score']),quality_good=True,
                                 track_key=[1,0],invalidate_reason=None,spoof_veto_only=False)) for row in source]
        trial=dict(run_id='RECORDED_NUMERIC_REGRESSION',trial_id='T01_P01_001',ground_truth='LIVE',
                   attack_type='NONE',final_decision='UNKNOWN',ever_accepted_live=False)
        parameters=TemporalConfig(keep_scored_gray=True,final_negative_latch=True)
        for variant in ('temporal_v2','latch_off_control','confirm_probe','confirm_guarded'):
            updated,detail,_=replay(variant,parameters,{'live_threshold':.9,'spoof_threshold':.2},trial,frames,finish_ms=11901200)
            self.assertEqual(updated['final_decision'],'UNKNOWN')
            self.assertEqual(detail['frames_replayed'],143)
            if variant=='confirm_probe':
                self.assertTrue(updated['ever_accepted_live'])
                self.assertEqual(detail['first_live_frame'],76)
                self.assertEqual(detail['first_veto_frame'],139)
                self.assertEqual(detail['pending_acceptance_prefixes'],37)
            else:
                self.assertFalse(updated['ever_accepted_live'])


if __name__=='__main__':
    unittest.main()
