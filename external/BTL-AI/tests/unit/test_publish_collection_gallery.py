"""Synthetic enrollment provenance only; no real faces or fabricated PAD trials."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from src.config import ROOT, load_config
from src.dataset import sha256
from src.vision.face_recognizer import load_gallery
from tools.publish_collection_gallery import config_digest, publish_selected


class PublishSelectedGalleryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.selected, self.audit = self.root / 'selected', self.root / 'audit'
        self.selected.mkdir()
        self.audit.mkdir()
        self.model = self.root / 'EXAMPLE_ONLY.model'
        self.model.write_bytes(b'EXAMPLE_ONLY_NOT_A_MODEL')
        config = load_config(ROOT / 'config/team_members.yaml')
        self.config = replace(config,
            recognition=replace(config.recognition, model_path=self.model, model_sha256=sha256(self.model)),
            face_detector=replace(config.face_detector, model_path=self.model, model_sha256=sha256(self.model)))
        self.rows, self.provenance, self.assets = [], [], []
        for i, session in enumerate(('E01', 'E02', 'V01')):
            path = self.root / (session + '.jpg')
            path.write_bytes(('EXAMPLE_ONLY_' + session).encode())
            row = dict(sample_id=session, face_identity='xuan_huan', presenter_id='xuan_huan',
                session_id=session, capture_camera='EXAMPLE_ONLY', presentation_type='ORIGINAL_IMAGE',
                source_asset_id=session, display_device='NONE', split='validation' if i == 2 else 'enroll',
                file_path=path.name, notes='', verification='UNVERIFIED')
            self.rows.append(row)
            self.assets.append(dict(sample_id=session, file_sha256=sha256(path), split=row['split'],
                sampled_frames=10, outcomes={'USABLE': 10}, error=None))
            if i < 2:
                self.provenance.extend(dict(sample_id=session, timestamp_ms=j*700,
                    session_id=session, file_sha256=sha256(path), source_asset_id=session,
                    status='USABLE', face_count=1, quality_reasons=[]) for j in range(10))
        matrix = np.eye(128, dtype=np.float32)[:20]
        for folder in (self.selected, self.audit):
            np.savez(folder / 'candidate_vectors.npz', review_only_schema=np.array([1]), candidate_xuan_huan=matrix)
        self.sources = dict(schema_version=1, samples=self.rows)
        self.write(self.selected / 'sources.json', self.sources)
        self.selection = dict(included_members=['xuan_huan'],
            members={'xuan_huan': dict(included=True, retained_templates=20, sessions=['E01', 'E02'], provenance=self.provenance)},
            quality_protocol=dict(minimum_templates=20, minimum_enrollment_sessions=2, minimum_usable_fraction=.8),
            source_manifest_sha256=sha256(self.selected / 'sources.json'),
            candidate_sha256=sha256(self.selected / 'candidate_vectors.npz'))
        self.report = dict(model_sha256=self.config.recognition.model_sha256,
            detector_sha256=self.config.face_detector.model_sha256, config_sha256=config_digest(self.config),
            candidate_sha256=sha256(self.audit / 'candidate_vectors.npz'), assets=self.assets,
            members={'xuan_huan': dict(provenance=self.provenance)})
        self.confirmation = dict(schema_version=1, confirmed_at_utc='EXAMPLE_ONLY', confirmation_source='TEST_FIXTURE',
            members={'xuan_huan': dict(identity_confirmed=True, consent_to_local_project_use=True)})
        self.refresh()

    def write(self, path, value):
        path.write_text(json.dumps(value))

    def refresh(self):
        self.write(self.selected / 'selection.json', self.selection)
        self.write(self.audit / 'review.json', self.report)
        self.confirmation.update(selection_sha256=sha256(self.selected / 'selection.json'),
                                 source_manifest_sha256=sha256(self.selected / 'sources.json'))
        self.write(self.root / 'confirmation.json', self.confirmation)

    def publish(self):
        return publish_selected(self.config, self.selected, self.audit, self.root,
                                self.root / 'confirmation.json', self.root / 'gallery')

    def test_publish_only_enrollment_preserves_originals_and_private_permissions(self):
        before = sha256(self.selected / 'sources.json')
        path = self.publish()
        gallery = load_gallery(path, self.config.recognition.model_sha256, ('xuan_huan',), 64)
        self.assertEqual(gallery['xuan_huan'].shape, (20, 128))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(sha256(self.selected / 'sources.json'), before)
        provenance = json.loads((path.parent / 'provenance.json').read_text())
        self.assertEqual({p['session_id'] for p in provenance['enrolled_sources']}, {'E01', 'E02'})
        verified = json.loads((path.parent / 'verified_sources.json').read_text())
        self.assertTrue(all(row['verification'] == 'VERIFIED' for row in verified['samples']))
        self.assertTrue(all(row['verification'] == 'UNVERIFIED' for row in self.rows))
        with self.assertRaises(FileExistsError):
            self.publish()

    def test_missing_identity_or_consent_does_not_create_gallery(self):
        for field in ('identity_confirmed', 'consent_to_local_project_use'):
            self.confirmation['members']['xuan_huan'][field] = False
            self.refresh()
            with self.assertRaisesRegex(ValueError, 'explicitly confirmed'):
                self.publish()
            self.assertFalse((self.root / 'gallery').exists())
            self.confirmation['members']['xuan_huan'][field] = True

    def test_changed_source_candidate_or_confirmation_is_rejected(self):
        (self.root / 'E01.jpg').write_bytes(b'CHANGED')
        with self.assertRaisesRegex(ValueError, 'source changed'):
            self.publish()
        self.assertFalse((self.root / 'gallery').exists())

    def test_validation_vector_cannot_be_promoted_to_enrollment(self):
        self.provenance[0].update(sample_id='V01', session_id='V01', source_asset_id='V01',
                                 file_sha256=sha256(self.root / 'V01.jpg'))
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'enrollment observation'):
            self.publish()

    def test_test_asset_never_enters_publication(self):
        self.rows[2]['split'] = 'test'
        self.write(self.selected / 'sources.json', self.sources)
        self.selection['source_manifest_sha256'] = sha256(self.selected / 'sources.json')
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'no test assets'):
            self.publish()

    def test_changed_vector_even_with_updated_archive_hash_cannot_replace_audited_one(self):
        matrix = np.eye(128, dtype=np.float32)[1:21]
        np.savez(self.selected / 'candidate_vectors.npz', review_only_schema=np.array([1]), candidate_xuan_huan=matrix)
        self.selection['candidate_sha256'] = sha256(self.selected / 'candidate_vectors.npz')
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'original audit'):
            self.publish()

    def test_stale_checkpoint_or_config_is_rejected(self):
        self.config = replace(self.config, recognition=replace(self.config.recognition, similarity_threshold=.6))
        with self.assertRaisesRegex(ValueError, 'configuration'):
            self.publish()

    def test_insufficient_enrollment_sessions_is_rejected(self):
        self.selection['members']['xuan_huan']['sessions'] = ['E01']
        self.refresh()
        with self.assertRaisesRegex(ValueError, 'independent sessions'):
            self.publish()
