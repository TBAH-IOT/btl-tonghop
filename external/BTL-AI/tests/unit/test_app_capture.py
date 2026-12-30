"""The CLI enables private images only with an explicit labeled liveness request."""

from dataclasses import replace, asdict
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.app import main
from src.config import DEFAULT_LIVENESS_CONFIG, DEFAULT_AUTH_CONFIG, load_config


class AppCaptureTests(unittest.TestCase):
    def test_native_webcam_format_is_forwarded_to_source_adapter_only(self):
        with tempfile.TemporaryDirectory() as directory:
            config = replace(load_config(), log_directory=Path(directory))
            with patch('src.app.load_config', return_value=config), \
                    patch('src.app.environment_report', return_value={}), \
                    patch('src.session.run_capture', return_value=dict(status='completed', camera=None)) as run, \
                    patch('src.camera.webcam.WebcamSource') as source, \
                    patch('sys.stdout', new_callable=io.StringIO):
                self.assertEqual(main(['preview', '--webcam-format', 'MJPG', '--seconds', '1']), 0)
                run.call_args.kwargs['source_factory'](**asdict(config.camera))
                source.assert_called_once_with(**asdict(config.camera), pixel_format='MJPG')
                self.assertIsNone(run.call_args.kwargs['capture_directory'])

    def test_webcam_format_cannot_be_applied_to_rtsp(self):
        with patch('sys.stderr', new_callable=io.StringIO), patch('src.session.run_capture') as run:
            self.assertEqual(main(['auth', '--rtsp-env', 'CAMERA', '--webcam-format', 'MJPG']), 2)
            run.assert_not_called()
    def test_spoof_isolation_cli_requires_explicit_crowd_mode(self):
        for args in (['auth', '--isolate-confirmed-spoof'],
                     ['faces', '--isolate-confirmed-spoof'],
                     ['auth', '--crowd-labels', '--isolate-confirmed-spoof']):
            with patch('sys.stderr', new_callable=io.StringIO), patch('src.session.run_capture') as run:
                self.assertEqual(main(args), 2)
                run.assert_not_called()

    def test_spoof_isolation_candidate_is_forwarded_without_media_capture(self):
        from src.config import ROOT
        with tempfile.TemporaryDirectory() as directory:
            cfg = replace(load_config(ROOT / 'config/crowd_auth.yaml'), log_directory=Path(directory))
            with patch('src.app.load_config', return_value=cfg), \
                 patch('src.vision.face_recognizer.load_gallery', return_value={'EXAMPLE': object()}), \
                 patch('src.app.environment_report', return_value={}), \
                 patch('src.session.run_capture', return_value={'status': 'completed', 'camera': None}) as run, \
                 patch('sys.stdout', new_callable=io.StringIO):
                self.assertEqual(main(['auth', '--crowd-labels', '--temporal-profile', 'temporal_negative_latch',
                                       '--isolate-confirmed-spoof', '--headless', '--seconds', '1']), 0)
                self.assertTrue(run.call_args.kwargs['isolate_confirmed_spoof'])
                self.assertIsNone(run.call_args.kwargs['capture_directory'])

    def test_crowd_cli_rejects_non_auth_or_missing_explicit_temporal_profile(self):
        for args in (['auth', '--crowd-labels'], ['liveness', '--crowd-labels', '--temporal-profile', 'temporal_negative_latch']):
            with patch('sys.stderr', new_callable=io.StringIO), patch('src.session.run_capture') as run:
                self.assertEqual(main(args), 2)
                run.assert_not_called()

    def test_crowd_cli_rejects_missing_or_empty_gallery_before_camera(self):
        for exists in (False, True):
            with tempfile.TemporaryDirectory() as directory:
                config = load_config(DEFAULT_AUTH_CONFIG)
                config = replace(config, recognition=replace(config.recognition, database_path=Path(directory) / 'empty.npz'))
                if exists:
                    from src.vision.face_recognizer import save_gallery
                    save_gallery(config.recognition.database_path, {}, config.recognition.model_sha256,
                                 config.recognition.allowed_member_ids, 64)
                with patch('src.app.load_config', return_value=config), patch('sys.stderr', new_callable=io.StringIO), \
                     patch('src.session.run_capture') as run:
                    self.assertEqual(main(['auth', '--crowd-labels', '--temporal-profile', 'temporal_negative_latch']), 2)
                    run.assert_not_called()

    def test_invalid_capture_requests_do_not_initialize_camera_or_diagnostics(self):
        invalid = (["liveness", "--capture-private"],
                   ["members", "--case", "phone_photo", "--capture-private"],
                   ["auth", "--case", "live", "--capture-private"],
                   ["doctor", "--case", "live", "--capture-private"])
        for args in invalid:
            with self.subTest(args=args), patch("sys.stderr", new_callable=io.StringIO), \
                 patch("src.app.load_config") as load, \
                 patch("src.app.environment_report") as environment:
                self.assertEqual(main(args), 2)
                load.assert_not_called()
                environment.assert_not_called()

    def run_cli(self, enabled):
        with tempfile.TemporaryDirectory() as directory:
            config = replace(load_config(DEFAULT_LIVENESS_CONFIG), log_directory=Path(directory))
            args = ["liveness", "--case", "replay_video", "--seconds", "1", "--headless"]
            if enabled:
                args.append("--capture-private")
            with patch("src.app.load_config", return_value=config), \
                 patch("src.app.environment_report", return_value={}), \
                 patch("src.session.run_capture", return_value={"status": "completed", "camera": None}) as capture, \
                 patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(main(args), 0)
                self.assertEqual(capture.call_args.kwargs["test_case"], "replay_video")
                target = capture.call_args.kwargs["capture_directory"]
                if enabled:
                    self.assertEqual(target.parent, Path(directory))
                    self.assertTrue(target.name.endswith("-frames"))
                else:
                    self.assertIsNone(target)

    def test_default_cli_request_does_not_supply_a_capture_directory(self):
        self.run_cli(False)

    def test_auth_mode_uses_stage_four_without_recording_images(self):
        with tempfile.TemporaryDirectory() as directory:
            config = replace(load_config(DEFAULT_AUTH_CONFIG), log_directory=Path(directory))
            with patch("src.app.load_config", return_value=config) as load, \
                 patch("src.app.environment_report", return_value={}), \
                 patch("src.session.run_capture", return_value={"status": "completed", "camera": None}) as run, \
                 patch("sys.stdout", new_callable=io.StringIO):
                self.assertEqual(main(["auth", "--case", "live", "--seconds", "1", "--headless"]), 0)
                load.assert_called_once_with(DEFAULT_AUTH_CONFIG)
                self.assertEqual(run.call_args.args[0].stage, 4)
                self.assertFalse(run.call_args.args[2])
                self.assertIsNone(run.call_args.kwargs["capture_directory"])

    def test_explicit_cli_request_uses_private_session_directory(self):
        self.run_cli(True)


if __name__ == "__main__":
    unittest.main()
