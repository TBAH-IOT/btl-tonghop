"""EXAMPLE_ONLY per-face temporal/challenge safety and parallel progress."""
import unittest
from types import SimpleNamespace
from dataclasses import replace
from unittest.mock import Mock
import numpy as np
from src.config import load_config,ROOT
from src.core.types import FaceDetection,FaceTrack,Frame,PADResult,TrackIdentity
from src.vision.track_liveness import TrackLivenessChecker,crop_has_other_face
from evaluation.pad_settings import load_optimization

class TrackLivenessTests(unittest.TestCase):
    def setUp(self):
        self.c=load_config(ROOT/'config/team_liveness.yaml')
        self.opt=load_optimization(ROOT/'config/pad_optimization.yaml','temporal_rolling')
        self.now=0;self.pad=Mock();self.pad.check.return_value=PADResult('LIVE',.99,'LIVE_THRESHOLD_MET')
        self.challenge=Mock();self.challenge.observe.return_value=SimpleNamespace(status='PASSED',valid_until_ms=10000,
            prompt='',step_index=7,total_steps=7,reason='EXAMPLE_ONLY_PASSED')
        self.factory=Mock(side_effect=lambda cfg:self.challenge)
        self.checker=TrackLivenessChecker(self.c,self.opt,pad=self.pad,challenge_factory=self.factory,clock_ms=lambda:self.now)
        self.face=FaceDetection((100.,100.,180.,190.),.99,((120,120),(160,120),(140,140),(125,170),(155,170)),blur_score=100.)
    def run_frame(self,score=.99,member='xuan_huan',epoch=0,extra=False,age=0):
        self.now+=100
        label='LIVE' if score>=.9 else 'SPOOF' if score<=.2 else 'UNCERTAIN'
        self.pad.check.return_value=PADResult(label,score,'EXAMPLE_ONLY')
        f=Frame(self.now,self.now-age,np.zeros((480,640,3),np.uint8))
        faces=[self.face];tracks=[FaceTrack(1,self.face.bbox,.99,'GOOD',(),f.timestamp_ms,continuity_epoch=epoch)]
        ids=[TrackIdentity(1,epoch,member,.99,'MATCHED',5)]
        if extra:
            face=replace(self.face,bbox=(500.,100.,580.,190.))
            faces.append(face);tracks.append(FaceTrack(2,face.bbox,.99,'GOOD',(),f.timestamp_ms))
            ids.append(TrackIdentity(2,0,'UNKNOWN',.1,'BELOW_THRESHOLD',0))
        return self.checker.evaluate(f,faces,tracks,ids)
    def test_challenge_starts_before_temporal_stability_but_stays_locked(self):
        self.assertEqual(self.run_frame()[0].status,'UNCERTAIN')
        self.factory.assert_called_once()
        for _ in range(3):r=self.run_frame()[0]
        self.assertEqual(r.status,'LIVE');self.assertEqual(r.valid_until_ms,10000)
    def test_gray_preserves_progress_but_never_current_live(self):
        self.run_frame();self.run_frame()
        r=self.run_frame(.5)[0];self.assertEqual(r.status,'UNCERTAIN')
        self.assertEqual(self.factory.call_count,1)
        self.assertEqual(self.run_frame()[0].status,'LIVE')
    def test_spoof_cancels_challenge_and_cannot_be_outvoted(self):
        for _ in range(4):self.run_frame()
        self.run_frame(.1)
        for _ in range(10):r=self.run_frame()[0]
        self.assertNotEqual(r.status,'LIVE')
        self.assertTrue(self.checker.diagnostics()['tracks'][0]['temporal']['spoof_veto'])
    def test_epoch_and_member_change_require_new_challenge(self):
        for _ in range(4):self.run_frame()
        self.assertNotEqual(self.run_frame(epoch=1)[0].status,'LIVE')
        self.assertGreaterEqual(self.factory.call_count,2)
    def test_unknown_can_have_passive_live_but_no_challenge_or_permission(self):
        for _ in range(5):r=self.run_frame(member='UNKNOWN')[0]
        self.assertEqual(r.passive_status,'LIVE');self.assertNotEqual(r.status,'LIVE')
        self.assertEqual(r.pad_temporal_status,'LIVE');self.assertFalse(r.pad_spoof_veto)
        self.assertGreater(r.pad_valid_until_ms,self.now)
        self.factory.assert_not_called()
    def test_two_faces_do_not_share_identity_challenge_or_veto(self):
        for _ in range(4):r=self.run_frame(extra=True)
        self.assertEqual(r[0].status,'LIVE');self.assertNotEqual(r[1].status,'LIVE')
        self.assertEqual(self.factory.call_count,1)
    def test_stale_frame_does_not_run_pad_or_challenge(self):
        r=self.run_frame(age=501)[0]
        self.assertEqual(r.reason,'STALE_FRAME');self.pad.check.assert_not_called();self.factory.assert_not_called()
    def test_crop_contamination_rejects_before_inference(self):
        other=replace(self.face,bbox=(190.,100.,270.,190.))
        self.assertTrue(crop_has_other_face(self.face,[self.face,other],np.zeros((480,640,3),np.uint8),self.c.pad))
        self.now=100
        f=Frame(1,100,np.zeros((480,640,3),np.uint8))
        t=FaceTrack(1,self.face.bbox,.99,'GOOD',(),100)
        r=self.checker.evaluate(f,[self.face,other],[t],[TrackIdentity(1,0,'xuan_huan',.99,'MATCHED',5)])[0]
        self.assertEqual(r.reason,'PAD_CROP_OTHER_FACE');self.pad.check.assert_not_called()
    def test_backend_error_discards_all_evidence(self):
        self.run_frame();self.pad.check.side_effect=RuntimeError('EXAMPLE_ONLY fail')
        with self.assertRaises(RuntimeError):self.run_frame()
        self.assertEqual(self.checker._states,{})
