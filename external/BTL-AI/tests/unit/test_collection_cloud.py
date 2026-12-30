"""EXAMPLE_ONLY cloud transport fixtures; no participant data or network."""
import hashlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import cv2
import numpy as np
from tools.collection_cloud import Client,pull,validate_record
from tools.collection_kit import build

class FakeClient:
    def __init__(self,record,data):self.record=record;self.data=data
    def records(self):return [self.record]
    def request(self,path):return io.BytesIO(self.data)

class CloudCollectionTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.data=cv2.imencode('.jpg',np.zeros((32,32,3),np.uint8))[1].tobytes();sha=hashlib.sha256(self.data).hexdigest()
        self.record={'receipt_id':'a'*64,'person_id':'xuan_huan','sha256':sha,'verification':'UNVERIFIED',
                     'asset':{'name':'photo_001.jpg','kind':'photo','bytes':len(self.data)},
                     'session':{'person_id':'xuan_huan','session_id':'xuan_huan_E01_EXAMPLE_ONLY','split':'enroll',
                                'capture_camera':'EXAMPLE_ONLY','recorded_at':'2026-12-09','lighting':'normal','notes':'EXAMPLE_ONLY',
                                'consent_to_local_project_use':True,'identity_confirmed':True}}
    def test_download_hash_review_and_idempotence(self):
        with patch('tools.collection_cloud.ROOT',self.root):
            result=pull(FakeClient(self.record,self.data),self.root/'raw')
            self.assertEqual(result['new_files'],1)
            manifest=json.loads(Path(result['manifest']).read_text());self.assertEqual(manifest['samples'][0]['verification'],'UNVERIFIED')
            session=next((self.root/'raw').rglob('session.json'));doc=json.loads(session.read_text());self.assertFalse(doc['identity_confirmed'])
            with self.assertRaisesRegex(ValueError,'No reviewed'):build(self.root/'raw',self.root/'review.json')
            self.assertEqual(pull(FakeClient(self.record,self.data),self.root/'raw')['new_files'],0)
            image=next((self.root/'raw').rglob('photo_001.jpg'));self.assertEqual(image.stat().st_mode&0o777,0o600)
            self.assertEqual(cv2.imread(str(image)).shape,(32,32,3))
    def test_corrupt_download_does_not_publish_media(self):
        with patch('tools.collection_cloud.ROOT',self.root),self.assertRaises(ValueError):pull(FakeClient(self.record,b'EXAMPLE_ONLY_CORRUPT'),self.root/'raw')
        self.assertFalse(list((self.root/'raw').rglob('*.jpg')))
    def test_existing_changed_file_is_retained(self):
        with patch('tools.collection_cloud.ROOT',self.root):
            pull(FakeClient(self.record,self.data),self.root/'raw');image=next((self.root/'raw').rglob('*.jpg'));image.write_bytes(b'local edit')
            with self.assertRaisesRegex(ValueError,'without overwriting'):pull(FakeClient(self.record,self.data),self.root/'raw')
            self.assertEqual(image.read_bytes(),b'local edit')
    def test_untrusted_record_paths_and_labels_rejected(self):
        for mutate in [lambda r:r.update(person_id='outsider'),lambda r:r['session'].update(session_id='../escape'),lambda r:r['asset'].update(name='../escape.jpg'),lambda r:r.update(verification='VERIFIED')]:
            record=json.loads(json.dumps(self.record));mutate(record)
            with self.assertRaises(ValueError):validate_record(record)
    def test_secret_never_sent_to_http_or_url_credentials(self):
        for url in ['http://example.test','https://key@example.test','https://example.test/path','https://example.test?key=bad']:
            with self.assertRaises(ValueError):Client({'base_url':url,'admin_key':'EXAMPLE_ONLY'})

if __name__=='__main__':unittest.main()
