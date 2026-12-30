"""A test allowlist may subset reviewed templates, never create new members."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from src.config import ROOT, load_config
from src.vision.face_recognizer import load_gallery, save_gallery
from tools.subset_member_gallery import subset


class SubsetMemberGalleryTests(unittest.TestCase):
    def fixture(self, directory):
        cfg = load_config(ROOT/'config/crowd_auth.yaml')
        path = Path(directory)/'source.npz'
        vectors = np.eye(128, dtype=np.float32)
        save_gallery(path, {'xuan_huan': vectors[:2], 'anh_hao': vectors[2:4]},
                     cfg.recognition.model_sha256, cfg.recognition.allowed_member_ids, 64)
        return replace(cfg, recognition=replace(cfg.recognition, database_path=path))

    def test_subset_copies_only_huan_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = self.fixture(directory)
            before = cfg.recognition.database_path.read_bytes()
            target = Path(directory)/'subset'
            with patch('tools.subset_member_gallery.load_config', return_value=cfg):
                result = subset('unused.yaml', ['xuan_huan'], target)
            self.assertTrue(result['source_gallery_unchanged'])
            self.assertEqual(cfg.recognition.database_path.read_bytes(), before)
            self.assertEqual(set(load_gallery(target/'members.npz', cfg.recognition.model_sha256, ['xuan_huan'], 64)), {'xuan_huan'})

    def test_no_new_identity_duplicate_or_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = self.fixture(directory)
            target = Path(directory)/'subset'
            with patch('tools.subset_member_gallery.load_config', return_value=cfg):
                for members in (['unreviewed'], ['xuan_huan', 'xuan_huan']):
                    with self.assertRaises(ValueError):
                        subset('unused.yaml', members, target)
                target.mkdir()
                with self.assertRaises(FileExistsError):
                    subset('unused.yaml', ['xuan_huan'], target)


if __name__ == '__main__':
    unittest.main()
