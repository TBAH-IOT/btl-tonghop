from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import yaml

from src.config import ConfigError, DEFAULT_CONFIG, DEFAULT_FACE_CONFIG, DEFAULT_MEMBER_CONFIG, DEFAULT_LIVENESS_CONFIG, DEFAULT_AUTH_CONFIG, ROOT, load_config


class ConfigTests(unittest.TestCase):
    def test_auth_config_keeps_models_and_binds_rights_to_liveness_deadline(self):
        config = load_config(DEFAULT_AUTH_CONFIG)
        liveness = load_config(DEFAULT_LIVENESS_CONFIG)
        self.assertEqual(config.stage, 4)
        self.assertEqual(config.pad, liveness.pad)
        self.assertEqual(config.challenge, liveness.challenge)
        self.assertEqual(config.recognition, liveness.recognition)
        self.assertLessEqual(config.authorization.session_max_ms, config.challenge.valid_for_ms)
        self.assertIsNone(liveness.authorization)

    def test_auth_config_rejects_invalid_freshness_and_extended_sessions(self):
        original = yaml.safe_load(DEFAULT_AUTH_CONFIG.read_text())
        changes = [("max_frame_age_ms", True), ("max_frame_age_ms", 0),
                   ("max_observation_gap_ms", 501), ("max_observation_gap_ms", 250),
                   ("session_max_ms", 10001), ("session_max_ms", -1)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "auth.yaml"
            for key, value in changes:
                with self.subTest(key=key, value=value):
                    raw = deepcopy(original)
                    raw["authorization"][key] = value
                    path.write_text(yaml.safe_dump(raw))
                    with self.assertRaises(ConfigError):
                        load_config(path)

    def test_default_config_is_webcam_only_with_project_relative_logs(self):
        config = load_config()
        self.assertEqual(config.camera.device, 0)
        self.assertEqual(config.camera.width, 640)
        self.assertEqual(config.log_directory, ROOT / "logs/private")

    def test_rejects_unsafe_or_mistyped_config(self):
        original = yaml.safe_load(DEFAULT_CONFIG.read_text())
        changes = [
            ("camera", "device", -1), ("camera", "device", True),
            ("camera", "width", 0), ("camera", "height", "480"),
            ("camera", "fps", float("inf")), ("camera", "fps", float("nan")),
            ("camera", "backend", "rtsp"), ("camera", "backend", []),
            ("preview", "mirror", "false"), ("preview", "window_title", ""),
            ("benchmark", "duration_seconds", 0), ("benchmark", "warmup_frames", -1),
            ("logging", "directory", None),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.yaml"
            for section, key, value in changes:
                with self.subTest(section=section, key=key, value=value):
                    raw = deepcopy(original)
                    raw[section][key] = value
                    path.write_text(yaml.safe_dump(raw))
                    with self.assertRaises(ConfigError):
                        load_config(path)

    def test_rejects_unknown_keys_instead_of_silent_typo(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.yaml"
            path.write_text(DEFAULT_CONFIG.read_text() + "\ncamrea: {}\n")
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_missing_file_has_readable_error(self):
        with self.assertRaisesRegex(ConfigError, "Không đọc được"):
            load_config(Path("/nonexistent/btl-config.yaml"))

    def test_faces_config_resolves_model_and_keeps_baseline_stage_zero(self):
        config = load_config(DEFAULT_FACE_CONFIG)
        self.assertEqual(config.stage, 1)
        self.assertTrue(config.face_detector.model_path.is_absolute())
        self.assertEqual(len(config.face_detector.model_sha256), 64)
        self.assertGreater(config.face_detector.top_k, 1)
        self.assertEqual(load_config().stage, 0)

    def test_rejects_invalid_face_and_tracker_parameters(self):
        original = yaml.safe_load(DEFAULT_FACE_CONFIG.read_text())
        changes = [
            ("face_detector", "score_threshold", 1.1),
            ("face_detector", "nms_threshold", 0),
            ("face_detector", "top_k", 0),
            ("face_detector", "min_face_size", -1),
            ("face_detector", "min_blur_variance", float("nan")),
            ("face_detector", "min_quality_score", .5),
            ("face_detector", "model_sha256", "wrong"),
            ("tracker", "min_iou", 0),
            ("tracker", "ambiguity_margin", 1.1),
            ("tracker", "max_missing_ms", -1),
            ("tracker", "reacquire_max_ms", 501),
            ("tracker", "reacquire_max_ms", -1),
            ("tracker", "reacquire_min_iou", .1),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "faces.yaml"
            for section, key, value in changes:
                with self.subTest(section=section, key=key):
                    raw = deepcopy(original)
                    raw[section][key] = value
                    path.write_text(yaml.safe_dump(raw))
                    with self.assertRaises(ConfigError):
                        load_config(path)

    def test_old_face_config_without_recovery_keys_remains_supported(self):
        raw = yaml.safe_load(DEFAULT_FACE_CONFIG.read_text())
        raw["tracker"].pop("reacquire_max_ms")
        raw["tracker"].pop("reacquire_min_iou")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.yaml"
            path.write_text(yaml.safe_dump(raw))
            self.assertEqual(load_config(path).tracker.reacquire_max_ms, 0)

    def test_member_config_has_only_one_allowed_member_and_private_gallery(self):
        config = load_config(DEFAULT_MEMBER_CONFIG)
        self.assertEqual(config.stage, 2)
        self.assertEqual(config.recognition.allowed_member_ids, ("member_001",))
        self.assertEqual(config.recognition.database_path, ROOT / "data/processed/members.npz")
        self.assertEqual(config.enrollment.samples_per_pose * 3, 30)

    def test_liveness_config_reuses_private_gallery_and_keeps_thresholds_separate(self):
        config = load_config(DEFAULT_LIVENESS_CONFIG)
        self.assertEqual(config.stage, 3)
        self.assertEqual(config.recognition.database_path, load_config(DEFAULT_MEMBER_CONFIG).recognition.database_path)
        self.assertLess(config.pad.spoof_threshold, config.pad.live_threshold)
        self.assertLess(config.challenge.center_threshold, config.challenge.turn_threshold)
        self.assertEqual(config.challenge.turns, 3)

    def test_rejects_invalid_pad_and_challenge_parameters(self):
        original = yaml.safe_load(DEFAULT_LIVENESS_CONFIG.read_text())
        changes = [
            ("pad", "model_sha256", "bad"), ("pad", "model_path", ""),
            ("pad", "live_threshold", float("nan")), ("pad", "spoof_threshold", .95),
            ("pad", "min_crop_scale", 1), ("pad", "crop_scale", 1.5),
            ("pad", "stable_frames", 0), ("challenge", "turns", True),
            ("challenge", "center_threshold", .2), ("challenge", "hold_ms", 6000),
            ("challenge", "step_timeout_ms", 40000), ("challenge", "hold_frames", 0),
            ("challenge", "max_observation_gap_ms", 0), ("challenge", "valid_for_ms", -1),
            ("challenge", "retry_cooldown_ms", -1),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "liveness.yaml"
            for section, key, value in changes:
                with self.subTest(section=section, key=key):
                    raw = deepcopy(original)
                    raw[section][key] = value
                    path.write_text(yaml.safe_dump(raw))
                    with self.assertRaises(ConfigError):
                        load_config(path)

    def test_rejects_outsider_enrollment_and_bad_recognition_config(self):
        original = yaml.safe_load(DEFAULT_MEMBER_CONFIG.read_text())
        changes = [
            ("recognition", "allowed_member_ids", ["member_001", "outsider_001"]),
            ("recognition", "model_sha256", "bad"),
            ("recognition", "database_path", ""),
            ("recognition", "similarity_threshold", float("nan")),
            ("recognition", "match_margin", .8),
            ("recognition", "stable_frames", 0),
            ("enrollment", "samples_per_pose", 30),
            ("enrollment", "sample_interval_ms", 0),
            ("enrollment", "min_subject_similarity", 2),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "members.yaml"
            for section, key, value in changes:
                with self.subTest(section=section, key=key):
                    raw = deepcopy(original)
                    raw[section][key] = value
                    path.write_text(yaml.safe_dump(raw))
                    with self.assertRaises(ConfigError):
                        load_config(path)


if __name__ == "__main__":
    unittest.main()
