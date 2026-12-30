"""Offline geometry never removes other-face refusal or minimum context."""
import unittest

from src.core.types import FaceDetection
from tools.audit_crowd_crops import choose_scale, context


class CrowdCropAuditTests(unittest.TestCase):
    def test_one_factor_can_find_clear_context_with_original_minimum(self):
        face = FaceDetection((200., 180., 280., 280.), .99)
        other = FaceDetection((340., 180., 390., 280.), .99)
        faces = (face, other)
        self.assertEqual(context(face, faces, (480, 640, 3), 2.7, 2.)[1], 'PAD_CROP_OTHER_FACE')
        scale, box = choose_scale(face, faces, (480, 640, 3), 2.7, 2.)
        self.assertIsNotNone(box)
        self.assertGreaterEqual(scale, 2.)
        self.assertLess(scale, 2.7)
        self.assertEqual(context(face, faces, (480, 640, 3), scale, 2.)[1], 'CLEAR')

    def test_packed_faces_cannot_be_made_clear_by_shrinking_below_minimum(self):
        face = FaceDetection((200., 180., 280., 280.), .99)
        other = FaceDetection((285., 180., 335., 280.), .99)
        self.assertEqual(choose_scale(face, (face, other), (480, 640, 3), 2.7, 2.), (None, None))

    def test_oversized_face_or_duplicate_detection_is_not_rescued(self):
        large = FaceDetection((200., 50., 400., 350.), .99)
        self.assertEqual(choose_scale(large, (large,), (480, 640, 3), 2.7, 2.), (None, None))
        face = FaceDetection((200., 180., 280., 280.), .99)
        duplicate = FaceDetection(face.bbox, .98)
        self.assertEqual(choose_scale(face, (face, duplicate), (480, 640, 3), 2.7, 2.), (None, None))


if __name__ == '__main__':
    unittest.main()
