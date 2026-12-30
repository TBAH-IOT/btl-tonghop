"""EXAMPLE_ONLY private fixtures; no actual member/gallery is enrolled."""
import json,tempfile,unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import Mock
import numpy as np
import cv2
from src.config import load_config,ROOT,ConfigError
from src.dataset import validate_manifest
from src.vision.face_recognizer import load_gallery,save_gallery,match_embedding
from tools.member_files import prepare,publish,evaluate
from tools.collection_kit import create,build
from tests.integration.test_identity_pipeline import detection

class MemberFilesTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        c=load_config(ROOT/'config/team_members.yaml')
        self.c=replace(c,recognition=replace(c.recognition,database_path=self.root/'configured.npz'))
        self.manifest=self.root/'manifest.json';self.samples=[]
        for i in range(3):
            f=self.root/f'{i}.png';cv2.imwrite(str(f),np.full((100,200,3),i,np.uint8))
            self.samples.append(dict(sample_id=f's{i}',face_identity='xuan_huan',presenter_id='xuan_huan',
                session_id='E01',capture_camera='EXAMPLE_ONLY',presentation_type='ORIGINAL_IMAGE',
                source_asset_id=f'a{i}',display_device='NONE',split='enroll',file_path=f.name,notes='EXAMPLE_ONLY',verification='VERIFIED'))
        self.write()
        self.det=Mock();self.det.detect.return_value=[detection()]
        self.encoder=Mock();vectors=[]
        for i in range(1,5):
            v=np.zeros(128,np.float32);v[0]=.9;v[i]=np.sqrt(.19);vectors.append(v)
        self.encoder.encode.side_effect=vectors
    def write(self):self.manifest.write_text(json.dumps(dict(schema_version=1,samples=self.samples)))
    def rows(self):return validate_manifest(self.manifest,self.root)
    def test_split_source_and_content_leak_rejected(self):
        self.samples[1]['split']='test';self.write()
        with self.assertRaisesRegex(ValueError,'leaks'):self.rows()
        self.samples[1]['session_id']='T01';self.samples[1]['source_asset_id']='a0';self.write()
        with self.assertRaises(ValueError):self.rows()
    def test_escape_and_unknown_label_fail(self):
        self.samples[0]['file_path']='../outside.png';self.write()
        with self.assertRaises(ValueError):self.rows()
    def test_validation_assets_and_multiface_not_imported(self):
        rows=self.rows();rows[0]['split']='validation'
        with self.assertRaisesRegex(ValueError,'enrollment'):prepare(self.c,rows,'xuan_huan',self.root/'a',minimum=2,encoder=self.encoder,detector=self.det)
        self.det.detect.return_value=[detection(),detection(100)]
        r=prepare(self.c,self.rows(),'xuan_huan',self.root/'b',minimum=2,encoder=self.encoder,detector=self.det)
        self.assertFalse(r['eligible']);self.assertEqual(r['counts']['MULTI_FACE_REVIEW_REQUIRED'],3)
        self.encoder.encode.assert_not_called()
    def test_review_then_publish_preserves_legacy_and_is_no_overwrite(self):
        bundle=self.root/'review';r=prepare(self.c,self.rows(),'xuan_huan',bundle,minimum=2,encoder=self.encoder,detector=self.det)
        self.assertTrue(r['eligible']);self.assertFalse(self.c.recognition.database_path.exists())
        base=self.root/'legacy.npz';save_gallery(base,{'member_001':np.eye(128,dtype=np.float32)[:1]},self.c.recognition.model_sha256,self.c.recognition.allowed_member_ids,64)
        before=base.read_bytes()
        with self.assertRaises(ValueError):publish(self.c,bundle,self.root/'bad','anh_hao',base)
        out=publish(self.c,bundle,self.root/'published','xuan_huan',base)
        g=load_gallery(out,self.c.recognition.model_sha256,self.c.recognition.allowed_member_ids,64)
        self.assertEqual(set(g),{'member_001','xuan_huan'});self.assertEqual(base.read_bytes(),before)
        with self.assertRaises(FileExistsError):publish(self.c,bundle,self.root/'published','xuan_huan',base)
        self.assertEqual(out.stat().st_mode&0o777,0o600)
    def test_changed_source_or_model_cannot_publish(self):
        bundle=self.root/'review';prepare(self.c,self.rows(),'xuan_huan',bundle,minimum=2,encoder=self.encoder,detector=self.det)
        (self.root/'0.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Source changed'):publish(self.c,bundle,self.root/'out','xuan_huan')
        self.assertFalse((self.root/'out').exists())
    def test_held_out_evaluation_rejects_enrolled_content(self):
        bundle=self.root/'review';rows=self.rows();prepare(self.c,rows,'xuan_huan',bundle,minimum=2,encoder=self.encoder,detector=self.det)
        out=publish(self.c,bundle,self.root/'pub','xuan_huan')
        c=replace(self.c,recognition=replace(self.c.recognition,database_path=out))
        rows[0]['split']='test';rows[0]['session_id']='T01'
        with self.assertRaisesRegex(ValueError,'overlaps'):evaluate(c,rows,self.root/'eval.json',encoder=self.encoder,detector=self.det)
    def test_collection_needs_review_and_session_labels(self):
        dest=self.root/'kit';create(dest)
        with self.assertRaisesRegex(ValueError,'No reviewed'):build(dest,self.root/'kit.json')
        session=dest/'xuan_huan/enroll/E01/session.json';doc=json.loads(session.read_text())
        doc.update(identity_confirmed=True,consent_to_local_project_use=True,capture_camera='EXAMPLE_ONLY',recorded_at='2026-12-09',lighting='normal')
        session.write_text(json.dumps(doc));cv2.imwrite(str(session.parent/'front.png'),np.zeros((100,100,3),np.uint8))
        self.assertEqual(build(dest,self.root/'kit.json'),1)
        self.assertEqual(validate_manifest(self.root/'kit.json',dest)[0]['face_identity'],'xuan_huan')
    def test_browser_webm_stays_unreviewed_until_group_confirms(self):
        dest=self.root/'web';create(dest)
        session=dest/'anh_hao/validation/V01/session.json';doc=json.loads(session.read_text())
        doc.update(consent_to_local_project_use=True,participant_identity_confirmed=True,
                   capture_camera='SYNTHETIC_BROWSER_CAMERA',recorded_at='2026-12-09',lighting='front_even')
        session.write_text(json.dumps(doc));(session.parent/'video_001.webm').write_bytes(b'SYNTHETIC_FIXTURE_NOT_VIDEO')
        with self.assertRaisesRegex(ValueError,'No reviewed'):build(dest,self.root/'web.json')
        doc['identity_confirmed']=True;session.write_text(json.dumps(doc))
        self.assertEqual(build(dest,self.root/'web.json'),1)
        row=validate_manifest(self.root/'web.json',dest)[0]
        self.assertEqual(row['presentation_type'],'ORIGINAL_VIDEO')
        self.assertEqual(row['face_identity'],'anh_hao')
    def test_team_configs_share_allowlist_legacy_defaults_remain(self):
        values=[load_config(ROOT/f'config/team_{m}.yaml').recognition.allowed_member_ids for m in ('members','liveness','auth')]
        self.assertEqual(values[0],values[1]);self.assertEqual(values[1],values[2])
        self.assertEqual(load_config(ROOT/'config/members.yaml').recognition.allowed_member_ids,('member_001',))
    def test_two_distinct_margin_checks_preserved(self):
        q=np.eye(128,dtype=np.float32)[0]
        a=np.zeros(128);a[0]=.54;a[1]=np.sqrt(1-.54**2)
        self.assertEqual(match_embedding(q,{'xuan_huan':[a]},.5,.05).reason,'BELOW_THRESHOLD')
        b=a.copy();b[0]=.8;b[1]=.6
        self.assertEqual(match_embedding(q,{'xuan_huan':[b],'anh_hao':[b]},.5,.05).reason,'INSUFFICIENT_MARGIN')
