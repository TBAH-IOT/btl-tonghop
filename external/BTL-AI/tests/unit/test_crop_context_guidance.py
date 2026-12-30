"""UI crop diagnostics describe current geometry without relaxing PAD gates."""
import unittest
from types import SimpleNamespace

import numpy as np

from src.core.types import FaceDetection, FaceTrack, Frame
from src.vision.observation import describe_frame, describe_crop_contexts


class CropContextGuidanceTests(unittest.TestCase):
    def test_current_other_face_remains_a_blocker_even_when_low_quality(self):
        raw = np.zeros((480, 640, 3), np.uint8)
        first = FaceDetection((200., 180., 280., 280.), .99)
        other = FaceDetection((340., 180., 390., 280.), .85, quality_status='UNCERTAIN', quality_reasons=('LOW_CONFIDENCE',))
        tracks = tuple(FaceTrack(i, f.bbox, f.confidence, f.quality_status, f.quality_reasons, 1000)
                       for i, f in enumerate((first, other), 1))
        pad = SimpleNamespace(crop_scale=2.7, min_crop_scale=2.)
        observation = describe_frame(Frame(1, 1000, raw), (first, other), pad)
        result = describe_crop_contexts(observation, tracks, pad)
        self.assertEqual(result[0].blocking_track_ids, (2,))
        self.assertEqual(result[0].bbox, tuple(observation['faces'][0]['effective_crop_xyxy']))
        self.assertFalse(raw.any())

    def test_missing_context_is_visible_and_no_context_is_invented_for_missing_track(self):
        face = FaceDetection((100., 50., 300., 350.), .99)
        frame = Frame(1, 1000, np.zeros((480, 640, 3), np.uint8))
        pad = SimpleNamespace(crop_scale=2.7, min_crop_scale=2.)
        track = FaceTrack(1, face.bbox, .99, 'GOOD', (), 1000)
        observation = describe_frame(frame, (face,), pad)
        self.assertIsNone(describe_crop_contexts(observation, (track,), pad)[0].bbox)
        missing = FaceTrack(1, face.bbox, .99, 'UNCERTAIN', (), 900, tracking_status='OCCLUDED')
        self.assertEqual(describe_crop_contexts(observation, (missing,), pad), ())
        self.assertEqual(describe_crop_contexts(observation, (track,), None), ())


if __name__ == '__main__':
    unittest.main()
