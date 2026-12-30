"""Synthetic embeddings and adapters; no enrolled people or real camera."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from src.config import DEFAULT_FACE_CONFIG, EnrollmentConfig, RecognitionConfig, load_config
from src.core.types import FaceDetection, Frame
from src.vision.enrollment import EnrollmentCollector
from src.vision.face_detector import VisionError
from tools import enroll_member


def vector(angle=0):
    result = np.zeros(128, np.float32)
    result[0], result[1] = np.cos(angle), np.sin(angle)
    return result


def face(pose="CENTER", **kwargs):
    nose_x = {"LEFT": 14., "CENTER": 20., "RIGHT": 26.}[pose]
    return FaceDetection((0., 0., 50., 60.), .99,
                         landmarks=((10., 20.), (30., 20.), (nose_x, 32.), (15., 45.), (25., 45.)),
                         **kwargs)


class Encoder:
    def __init__(self, vectors):
        self.vectors = iter(vectors)
        self.calls = 0

    def encode(self, image, detection):
        self.calls += 1
        return next(self.vectors)


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.config = EnrollmentConfig(2, 100, .9995, .5, .15, 20.)
        self.image = np.zeros((60, 50, 3), np.uint8)

    def collector(self, vectors, **changes):
        self.encoder = Encoder(vectors)
        return EnrollmentCollector(replace(self.config, **changes), self.encoder)

    def test_balanced_poses_are_required_and_samples_are_normalized(self):
        collector = self.collector([vector(i / 10) * 2 for i in range(6)])
        for timestamp, pose in enumerate(("CENTER", "CENTER", "LEFT", "LEFT", "RIGHT", "RIGHT")):
            self.assertTrue(collector.consider(self.image, [face(pose)], timestamp * 100))
            self.assertEqual(collector.complete, timestamp == 5)
        self.assertEqual(collector.pose_counts, {"LEFT": 2, "CENTER": 2, "RIGHT": 2})
        self.assertEqual(len(collector.samples), 6)
        for sample in collector.samples:
            self.assertEqual(sample.shape, (128,))
            self.assertAlmostEqual(float(np.linalg.norm(sample)), 1, places=6)
            self.assertFalse(sample.flags.writeable)
        self.assertFalse(collector.consider(self.image, [face()], 700))
        self.assertEqual(self.encoder.calls, 6)
        self.assertIn("no liveness", collector.message)

    def test_full_pose_is_not_overfilled_or_substituted_for_another_pose(self):
        collector = self.collector([vector(0), vector(.2)])
        collector.consider(self.image, [face()], 0)
        collector.consider(self.image, [face()], 100)
        self.assertFalse(collector.consider(self.image, [face()], 200))
        self.assertFalse(collector.complete)
        self.assertEqual(self.encoder.calls, 2)
        self.assertEqual(collector.pose_counts["CENTER"], 2)

    def test_interval_uses_accepted_samples_and_duplicates_reject_across_poses(self):
        collector = self.collector([vector(0), vector(0), vector(.2)])
        self.assertTrue(collector.consider(self.image, [face()], 0))
        self.assertFalse(collector.consider(self.image, [face("LEFT")], 50))
        self.assertEqual(self.encoder.calls, 1)
        self.assertFalse(collector.consider(self.image, [face("LEFT")], 100))
        self.assertIn("too similar", collector.message)
        self.assertTrue(collector.consider(self.image, [face("RIGHT")], 101))
        self.assertEqual(collector.pose_counts, {"LEFT": 0, "CENTER": 1, "RIGHT": 1})

    def test_no_face_multiple_faces_and_bad_quality_pause_without_encoding(self):
        collector = self.collector([])
        for timestamp, detections in enumerate(([], [face(), face("LEFT")],
                                                [face(quality_status="UNCERTAIN", quality_reasons=("BLUR",))])):
            self.assertFalse(collector.consider(self.image, detections, timestamp))
        self.assertEqual(collector.samples, [])
        self.assertEqual(self.encoder.calls, 0)

    def test_missing_or_invalid_landmarks_do_not_fabricate_a_pose(self):
        collector = self.collector([])
        for index, landmarks in enumerate(((), ((1, 2),), ((0, 0),) * 5,
                                           ((10, 20), (30, 20), (float("nan"), 32), (15, 45), (25, 45)))):
            self.assertFalse(collector.consider(self.image, [replace(face(), landmarks=landmarks)], index))
        self.assertEqual(self.encoder.calls, 0)

    def test_subject_switch_aborts_and_cannot_resume_with_original_subject(self):
        collector = self.collector([vector(0), vector(np.pi / 2), vector(0)])
        collector.consider(self.image, [face()], 0)
        with self.assertRaisesRegex(VisionError, "subject switch"):
            collector.consider(self.image, [face("LEFT")], 100)
        self.assertEqual(len(collector.samples), 1)
        self.assertFalse(collector.complete)
        with self.assertRaisesRegex(VisionError, "was aborted"):
            collector.consider(self.image, [face("RIGHT")], 200)
        self.assertEqual(self.encoder.calls, 2)

    def test_timestamps_are_checked_on_paused_frames_too(self):
        collector = self.collector([vector(0)])
        collector.consider(self.image, [], 100)
        for invalid in (99, -1, True, None, 100.0):
            with self.subTest(timestamp=invalid), self.assertRaises(ValueError):
                collector.consider(self.image, [face()], invalid)
        self.assertTrue(collector.consider(self.image, [face()], 100))

    def test_invalid_encoder_vectors_never_enter_samples(self):
        for invalid in (np.zeros(128), np.zeros(127), np.zeros((1, 128)),
                        np.ones(128, dtype=bool), np.ones(128, dtype=complex),
                        np.full(128, float("nan")), np.full(128, float("inf")), "bad"):
            with self.subTest(shape=getattr(invalid, "shape", None)):
                collector = self.collector([invalid])
                with self.assertRaises(VisionError):
                    collector.consider(self.image, [face()], 0)
                self.assertEqual(collector.samples, [])

    def test_encoder_array_cannot_mutate_anchor_or_accepted_sample(self):
        output = vector(0)
        collector = self.collector([output, vector(.2)])
        collector.consider(self.image, [face()], 0)
        output[:] = vector(np.pi / 2)
        self.assertTrue(collector.consider(self.image, [face("LEFT")], 100))
        np.testing.assert_array_equal(collector.samples[0], vector(0))

    def test_invalid_direct_configuration_is_rejected(self):
        for changes in ({"samples_per_pose": 0}, {"samples_per_pose": True},
                        {"sample_interval_ms": -1}, {"sample_interval_ms": 1.5},
                        {"duplicate_cosine_threshold": 1.01}, {"duplicate_cosine_threshold": float("nan")},
                        {"min_subject_similarity": -1.01}, {"yaw_threshold": 0},
                        {"timeout_seconds": float("inf")}, {"timeout_seconds": 0}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.collector([], **changes)


class Clock:
    now = 0.

    def __call__(self):
        return self.now


class Source:
    def __init__(self, clock, close_error=False):
        self.clock = clock
        self.close_error = close_error
        self.frames = 0
        self.closed = False

    def open(self):
        pass

    def info(self):
        return {"source": "SYNTHETIC_TEST_ONLY"}

    def read(self):
        self.clock.now += .1
        self.frames += 1
        return Frame(self.frames, round(self.clock.now * 1000), np.zeros((60, 50, 3), np.uint8))

    def close(self):
        self.closed = True
        if self.close_error:
            raise RuntimeError("release failed")


class UI:
    def __init__(self, response=True, error=None):
        self.response, self.error = response, error
        self.closed = False

    def show(self, frame, fps, analysis):
        if self.error is not None:
            raise self.error
        return self.response

    def close(self):
        self.closed = True


class Detector:
    def __init__(self, poses=("CENTER", "LEFT", "RIGHT")):
        self.poses = iter(poses)

    def detect(self, image):
        return [face(next(self.poses, "CENTER"))]


class EnrollmentCommandTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        recognition = RecognitionConfig(self.root / "synthetic.onnx", "0" * 64,
                                        self.root / "private/gallery.npz", ("member_001",), .5, .1, 3, 9)
        self.config = replace(load_config(), stage=2, warmup_frames=0, log_directory=self.root / "logs",
                              recognition=recognition, enrollment=EnrollmentConfig(1, 0, .9995, .5, .15, 2.),
                              face_detector=load_config(DEFAULT_FACE_CONFIG).face_detector)
        self.clock = Clock()
        self.source = Source(self.clock)
        self.ui = UI()

    def command(self, extra=(), *, gallery=None, detector=None, encoder=None):
        output, errors = io.StringIO(), io.StringIO()
        with (patch.object(enroll_member, "load_config", return_value=self.config),
              patch.object(enroll_member, "load_gallery", return_value=gallery or {}),
              patch.object(enroll_member, "SFaceEncoder", return_value=encoder or Encoder([vector(0), vector(.2), vector(.4)])) as model,
              patch.object(enroll_member, "FaceDetector", return_value=detector or Detector()),
              patch.object(enroll_member, "WebcamSource", return_value=self.source) as source_factory,
              patch.object(enroll_member, "OverlayUI", return_value=self.ui),
              patch.object(enroll_member.time, "perf_counter", self.clock),
              patch.object(enroll_member, "save_gallery") as saved,
              redirect_stdout(output), redirect_stderr(errors)):
            code = enroll_member.main(["--config", str(self.root / "synthetic.yaml"), *extra])
        return code, saved, model, source_factory, errors.getvalue()

    def test_complete_enrollment_saves_only_balanced_samples_and_locked_audit(self):
        code, saved, _, _, _ = self.command()
        self.assertEqual(code, 0)
        saved.assert_called_once()
        self.assertEqual(saved.call_args.args[1]["member_001"].shape, (3, 128))
        self.assertFalse(saved.call_args.kwargs["overwrite"])
        self.assertTrue(self.source.closed)
        self.assertTrue(self.ui.closed)
        records = [json.loads(line) for path in self.config.log_directory.glob("*.jsonl")
                   for line in path.read_text().splitlines()]
        self.assertTrue(all(record["decision"] == "DENY" and record["auth_status"] == "LOCKED" for record in records))
        self.assertEqual(sum(record["event"] == "enrollment_sample_accepted" for record in records), 3)

    def test_outsider_id_and_existing_member_are_rejected_before_camera(self):
        for extra, gallery in ((("--member", "outsider_001"), {}),
                               ((), {"member_001": np.stack([vector(0)])})):
            with self.subTest(extra=extra):
                code, saved, model, source_factory, _ = self.command(extra, gallery=gallery)
                self.assertEqual(code, 1)
                saved.assert_not_called()
                model.assert_not_called()
                source_factory.assert_not_called()

    def test_explicit_replace_overwrites_existing_gallery_only_after_complete(self):
        self.config.recognition.database_path.parent.mkdir(parents=True)
        self.config.recognition.database_path.write_bytes(b"SYNTHETIC_TEST_ONLY")
        code, saved, _, _, _ = self.command(("--replace",), gallery={"member_001": np.stack([vector(.7)])})
        self.assertEqual(code, 0)
        self.assertTrue(saved.call_args.kwargs["overwrite"])
        self.assertEqual(saved.call_args.args[1]["member_001"].shape, (3, 128))

    def test_cancel_and_timeout_never_save_partial_samples(self):
        self.ui.response = False
        code, saved, _, _, _ = self.command()
        self.assertEqual(code, 1)
        saved.assert_not_called()
        self.assertTrue(self.source.closed and self.ui.closed)
        self.source = Source(self.clock)
        self.ui = UI()
        code, saved, _, _, errors = self.command(("--seconds", ".25"), detector=Detector(("CENTER",) * 5))
        self.assertEqual(code, 1)
        self.assertIn("timed out", errors)
        saved.assert_not_called()
        self.assertTrue(self.source.closed and self.ui.closed)

    def test_subject_switch_and_interrupt_never_save(self):
        code, saved, _, _, errors = self.command(encoder=Encoder([vector(0), vector(np.pi / 2)]))
        self.assertEqual(code, 1)
        self.assertIn("subject switch", errors)
        saved.assert_not_called()
        self.assertTrue(self.source.closed and self.ui.closed)
        self.source = Source(self.clock)
        self.ui = UI(error=KeyboardInterrupt())
        code, saved, _, _, _ = self.command()
        self.assertEqual(code, 130)
        saved.assert_not_called()
        self.assertTrue(self.source.closed and self.ui.closed)

    def test_cleanup_failure_blocks_save_without_hiding_original_error(self):
        self.source.close_error = True
        self.ui.error = RuntimeError("display failed")
        code, saved, _, _, errors = self.command()
        self.assertEqual(code, 1)
        self.assertIn("display failed", errors)
        self.assertIn("release failed", errors)
        saved.assert_not_called()
        self.assertTrue(self.source.closed and self.ui.closed)

    def test_cleanup_failure_after_complete_collection_still_prevents_save(self):
        self.source.close_error = True
        code, saved, _, _, errors = self.command()
        self.assertEqual(code, 1)
        self.assertIn("cleanup failed", errors)
        saved.assert_not_called()
        self.assertTrue(self.source.closed and self.ui.closed)

    def test_invalid_time_and_template_budget_fail_before_acquisition(self):
        for extra in (("--seconds", "nan"), ("--seconds", "0"), ("--seconds", "-1")):
            with self.subTest(extra=extra):
                code, saved, _, source_factory, _ = self.command(extra)
                self.assertEqual(code, 1)
                saved.assert_not_called()
                source_factory.assert_not_called()
        self.config = replace(self.config, recognition=replace(self.config.recognition, max_templates_per_member=2))
        code, saved, _, source_factory, _ = self.command()
        self.assertEqual(code, 1)
        saved.assert_not_called()
        source_factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
