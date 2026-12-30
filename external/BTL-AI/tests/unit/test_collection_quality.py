"""Source selection fixtures never fabricate labelled PAD examples."""
import tempfile
from pathlib import Path
import unittest
import numpy as np
from src.dataset import sha256
from tools.collection_quality import select_sources


class SourceQualityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.rows, assets, members = [], [], {}
        for member, usable in [('xuan_huan', 9), ('nhat_trung', 2)]:
            provenance = []
            for session in ['E01', 'E02']:
                sid = member+session
                self.rows.append(dict(sample_id=sid, face_identity=member, split='enroll',
                    file_sha256=sid, session_id=sid, source_asset_id=sid,
                    verification='UNVERIFIED', presentation_type='ORIGINAL_VIDEO', file_path=sid+'.webm',
                    presenter_id=member, capture_camera='EXAMPLE_ONLY', display_device='NONE', notes='fixture'))
                assets.append(dict(sample_id=sid, split='enroll', file_sha256=sid, sampled_frames=10,
                    outcomes={'USABLE':usable, 'LOW_QUALITY':10-usable}, error=None))
                provenance.extend([dict(sample_id=sid, session_id=sid)]*10)
            members[member] = dict(provenance=provenance)
        np.savez(self.root/'candidate_vectors.npz', review_only_schema=np.array([1]),
            candidate_xuan_huan=np.eye(128, dtype=np.float32)[:20],
            candidate_nhat_trung=np.eye(128, dtype=np.float32)[:20])
        self.report = dict(assets=assets, members=members,
                           candidate_sha256=sha256(self.root/'candidate_vectors.npz'))

    def test_low_quality_person_excluded_without_changing_sources_or_pad_labels(self):
        result = select_sources(self.report, self.rows, self.root, self.root/'selected')
        self.assertEqual(result['included_members'], ['xuan_huan'])
        self.assertEqual(result['source_assets'], 2)
        self.assertFalse(result['members']['nhat_trung']['included'])
        self.assertEqual(result['supervised_pad_training']['status'], 'NOT_READY')
        self.assertTrue(all(r['verification'] == 'UNVERIFIED' for r in self.rows))

    def test_multiface_and_partial_asset_errors_never_selected(self):
        self.report['assets'][0]['outcomes']['MULTI_FACE'] = 1
        self.report['assets'][1]['error'] = 'invalid timestamps'
        with self.assertRaisesRegex(ValueError, 'No person'):
            select_sources(self.report, self.rows, self.root, self.root/'selected')
        self.assertFalse((self.root/'selected').exists())

    def test_changed_source_or_test_split_rejected(self):
        for field, value in [('file_sha256', 'changed'), ('split', 'test')]:
            rows = [dict(r) for r in self.rows]
            rows[0][field] = value
            with self.assertRaisesRegex(ValueError, 'snapshot changed'):
                select_sources(self.report, rows, self.root, self.root/'selected')


if __name__ == '__main__':
    unittest.main()
