"""Presentation integrity checks; not additional PAD trials."""

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from tools.build_pad_presentation import build_slides, load_evidence, validate_evidence, validate_slides, write_pptx


class PresentationTests(unittest.TestCase):
    def setUp(self):
        self.evidence = load_evidence()

    def test_full_attempt_denominators_and_recorded_scope_stay_visible(self):
        slides = build_slides(self.evidence)
        validate_slides(slides)
        all_text = '\n'.join(s.get('text', '') for slide in slides for s in slide)
        for required in ('19 LIVE · 55 SPOOF · 6 UNKNOWN', '5/60 = 8,33%', '1/20 = 5,00%',
                         '124/132', 'không phải accuracy 100%', 'không cộng vào mẫu số'):
            self.assertIn(required, all_text)

    def test_selected_74_cannot_be_used_as_full_source(self):
        data = deepcopy(self.evidence)
        data['test']['all_attempts']['counts']['trials_total'] = 74
        with self.assertRaisesRegex(ValueError, 'full 80'):
            validate_evidence(data)

    def test_nonresponse_denominator_cannot_be_changed_by_filtering(self):
        data = deepcopy(self.evidence)
        data['test']['all_attempts']['denominators']['apnrr_percent']['denominator'] = 55
        with self.assertRaisesRegex(ValueError, 'all original attempts'):
            validate_evidence(data)

    def test_unmeasured_demo_ids_cannot_be_marked_complete(self):
        data = deepcopy(self.evidence)
        data['recorded']['unmeasured_pilot_ids'] = 0
        with self.assertRaisesRegex(ValueError, '20-ID pilot'):
            validate_evidence(data)

    def test_pptx_contains_editable_text_not_face_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'slides.pptx'
            write_pptx(build_slides(self.evidence), target)
            with zipfile.ZipFile(target) as archive:
                self.assertIsNone(archive.testzip())
                self.assertFalse(any('/media/' in n for n in archive.namelist()))
                for name in archive.namelist():
                    ET.fromstring(archive.read(name))
                slides = [n for n in archive.namelist() if n.startswith('ppt/slides/slide') and n.endswith('.xml')]
                self.assertEqual(len(slides), 8)
                texts = '\n'.join(archive.read(n).decode() for n in slides)
                self.assertIn('<a:t xml:space="preserve">', texts)
            with self.assertRaises(FileExistsError):
                write_pptx(build_slides(self.evidence), target)


if __name__ == '__main__':
    unittest.main()
