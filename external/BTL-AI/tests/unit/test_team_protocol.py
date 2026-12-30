"""EXAMPLE_ONLY assets; no actual member or camera trials."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from src.config import ROOT,DEFAULT_LIVENESS_CONFIG
from src.registry import TEAM_IDS
from evaluation.team_protocol import plan_team
from evaluation.pad_protocol import check_run,choose_trial
from evaluation.pad_report import report_run
from evaluation.cli import recover_pending

class TeamProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.samples=[]
        for person in TEAM_IDS:
            for kind,suffix in (('ORIGINAL_IMAGE','jpg'),('ORIGINAL_VIDEO','mp4')):
                f=self.root/f'{person}.{suffix}';f.write_bytes(f'EXAMPLE_ONLY:{person}:{suffix}'.encode())
                self.samples.append(dict(sample_id=f.stem+'_'+suffix,face_identity=person,presenter_id=person,
                    session_id=person+'_V01',capture_camera='EXAMPLE_ONLY',presentation_type=kind,
                    source_asset_id=f.name,display_device='NONE',split='validation',file_path=f.name,notes='EXAMPLE_ONLY',verification='VERIFIED'))
        self.manifest=self.root/'assets.json';self.write()
        self.dest=self.root/'run'
    def write(self):self.manifest.write_text(json.dumps(dict(schema_version=1,samples=self.samples)))
    def plan(self):
        return plan_team(self.dest,DEFAULT_LIVENESS_CONFIG,self.manifest,self.root,
            operator_id='operator_001',operator_session='EXAMPLE_ONLY_LIVE_SESSION',camera_id='EXAMPLE_ONLY_CAMERA',display_id='EXAMPLE_ONLY_PHONE')
    def test_50_plan_counts_identity_and_missing_print(self):
        self.plan();c,m=check_run(self.dest)
        self.assertEqual(len(m),50);self.assertEqual(sum(r['attack_type']=='NONE' for r in m),10)
        for person in TEAM_IDS:
            for attack in ('PHONE_PHOTO','REPLAY_VIDEO'):
                self.assertEqual(sum(r['person_id']==person and r['attack_type']==attack for r in m),5)
        self.assertEqual(c['print_status'],'NOT_TESTED')
        d=report_run(self.dest,plots=False)
        self.assertEqual(d['status'],'NOT_EVALUATED');self.assertEqual(d['completion']['planned'],50)
        self.assertIsNone(d['metrics']['apcer_print_percent'])
    def test_missing_person_or_unverified_asset_blocks_plan(self):
        self.samples=[r for r in self.samples if r['face_identity']!='nhat_trung'];self.write()
        with self.assertRaisesRegex(ValueError,'nhat_trung'):self.plan()
        self.assertFalse(self.dest.exists())
    def test_runtime_rejects_changed_assets_history_remains_readable(self):
        self.plan();(self.root/'xuan_huan.jpg').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Source asset'):check_run(self.dest)
        c,m=check_run(self.dest,check_fingerprint=False);self.assertEqual(len(m),50)
    def test_recovery_keeps_temporal_and_passive_acceptance_separate(self):
        self.plan();c,m=check_run(self.dest)
        spec=m[0]
        # Reuse the real runner contract for an interrupted setup with no frames.
        from evaluation.pad_protocol import write_json
        write_json(self.dest/'pending_trial.json',dict(spec=spec,started_at='2026-12-09T00:00:00+00:00',frames=[]))
        recover_pending(self.dest)
        from evaluation.pad_metrics import load_trials
        rows=load_trials(self.dest/'trials.csv')
        self.assertEqual(rows[0]['final_decision'],'ERROR');self.assertFalse(rows[0]['ever_accepted_live'])
        retry=choose_trial(c,m,rows,None,spec['trial_id'])
        self.assertTrue(retry['trial_id'].endswith('_R001'))
        self.assertEqual(retry['repeat_of'],spec['trial_id'])
    def test_operator_is_not_assumed_member(self):
        with self.assertRaisesRegex(ValueError,'neutral operator'):
            plan_team(self.dest,DEFAULT_LIVENESS_CONFIG,self.manifest,self.root,
                operator_id='xuan_huan',operator_session='S1',camera_id='C1',display_id='D1')
    def test_official_test_requires_freeze(self):
        for r in self.samples:r['split']='test';r['session_id']=r['face_identity']+'_T01'
        self.write()
        with self.assertRaisesRegex(ValueError,'frozen'):
            plan_team(self.dest,DEFAULT_LIVENESS_CONFIG,self.manifest,self.root,operator_id='operator_001',
                operator_session='S2',camera_id='C1',display_id='D1',phase='test')
    def test_legacy_test_planner_cannot_promote_team50_to_p01(self):
        from evaluation.pad_protocol import plan_run
        self.plan()
        with self.assertRaisesRegex(ValueError,'plan-team'):
            plan_run(self.root/'wrong_test',DEFAULT_LIVENESS_CONFIG,phase='test',validation=self.dest)

class DerivedPublicationTest(unittest.TestCase):
    def test_report_output_links_never_overwrite_numeric_source(self):
        import os
        from evaluation.pad_report import _private_text
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source=p/'trials.csv';source.write_text('EXAMPLE_ONLY,retain\n')
            for kind in ('symlink','hardlink'):
                out=p/'metrics.json'
                if kind=='symlink':out.symlink_to(source)
                else:os.link(source,out)
                with self.assertRaises(ValueError):_private_text(out,'changed')
                self.assertEqual(source.read_text(),'EXAMPLE_ONLY,retain\n');out.unlink()
