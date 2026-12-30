"""EXAMPLE_ONLY geometry: duplicate/gap evidence never confirms identity."""
import unittest
from unittest.mock import Mock,patch
from dataclasses import replace
import numpy as np
from src.config import load_config,DEFAULT_MEMBER_CONFIG
from src.core.types import Frame
from src.vision.pipeline import FacePipeline
from src.vision.face_detector import VisionError
from tests.integration.test_identity_pipeline import detection

class ObservationGuardTest(unittest.TestCase):
    def setUp(self):
        self.cfg=load_config(DEFAULT_MEMBER_CONFIG)
        self.cfg=replace(self.cfg,recognition=replace(self.cfg.recognition,stable_frames=2))
        self.det=Mock();self.det.detect.return_value=[detection()]
        self.enc=Mock();self.enc.encode.return_value=np.eye(128,dtype=np.float32)[0]
        for p in (patch('src.vision.pipeline.FaceDetector',return_value=self.det),
                  patch('src.vision.face_recognizer.SFaceEncoder',return_value=self.enc),
                  patch('src.vision.face_recognizer.load_gallery',return_value={'member_001':np.eye(128,dtype=np.float32)[:1]})):
            p.start();self.addCleanup(p.stop)
        self.pipeline=FacePipeline(self.cfg)
    def frame(self,i,t):
        return Frame(i,t,np.zeros((100,200,3),np.uint8))
    def test_duplicate_frame_rejected_and_confirmation_cleared(self):
        self.pipeline.process(self.frame(1,100))
        with self.assertRaisesRegex(VisionError,'DUPLICATE'):
            self.pipeline.process(self.frame(1,101))
        r=self.pipeline.process(self.frame(2,200))
        self.assertEqual(r.identities[0].identity,'UNKNOWN')
        self.assertEqual(self.enc.encode.call_count,2)
    def test_equal_timestamp_cannot_add_identity_evidence(self):
        self.pipeline.process(self.frame(1,100))
        with self.assertRaises(VisionError):self.pipeline.process(self.frame(2,100))
    def test_long_gap_restarts_identity_and_diagnostics_current_pixels(self):
        self.pipeline.process(self.frame(1,100))
        r=self.pipeline.process(self.frame(2,600))
        self.assertEqual(r.identities[0].identity,'UNKNOWN')
        d=self.pipeline.diagnostics()
        self.assertTrue(d['observation_gap_reset'])
        self.assertEqual(d['actual_image_size'],[200,100])
        self.assertEqual(d['faces'][0]['landmarks'],[list(p) for p in detection().landmarks])
