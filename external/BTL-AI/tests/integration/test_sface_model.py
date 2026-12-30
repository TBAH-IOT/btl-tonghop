"""Real SFace wiring smoke on duplicated public assignment imagery.

This synthetic composition checks model integration, not biometric accuracy,
independent subjects, anti-spoofing, or control authorization. Embeddings remain
in memory or a temporary directory; the default member gallery is never used.
"""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

import numpy as np

from src.config import DEFAULT_MEMBER_CONFIG, ROOT, load_config
from src.core.types import Frame
from src.vision.face_detector import FaceDetector
from src.vision.face_recognizer import SFaceEncoder, load_gallery, match_embedding, save_gallery
from src.vision.pipeline import FacePipeline
from tests.integration.test_face_pipeline import composed_assignment_faces


_SFACE_MODEL = ROOT / "models/public_models/face_recognition_sface_2021dec.onnx"


@unittest.skipUnless(_SFACE_MODEL.is_file(), "Optional pinned SFace binary is not installed")
class SFaceModelTests(unittest.TestCase):
    def test_real_encoder_private_gallery_roundtrip_and_stable_pipeline_match(self):
        config = load_config(DEFAULT_MEMBER_CONFIG)
        image = composed_assignment_faces()
        original = image.copy()
        detections = FaceDetector(config.face_detector).detect(image)
        self.assertEqual(len(detections), 2)
        self.assertTrue(all(detection.quality_status == "GOOD" for detection in detections))

        encoder = SFaceEncoder(config.recognition)
        embeddings = [encoder.encode(image, detection) for detection in detections]
        for embedding in embeddings:
            self.assertEqual(embedding.shape, (128,))
            self.assertEqual(embedding.dtype, np.float32)
            self.assertTrue(np.isfinite(embedding).all())
            self.assertAlmostEqual(float(np.linalg.norm(embedding)), 1, places=6)
        # Both crops originate from the same public face in image.png, duplicated
        # at two locations. This similarity is a deterministic wiring check.
        self.assertGreater(float(embeddings[0] @ embeddings[1]), 0.9)

        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "private/synthetic-members.npz"
            recognition = replace(config.recognition, database_path=database, stable_frames=2)
            save_gallery(
                database, {"member_001": np.asarray([embeddings[0]])},
                recognition.model_sha256, recognition.allowed_member_ids,
                recognition.max_templates_per_member,
            )
            gallery = load_gallery(
                database, recognition.model_sha256, recognition.allowed_member_ids,
                recognition.max_templates_per_member,
            )
            np.testing.assert_allclose(gallery["member_001"][0], embeddings[0], atol=1e-7)
            match = match_embedding(
                embeddings[1], gallery, recognition.similarity_threshold, recognition.match_margin,
            )
            self.assertEqual((match.identity, match.reason), ("member_001", "MATCHED"))

            pipeline = FacePipeline(replace(config, recognition=recognition))
            initial = pipeline.process(Frame(0, 1000, image))
            stable = pipeline.process(Frame(1, 1033, image))
            self.assertEqual(len(initial.identities), 2)
            self.assertTrue(all(identity.identity == "UNKNOWN" and identity.reason == "STABILIZING"
                                for identity in initial.identities))
            self.assertEqual(len(stable.identities), 2)
            self.assertTrue(all(identity.identity == "member_001" and identity.reason == "MATCHED"
                                for identity in stable.identities))
            self.assertEqual([track.track_id for track in initial.tracks],
                             [track.track_id for track in stable.tracks])
        self.assertFalse(database.exists())
        np.testing.assert_array_equal(image, original)


if __name__ == "__main__":
    unittest.main()
