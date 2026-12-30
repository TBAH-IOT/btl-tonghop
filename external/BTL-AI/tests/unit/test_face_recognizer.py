"""SFace contracts and private open-set matching with synthetic embeddings only."""

from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from src.config import RecognitionConfig
from src.core.types import FaceDetection
from src.vision.face_detector import VisionError
from src.vision.face_recognizer import SFaceEncoder, load_gallery, match_embedding, save_gallery


def vector(index=0):
    result = np.zeros(128, np.float32)
    result[index] = 1
    return result


class FaceRecognizerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.model = self.root / "sface.onnx"
        self.model.write_bytes(b"synthetic SFace model; engine is mocked")
        self.digest = hashlib.sha256(self.model.read_bytes()).hexdigest()
        self.database = self.root / "private/gallery.npz"
        self.allowed = ("member_001", "member_002")
        self.config = RecognitionConfig(
            model_path=self.model, model_sha256=self.digest, database_path=self.database,
            allowed_member_ids=self.allowed, similarity_threshold=0.6, match_margin=0.1,
            stable_frames=3, max_templates_per_member=5,
        )
        self.engine = Mock()
        self.engine.alignCrop.return_value = np.zeros((112, 112, 3), np.uint8)
        self.engine.feature.return_value = np.arange(1, 129, dtype=np.float32).reshape((1, 128))
        self.factory = Mock(return_value=self.engine)
        self.image = np.zeros((128, 128, 3), np.uint8)
        self.detection = FaceDetection(
            bbox=(10, 10, 90, 100), confidence=0.95,
            landmarks=((30, 40), (70, 40), (50, 60), (35, 80), (65, 80)),
        )

    def save(self, gallery, **kwargs):
        save_gallery(self.database, gallery, self.digest, self.allowed, 5, **kwargs)

    def load(self, **kwargs):
        return load_gallery(
            self.database, kwargs.get("digest", self.digest),
            kwargs.get("allowed", self.allowed), kwargs.get("maximum", 5),
        )

    def write_archive(self, matrix=None, member_ids=None, digest=None, schema=1):
        self.database.parent.mkdir(parents=True, exist_ok=True)
        np.savez(self.database, metadata=np.asarray(json.dumps({
            "schema_version": schema, "model_sha256": self.digest if digest is None else digest,
            "member_ids": ["member_001"] if member_ids is None else member_ids,
        })), templates_0=np.asarray([vector()]) if matrix is None else matrix)

    def test_encoder_verifies_model_and_initializes_cpu(self):
        SFaceEncoder(self.config, self.factory)
        self.factory.assert_called_once_with(str(self.model), "", cv2.dnn.DNN_BACKEND_OPENCV, cv2.dnn.DNN_TARGET_CPU)

    def test_encoder_aligns_yunet_row_and_returns_normalized_float32(self):
        encoder = SFaceEncoder(self.config, self.factory)
        result = encoder.encode(self.image, self.detection)
        self.assertEqual(result.shape, (128,))
        self.assertEqual(result.dtype, np.float32)
        self.assertAlmostEqual(float(np.linalg.norm(result)), 1, places=6)
        arguments = self.engine.alignCrop.call_args.args
        self.assertIs(arguments[0], self.image)
        expected_row = [10, 10, 80, 90, 30, 40, 70, 40, 50, 60, 35, 80, 65, 80, 0.95]
        np.testing.assert_allclose(arguments[1], expected_row)
        self.assertEqual(arguments[1].dtype, np.float32)
        self.assertIs(self.engine.feature.call_args.args[0], self.engine.alignCrop.return_value)

    def test_missing_and_corrupt_models_fail_before_engine_creation(self):
        self.model.unlink()
        with self.assertRaisesRegex(VisionError, "model is missing"):
            SFaceEncoder(self.config, self.factory)
        self.model.write_bytes(b"wrong model")
        with self.assertRaisesRegex(VisionError, "SHA256 mismatch"):
            SFaceEncoder(self.config, self.factory)
        self.factory.assert_not_called()

    def test_invalid_frame_landmarks_and_quality_fail_before_alignment(self):
        encoder = SFaceEncoder(self.config, self.factory)
        for image in (None, np.zeros((8, 8), np.uint8), np.zeros((0, 8, 3), np.uint8), self.image.astype(np.float32)):
            with self.subTest(image=getattr(image, "shape", None)), self.assertRaises(VisionError):
                encoder.encode(image, self.detection)
        for detection in (
            replace(self.detection, quality_status="UNCERTAIN"),
            replace(self.detection, quality_reasons=("BLUR",)),
            replace(self.detection, landmarks=()),
            replace(self.detection, landmarks=self.detection.landmarks[:4]),
            replace(self.detection, landmarks=((float("nan"), 1), *self.detection.landmarks[1:])),
            replace(self.detection, landmarks=((-1, 1), *self.detection.landmarks[1:])),
            replace(self.detection, bbox=(10, 10, 5, 100)),
        ):
            with self.subTest(detection=detection), self.assertRaises(VisionError):
                encoder.encode(self.image, detection)
        self.engine.alignCrop.assert_not_called()

    def test_invalid_features_and_backend_errors_fail_closed(self):
        encoder = SFaceEncoder(self.config, self.factory)
        for feature in (
            np.zeros((1, 128), np.float32), np.full((1, 128), np.nan),
            np.ones((1, 127)), np.ones((128, 1)), np.ones((1, 128), dtype=object),
        ):
            with self.subTest(shape=feature.shape), self.assertRaises(VisionError):
                self.engine.feature.return_value = feature
                encoder.encode(self.image, self.detection)
        self.engine.alignCrop.side_effect = RuntimeError("alignment failed")
        with self.assertRaisesRegex(VisionError, "encoding failed"):
            encoder.encode(self.image, self.detection)

    def test_missing_and_empty_gallery_are_supported(self):
        self.assertEqual(self.load(), {})
        self.save({})
        self.assertEqual(self.load(), {})
        match = match_embedding(vector(), {}, 0.6, 0.1)
        self.assertEqual((match.identity, match.score, match.reason), ("UNKNOWN", None, "NOT_ENROLLED"))

    def test_roundtrip_numeric_templates_and_private_permissions(self):
        self.save({"member_001": np.asarray([vector() * 3, vector(1) * 4])})
        gallery = self.load()
        np.testing.assert_array_equal(gallery["member_001"], np.asarray([vector(), vector(1)]))
        self.assertEqual(gallery["member_001"].dtype, np.float32)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.database.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(self.database.parent.stat().st_mode), 0o700)
        self.assertEqual(list(self.database.parent.glob("*.part")), [])
        with np.load(self.database, allow_pickle=False) as archive:
            for name in archive.files:
                self.assertNotEqual(archive[name].dtype.kind, "O")

    def test_overwrite_requires_explicit_boolean_true(self):
        self.save({"member_001": np.asarray([vector()])})
        original = self.database.read_bytes()
        for overwrite in (False, 1, "true", None):
            with self.subTest(overwrite=overwrite), self.assertRaises(VisionError):
                self.save({"member_001": np.asarray([vector(1)])}, overwrite=overwrite)
            self.assertEqual(self.database.read_bytes(), original)
        self.save({"member_001": np.asarray([vector(1)])}, overwrite=True)
        np.testing.assert_array_equal(self.load()["member_001"], np.asarray([vector(1)]))

    def test_invalid_gallery_data_and_outsider_ids_never_save(self):
        for gallery in (
            {"outsider_001": np.asarray([vector()])},
            {"member_001": np.ones((1, 127))}, {"member_001": np.zeros((1, 128))},
            {"member_001": np.full((1, 128), np.nan)},
            {"member_001": np.ones((6, 128))}, {"member_001": np.ones((1, 128), dtype=object)},
        ):
            with self.subTest(keys=list(gallery)), self.assertRaises(VisionError):
                self.save(gallery)
            self.assertFalse(self.database.exists())

    def test_corrupt_stale_wrong_member_and_unsafe_pickle_archives_fail_loading(self):
        self.database.parent.mkdir(parents=True)
        self.database.write_bytes(b"not an NPZ archive")
        with self.assertRaises(VisionError):
            self.load()
        for kwargs in (
            {"digest": "0" * 64}, {"schema": 99}, {"member_ids": ["outsider_001"]},
            {"matrix": np.ones((1, 127))}, {"matrix": np.full((1, 128), np.inf)},
            {"matrix": np.asarray([{"unsafe": "object"}], dtype=object)},
        ):
            with self.subTest(kwargs=list(kwargs)), self.assertRaises(VisionError):
                self.write_archive(**kwargs)
                self.load()

    def test_load_enforces_current_template_limit(self):
        self.save({"member_001": np.asarray([vector(), vector(1)])})
        with self.assertRaisesRegex(VisionError, "max_templates"):
            self.load(maximum=1)

    def test_atomic_publish_failure_preserves_old_gallery_and_cleans_private_temp(self):
        self.save({"member_001": np.asarray([vector()])})
        original = self.database.read_bytes()
        with patch("src.vision.face_recognizer.os.replace", side_effect=OSError("publish failed")):
            with self.assertRaises(VisionError):
                self.save({"member_001": np.asarray([vector(1)])}, overwrite=True)
        self.assertEqual(self.database.read_bytes(), original)
        self.assertEqual(list(self.database.parent.glob("*.part")), [])

    def test_new_gallery_publish_refuses_a_concurrently_created_file(self):
        competing_content = b"another process published first"

        def competing_publish(source, destination):
            Path(destination).write_bytes(competing_content)
            raise FileExistsError("another process published first")

        with patch("src.vision.face_recognizer.os.link", side_effect=competing_publish):
            with self.assertRaises(VisionError):
                self.save({"member_001": np.asarray([vector()])})
        self.assertEqual(self.database.read_bytes(), competing_content)
        self.assertEqual(list(self.database.parent.glob("*.part")), [])

    def test_matching_accepts_member_and_rejects_out_of_set_direction(self):
        gallery = {"member_001": np.asarray([vector()])}
        member = match_embedding(vector() * 2, gallery, 0.6, 0.1)
        self.assertEqual((member.identity, member.reason), ("member_001", "MATCHED"))
        stranger = match_embedding(vector(1), gallery, 0.6, 0.1)
        self.assertEqual((stranger.identity, stranger.reason), ("UNKNOWN", "BELOW_THRESHOLD"))

    def test_matching_requires_threshold_plus_margin(self):
        query = vector() * 0.65 + vector(1) * math.sqrt(1 - 0.65 ** 2)
        result = match_embedding(query, {"member_001": np.asarray([vector()])}, 0.6, 0.1)
        self.assertEqual((result.identity, result.reason), ("UNKNOWN", "BELOW_THRESHOLD"))

    def test_matching_requires_lead_over_second_member_and_rejects_ties(self):
        almost_same = vector() * 0.98 + vector(1) * math.sqrt(1 - 0.98 ** 2)
        gallery = {"member_001": np.asarray([vector()]), "member_002": np.asarray([almost_same])}
        result = match_embedding(vector(), gallery, 0.6, 0.1)
        self.assertEqual((result.identity, result.reason), ("UNKNOWN", "INSUFFICIENT_MARGIN"))
        gallery["member_002"] = np.asarray([vector()])
        self.assertEqual(match_embedding(vector(), gallery, 0.6, 0).identity, "UNKNOWN")

    def test_matching_uses_mean_of_three_best_templates_instead_of_single_max(self):
        gallery = {"member_001": np.asarray([vector(), vector(), vector(1), -vector()])}
        result = match_embedding(vector(), gallery, 0.7, 0)
        self.assertEqual(result.identity, "UNKNOWN")
        self.assertAlmostEqual(result.score, 2 / 3)

    def test_matching_rejects_invalid_numeric_data_even_when_gallery_is_empty(self):
        for query in (np.zeros(128), np.ones(127), np.full(128, np.nan), np.ones(128, dtype=object)):
            with self.subTest(shape=query.shape), self.assertRaises(VisionError):
                match_embedding(query, {}, 0.6, 0.1)
        for threshold, margin in ((float("nan"), 0), (0.5, -1), (True, 0), (0.5, float("inf"))):
            with self.subTest(threshold=threshold, margin=margin), self.assertRaises(VisionError):
                match_embedding(vector(), {}, threshold, margin)
if __name__ == "__main__":
    unittest.main()
