"""Synthetic review fixtures; no participant media or identity assertions."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from src.config import ROOT, load_config
from src.vision.face_detector import VisionError
from src.vision.face_recognizer import load_gallery
from tools.collection_review import contact_sheets, review, select_candidates
from tools.member_files import images, prepare
from tests.integration.test_identity_pipeline import detection


class CollectionReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = load_config(ROOT/'config/team_members.yaml')
        self.detector = Mock()
        self.detector.detect.return_value = [detection()]
        self.encoder = Mock()
        self.encoder.encode.return_value = np.eye(128, dtype=np.float32)[0]
        self.image = np.zeros((100, 200, 3), np.uint8)
        self.rows = [self.row('E01', 'enroll'), self.row('E02', 'enroll'),
                     self.row('V01', 'validation'), self.row('T01', 'test')]

    def row(self, session, split):
        return dict(sample_id=session, face_identity='xuan_huan', session_id=session,
                    split=split, verification='UNVERIFIED', presentation_type='ORIGINAL_VIDEO',
                    file_path=session+'.webm', resolved_path=str(self.root/(session+'.webm')),
                    file_sha256=session, source_asset_id=session)

    def run_review(self, rows=None):
        with patch('tools.collection_review.images', return_value=iter([])) as reader:
            # A new iterator for every file, including repetitions.
            reader.side_effect = lambda row, interval: iter([(0, self.image)])
            report = review(self.config, rows or self.rows, self.root/'result',
                            detector=self.detector, encoder=self.encoder)
        return report, reader

    def test_unverified_review_never_decodes_test_or_writes_runtime_gallery(self):
        report, reader = self.run_review()
        self.assertEqual([c.args[0]['split'] for c in reader.call_args_list], ['enroll', 'enroll', 'validation'])
        self.assertEqual(report['test_decoded'], 0)
        self.assertEqual(report['held_out_test_assets'], 1)
        self.assertEqual(report['source_verification'], {'UNVERIFIED': 3})
        self.assertEqual(self.rows[0]['verification'], 'UNVERIFIED')
        self.assertEqual(report['members']['xuan_huan']['candidate_count'], 1)
        self.assertEqual(report['members']['xuan_huan']['validation']['identity_outcomes'], {'xuan_huan': 1})
        archive = self.root/'result/candidate_vectors.npz'
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(VisionError):
            load_gallery(archive, self.config.recognition.model_sha256,
                         self.config.recognition.allowed_member_ids, 64)
        self.assertFalse((self.root/'result/candidate.npz').exists())
        self.assertFalse((self.root/'result/members.npz').exists())

    def test_verified_import_still_rejects_unverified_sources(self):
        with self.assertRaisesRegex(ValueError, 'VERIFIED'):
            prepare(self.config, self.rows[:2], 'xuan_huan', self.root/'runtime')

    def test_validation_never_supplies_templates(self):
        report, _ = self.run_review(self.rows[2:])
        self.assertEqual(report['members']['xuan_huan']['candidate_count'], 0)
        self.assertEqual(report['members']['xuan_huan']['validation']['identity_outcomes'], {'UNKNOWN': 1})

    def test_multiface_quality_and_errors_retained(self):
        self.detector.detect.side_effect = [[detection(), detection(100)],
            [replace(detection(), quality_status='UNCERTAIN', quality_reasons=('BLUR',))],
            VisionError('synthetic inference failure')]
        report, _ = self.run_review()
        self.assertEqual([a['outcomes'] for a in report['assets']],
                         [{'MULTI_FACE': 1}, {'LOW_QUALITY': 1}, {'ERROR': 1}])
        self.encoder.encode.assert_not_called()
        self.assertEqual(report['members']['xuan_huan']['validation']['other_outcomes'], {'ERROR': 1})

    def test_empty_decode_is_an_asset_error(self):
        with patch('tools.collection_review.images', return_value=iter([])):
            report = review(self.config, self.rows[:1], self.root/'result',
                            detector=self.detector, encoder=self.encoder)
        self.assertIn('EMPTY_DECODE', report['assets'][0]['error'])

    def test_e_v_leak_and_wrong_presentation_rejected_before_decoding(self):
        rows = [dict(self.rows[0]), dict(self.rows[2])]
        rows[1]['file_sha256'] = rows[0]['file_sha256']
        with self.assertRaisesRegex(ValueError, 'overlap'):
            review(self.config, rows, self.root/'result')
        rows[1]['file_sha256'] = 'new'
        rows[1]['presentation_type'] = 'REPLAY_VIDEO'
        with self.assertRaisesRegex(ValueError, 'original'):
            review(self.config, rows, self.root/'result')

    def test_selection_balances_sessions_preserves_subject_and_duplicate_gates(self):
        def item(session, index, vector):
            return dict(session_id=session, sample_id=str(index), pose='CENTER', timestamp_ms=index, vector=vector)
        a = np.eye(128, dtype=np.float32)[0]
        b = a*.9 + np.eye(128, dtype=np.float32)[1]*np.sqrt(.19)
        c = np.eye(128, dtype=np.float32)[2]
        picked, counts = select_candidates([item('E01', 0, a), item('E01', 1, a),
                                           item('E02', 0, b), item('E02', 1, c)], self.config.enrollment)
        self.assertEqual([i['session_id'] for i in picked], ['E01', 'E02'])
        self.assertEqual(counts['DUPLICATE'], 1)
        self.assertEqual(counts['SUBJECT_MISMATCH'], 1)

    def test_no_overwrite(self):
        self.run_review()
        before = (self.root/'result/review.json').read_bytes()
        with self.assertRaises(FileExistsError):
            review(self.config, self.rows, self.root/'result')
        self.assertEqual((self.root/'result/review.json').read_bytes(), before)

    def test_webm_fps_1000_uses_presentation_timestamps(self):
        cap = Mock()
        cap.isOpened.return_value = True
        cap.read.side_effect = [(True, self.image)] * 5 + [(False, None)]
        cap.get.side_effect = [0., 34., 701., 735., 1405.]
        with patch('tools.member_files.cv2.VideoCapture', return_value=cap):
            frames = list(images(self.rows[0], 700))
        self.assertEqual([t for t, _ in frames], [0, 701, 1405])
        cap.release.assert_called_once()

    def test_invalid_or_frozen_video_timestamps_report_errors(self):
        for stamps in ([0., float('nan')], [100., 50.], [0., 0.]):
            cap = Mock()
            cap.isOpened.return_value = True
            cap.read.side_effect = [(True, self.image)] * 2 + [(False, None)]
            cap.get.side_effect = stamps
            with patch('tools.member_files.cv2.VideoCapture', return_value=cap):
                with self.assertRaisesRegex(ValueError, 'timestamps'):
                    list(images(self.rows[0], 700))
            cap.release.assert_called_once()

    def test_contact_sheet_only_decodes_enrollment_and_is_private(self):
        report, _ = self.run_review()
        with patch('tools.collection_review.images', side_effect=lambda r, i: iter([(0, self.image)])) as reader:
            contact_sheets(report, self.rows, self.root/'result')
        self.assertTrue(all(c.args[0]['split'] == 'enroll' for c in reader.call_args_list))
        self.assertEqual((self.root/'result/xuan_huan_review.jpg').stat().st_mode & 0o777, 0o600)
        self.assertIn('chờ nhóm xác minh', (self.root/'result/review.html').read_text())


if __name__ == '__main__':
    unittest.main()
