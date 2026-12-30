"""GUI initialization safety and overlays without opening a real window."""

import subprocess
import sys
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from src.core import Frame
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, TrackIdentity, TrackLiveness, TrackAuthorization, TrackVerdict, FaceCropContext
from src.ui.overlay import OverlayUI, _configure_qt_environment


class FakeOpenCVError(Exception):
    """Preserve OpenCV's structured error fields without initializing a GUI."""

    def __init__(self, code, function, message):
        super().__init__(message)
        self.code = code
        self.func = function
        self.err = message


class OverlayUITest(unittest.TestCase):
    def test_crop_blocker_guidance_and_optional_mirrored_boundary_preserve_raw_image(self):
        ui = OverlayUI('Crop guide', True)
        self.addCleanup(ui.close)
        ui.show_crop_context = True
        face = FaceDetection((100, 150, 200, 250), .99)
        track = FaceTrack(1, face.bbox, .99, 'GOOD', (), 1000)
        context = FaceCropContext(1, 0, (50, 80, 300, 350), (2,), 2.)
        analysis = FaceAnalysis((face,), (track,), stage=4,
                               liveness=(TrackLiveness(1, 0, reason='PAD_CROP_OTHER_FACE'),),
                               verdicts=(TrackVerdict(1, 0, 'UNKNOWN'),), crop_contexts=(context,))
        raw = np.zeros((480, 640, 3), np.uint8)
        ui.show(Frame(1, 1000, raw), 20, analysis)
        labels = [c.args[1] for c in self.cv2.putText.call_args_list]
        self.assertIn('Crop ID 1 chua mat ID 2: TACH XA', labels)
        self.assertIn('PAD CROP ID 1', labels)
        self.assertEqual(self.cv2.rectangle.call_args_list[0].args[1:3], ((340, 80), (589, 349)))
        self.assertFalse(raw.any())

    def test_automatic_true_is_green_after_confirmation_but_clearly_has_no_control(self):
        ui = OverlayUI('Automatic', False)
        self.addCleanup(ui.close)
        face = FaceDetection((100, 150, 200, 250), .99)
        track = FaceTrack(1, face.bbox, .99, 'GOOD', (), 1000)
        analysis = FaceAnalysis((face,), (track,), (TrackIdentity(1, 0, 'xuan_huan', .9, 'MATCHED', 5),),
                               stage=4, verdicts=(TrackVerdict(1, 0, 'TRUE', 'xuan_huan'),),
                               crowd_label_mode='automatic_passive')
        ui.show(Frame(1, 1000, np.zeros((480, 640, 3), np.uint8)), 20, analysis)
        self.assertIn('ID 1 | FALSE', [call.args[1] for call in self.cv2.putText.call_args_list])
        self.cv2.putText.reset_mock()
        for number in range(2, 7):
            ui.show(Frame(number, 1000+(number-1)*100, np.zeros((480, 640, 3), np.uint8)), 20, analysis)
        labels = [call.args[1] for call in self.cv2.putText.call_args_list]
        self.assertIn('ID 1 | TRUE | DA GHI NHAN', labels)
        self.assertIn('xuan_huan | PAD LIVE; NO CONTROL', labels)
        self.assertIn('TU DONG: MEMBER + PAD; NO HEAD TURNS', labels)
        self.assertFalse(any('DA XAC THUC' in label for label in labels))
        self.assertEqual(self.cv2.rectangle.call_args.args[3], (0, 200, 0))
        self.assertIn('Control: LOCKED', ' '.join(labels))
        self.cv2.putText.reset_mock()
        uncertain = FaceAnalysis((face,), (track,), analysis.identities, stage=4,
                                 verdicts=(TrackVerdict(1, 0, 'UNKNOWN', 'xuan_huan', 'LOW_QUALITY'),),
                                 crowd_label_mode='automatic_passive')
        ui.show(Frame(7, 1600, np.zeros((480, 640, 3), np.uint8)), 20, uncertain)
        labels = [call.args[1] for call in self.cv2.putText.call_args_list]
        self.assertIn('ID 1 | TRUE | DA GHI NHAN | TAM KHOA', labels)
        self.assertIn('HIEN TAI: KHONG CHAP NHAN', labels)
        self.assertEqual(self.cv2.rectangle.call_args.args[3], (0, 0, 255))
        self.assertIn('Ket qua DA GHI NHAN cua track; khong phai quyen', labels)
    def test_five_face_panel_keeps_each_label_and_member_pending_visible(self):
        ui = OverlayUI('Five faces', False)
        self.addCleanup(ui.close)
        faces = tuple(FaceDetection((x, 150, x+50, 230), .99) for x in (10, 140, 270, 400, 530))
        tracks = tuple(FaceTrack(i, f.bbox, .99, 'GOOD', (), 1000) for i, f in enumerate(faces, 1))
        identities = tuple(TrackIdentity(i, 0, 'xuan_huan' if i == 1 else 'UNKNOWN') for i in range(1, 6))
        verdicts = tuple(TrackVerdict(i, 0, label, identities[i-1].identity)
                         for i, label in enumerate(('PENDING', 'FALSE', 'FALSE', 'FALSE', 'SPOOF'), 1))
        ui.show(Frame(1, 1000, np.zeros((480, 640, 3), np.uint8)), 12,
                FaceAnalysis(faces, tracks, identities, stage=4, verdicts=verdicts))
        labels = [call.args[1] for call in self.cv2.putText.call_args_list]
        self.assertIn('xuan_huan | CHUA XAC THUC', labels)
        for item in verdicts:
            self.assertIn(f'ID {item.track_id} | {item.label}', labels)
        self.assertTrue(all(call.args[3] != (0, 200, 0) for call in self.cv2.rectangle.call_args_list))
        self.assertLess(self.cv2.imshow.call_args.args[1].shape[0], 800)

    def test_old_identity_epoch_is_not_drawn_as_current_member(self):
        ui = OverlayUI('Epoch', False)
        self.addCleanup(ui.close)
        face = FaceDetection((100, 150, 200, 250), .99)
        track = FaceTrack(1, face.bbox, .99, 'GOOD', (), 1000, continuity_epoch=1)
        ui.show(Frame(1, 1000, np.zeros((480, 640, 3), np.uint8)), 20,
                FaceAnalysis((face,), (track,), (TrackIdentity(1, 0, 'xuan_huan'),), stage=4,
                             verdicts=(TrackVerdict(1, 1, 'UNKNOWN'),)))
        self.assertFalse(any('xuan_huan' in call.args[1] for call in self.cv2.putText.call_args_list))

    def test_crowd_labels_and_colors_are_per_face_with_instructions_outside_camera(self):
        ui = OverlayUI('Crowd', False)
        self.addCleanup(ui.close)
        faces = tuple(FaceDetection((x, 150, x+50, 230), .99) for x in (50, 280, 510))
        tracks = tuple(FaceTrack(i, f.bbox, .99, 'GOOD', (), 1000) for i, f in enumerate(faces, 1))
        identities = (TrackIdentity(1, 0, 'xuan_huan', .9, 'MATCHED', 5), TrackIdentity(2, 0), TrackIdentity(3, 0))
        auth = (TrackAuthorization(1, 0, 'xuan_huan', 'VERIFIED', 'VALID', 2000),)
        verdicts = tuple(TrackVerdict(i, 0, label, identities[i-1].identity) for i, label in enumerate(('TRUE', 'FALSE', 'SPOOF'), 1))
        analysis = FaceAnalysis(faces, tracks, identities, stage=4, authorizations=auth, verdicts=verdicts)
        raw = np.zeros((480, 640, 3), np.uint8)
        ui.show(Frame(1, 1000, raw), 20, analysis)
        labels = [call.args[1] for call in self.cv2.putText.call_args_list]
        for label in ('ID 1 | TRUE', 'ID 2 | FALSE', 'ID 3 | SPOOF'):
            self.assertIn(label, labels)
        self.assertIn('ID 1: mat 50x80 px | ACTIVE', labels)
        self.assertEqual([call.args[3] for call in self.cv2.rectangle.call_args_list], [(0, 200, 0), (0, 0, 255), (0, 0, 255)])
        self.assertEqual(self.cv2.imshow.call_args.args[1].shape[1], 1060)
        self.assertFalse(raw.any())

    def test_stage_four_green_requires_matching_per_track_policy_and_keeps_outsider_locked(self):
        ui = OverlayUI("Auth", True)
        self.addCleanup(ui.close)
        faces = (FaceDetection((100, 150, 200, 250), .99), FaceDetection((350, 150, 450, 250), .99))
        tracks = tuple(FaceTrack(index, face.bbox, .99, "GOOD", (), 1000) for index, face in enumerate(faces, 1))
        identities = (TrackIdentity(1, 0, "member_001", .9, "MATCHED", 5), TrackIdentity(2, 0))
        authorizations = (TrackAuthorization(1, 0, "member_001", "ARMED", "VALID", 2000, True),
                          TrackAuthorization(2, 0, reason="UNKNOWN_MEMBER"))
        analysis = FaceAnalysis(faces, tracks, identities, stage=4, authorizations=authorizations)
        ui.show(Frame(1, 1000, np.zeros((480, 640, 3), np.uint8)), 20, analysis)
        rectangles = [call.args for call in self.cv2.rectangle.call_args_list]
        self.assertEqual(rectangles[0][3], (0, 200, 0))
        self.assertNotEqual(rectangles[1][3], (0, 200, 0))
        lines = [call.args[1] for call in self.cv2.putText.call_args_list]
        self.assertTrue(any(line.startswith("ARMED | Commands DENY") for line in lines))
        self.assertTrue(any("ID 2 | UNKNOWN | LOCKED" in line for line in lines))

    def test_stage_four_stale_epoch_or_unknown_cannot_show_green(self):
        for epoch, identity in ((1, "member_001"), (0, "UNKNOWN")):
            with self.subTest(epoch=epoch, identity=identity):
                self.cv2.rectangle.reset_mock()
                self.cv2.putText.reset_mock()
                ui = OverlayUI("Auth", False)
                self.addCleanup(ui.close)
                face = FaceDetection((100, 150, 200, 250), .99)
                track = FaceTrack(1, face.bbox, .99, "GOOD", (), 1000)
                analysis = FaceAnalysis((face,), (track,), (TrackIdentity(1, 0, identity, .9, "MATCHED", 5),),
                                        stage=4, authorizations=(TrackAuthorization(1, epoch, "member_001", "ARMED", "OLD", 2000, True),))
                ui.show(Frame(1, 1000, np.zeros((480, 640, 3), np.uint8)), 20, analysis)
                self.assertTrue(all(call.args[3] != (0, 200, 0) for call in self.cv2.rectangle.call_args_list))
                self.assertTrue(any(call.args[1].startswith("LOCKED | Commands DENY") for call in self.cv2.putText.call_args_list))

    def test_stage_three_ignores_authorization_fields_and_remains_locked(self):
        ui = OverlayUI("Liveness", False)
        self.addCleanup(ui.close)
        face = FaceDetection((100, 150, 200, 250), .99)
        track = FaceTrack(1, face.bbox, .99, "GOOD", (), 1000)
        analysis = FaceAnalysis((face,), (track,), (TrackIdentity(1, 0, "member_001", .9, "MATCHED", 5),), stage=3,
                                authorizations=(TrackAuthorization(1, 0, "member_001", "ARMED", "IGNORED", 2000, True),))
        raw = np.zeros((480, 640, 3), np.uint8)
        ui.show(Frame(1, 1000, raw), 20, analysis)
        self.assertTrue(all(call.args[3] != (0, 200, 0) for call in self.cv2.rectangle.call_args_list))
        self.assertTrue(any(call.args[1].startswith("LOCKED | DENY") for call in self.cv2.putText.call_args_list))
        self.assertFalse(raw.any())

    def setUp(self):
        self.cv2 = SimpleNamespace(
            WINDOW_NORMAL=0,
            FONT_HERSHEY_SIMPLEX=0,
            LINE_AA=16,
            WND_PROP_VISIBLE=4,
            Error=SimpleNamespace(StsNullPtr=-27),
            error=FakeOpenCVError,
            namedWindow=Mock(),
            rectangle=Mock(),
            destroyWindow=Mock(),
            flip=Mock(side_effect=lambda image, axis: np.flip(image, axis).copy()),
            putText=Mock(side_effect=self.draw_on_image),
            imshow=Mock(),
            waitKey=Mock(return_value=-1),
            getWindowProperty=Mock(return_value=1),
        )
        patches = (
            patch.dict("sys.modules", {"cv2": self.cv2}),
            patch.dict("os.environ", {"DISPLAY": ":123"}, clear=True),
            patch("src.ui.overlay.sys.platform", "linux"),
            patch("src.ui.overlay.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")),
        )
        for current_patch in patches:
            started = current_patch.start()
            self.addCleanup(current_patch.stop)
            if current_patch is patches[-1]:
                self.run_probe = started

    @staticmethod
    def draw_on_image(image, *args):
        image[0, 0] = 255

    def test_successful_child_probe_precedes_parent_window(self):
        order = []
        self.run_probe.side_effect = lambda *args, **kwargs: (
            order.append("probe") or subprocess.CompletedProcess([], 0, "", "")
        )
        self.cv2.namedWindow.side_effect = lambda *args: order.append("parent")
        ui = OverlayUI("Preview", False)
        self.addCleanup(ui.close)
        self.assertEqual(order, ["probe", "parent"])
        self.assertTrue(ui.opened)
        args, kwargs = self.run_probe.call_args
        self.assertEqual(args[0][:2], [sys.executable, "-c"])
        probe = args[0][2]
        self.assertIn("resource.setrlimit(resource.RLIMIT_CORE, (0, 0))", probe)
        self.assertLess(probe.index("resource.setrlimit"), probe.index("import cv2"))
        self.assertIn("cv2.namedWindow", probe)
        self.assertIn("cv2.destroyAllWindows", probe)
        self.assertLess(probe.index("import cv2"), probe.index("_configure_qt_environment(cv2,"))
        self.assertLess(probe.index("_configure_qt_environment(cv2,"), probe.index("cv2.namedWindow"))
        self.assertNotIn("VideoCapture", probe)
        self.assertEqual(kwargs, {"capture_output": True, "text": True, "timeout": 5,
                                  "check": False, "cwd": Path(__file__).resolve().parents[2]})
        self.cv2.namedWindow.assert_called_once_with("Preview", self.cv2.WINDOW_NORMAL)

    def test_font_override_saved_before_camera_import_reaches_gui_setup(self):
        with patch("src.ui.overlay._REQUESTED_FONT_DIR", "/custom/fonts"):
            with patch("src.ui.overlay._configure_qt_environment") as configure:
                ui = OverlayUI("Preview", False)
                self.addCleanup(ui.close)
                configure.assert_called_once_with(self.cv2, "/custom/fonts")

    def test_native_child_failure_raises_readable_error_before_parent_gui(self):
        self.run_probe.return_value = subprocess.CompletedProcess([], -6, "", "qt.qpa: could not connect to display :123")
        with self.assertRaisesRegex(RuntimeError, "mã thoát -6.*could not connect to display"):
            OverlayUI("Preview", False)
        self.cv2.namedWindow.assert_not_called()

    def test_child_failure_uses_stdout_when_stderr_is_empty(self):
        self.run_probe.return_value = subprocess.CompletedProcess([], 1, "GUI unavailable", "")
        with self.assertRaisesRegex(RuntimeError, "GUI unavailable"):
            OverlayUI("Preview", False)
        self.cv2.namedWindow.assert_not_called()

    def test_child_timeout_is_a_readable_runtime_error(self):
        self.run_probe.side_effect = subprocess.TimeoutExpired("GUI probe", 5)
        with self.assertRaisesRegex(RuntimeError, "GUI preview quá hạn 5 giây"):
            OverlayUI("Preview", False)
        self.cv2.namedWindow.assert_not_called()

    def test_child_launch_failure_is_a_readable_runtime_error(self):
        self.run_probe.side_effect = OSError("interpreter unavailable")
        with self.assertRaisesRegex(RuntimeError, "kiểm tra GUI preview: interpreter unavailable"):
            OverlayUI("Preview", False)
        self.cv2.namedWindow.assert_not_called()

    def test_missing_display_fails_without_starting_a_child_or_parent_window(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "DISPLAY"):
                OverlayUI("Preview", False)
        self.run_probe.assert_not_called()
        self.cv2.namedWindow.assert_not_called()

    def test_non_mirrored_overlay_draws_only_on_an_image_copy(self):
        raw = np.zeros((8, 10, 3), np.uint8)
        original = raw.copy()
        ui = OverlayUI("Preview", False)
        self.addCleanup(ui.close)
        self.assertTrue(ui.show(Frame(0, 100, raw), 29.5))
        shown = self.cv2.imshow.call_args.args[1]
        self.assertIsNot(shown, raw)
        self.assertFalse(np.shares_memory(shown, raw))
        np.testing.assert_array_equal(raw, original)
        self.assertTrue(np.all(shown[0, 0] == 255))
        self.cv2.flip.assert_not_called()

    def test_mirrored_overlay_preserves_original_image(self):
        raw = np.arange(8 * 10 * 3, dtype=np.uint8).reshape((8, 10, 3))
        original = raw.copy()
        ui = OverlayUI("Preview", True)
        self.addCleanup(ui.close)
        self.assertTrue(ui.show(Frame(1, 200, raw), 30))
        shown = self.cv2.imshow.call_args.args[1]
        self.assertFalse(np.shares_memory(shown, raw))
        np.testing.assert_array_equal(raw, original)
        np.testing.assert_array_equal(shown[1:], np.flip(original, 1)[1:])
        self.cv2.flip.assert_called_once()
        self.assertIs(self.cv2.flip.call_args.args[0], raw)
        self.assertEqual(self.cv2.flip.call_args.args[1], 1)

    def test_quit_keys_request_exit_and_close_is_idempotent(self):
        for key in (ord("q"), ord("Q"), 27):
            with self.subTest(key=key):
                self.cv2.waitKey.return_value = key
                ui = OverlayUI("Preview", False)
                self.assertFalse(ui.show(Frame(0, 0, np.zeros((8, 10, 3), np.uint8)), 30))
                ui.close()
                ui.close()
                self.assertFalse(ui.opened)
        self.assertEqual(self.cv2.destroyWindow.call_count, 3)

    def test_window_close_requests_exit(self):
        for visibility in (0, -1):
            with self.subTest(visibility=visibility):
                self.cv2.getWindowProperty.return_value = visibility
                ui = OverlayUI("Preview", False)
                self.assertFalse(ui.show(Frame(0, 0, np.zeros((8, 10, 3), np.uint8)), 30))
                self.assertFalse(ui.opened)
                ui.close()
        self.cv2.destroyWindow.assert_not_called()

    def test_qt_x_close_during_wait_key_stops_cleanly_without_reopening_or_destroying(self):
        ui = OverlayUI("Preview", False)
        frame = Frame(0, 0, np.zeros((8, 10, 3), np.uint8))

        def close_with_x(_delay):
            self.cv2.getWindowProperty.side_effect = FakeOpenCVError(
                -27, "cvGetPropVisible_QT", "NULL guiReceiver (please create a window)",
            )
            return -1

        self.cv2.waitKey.side_effect = close_with_x
        self.assertFalse(ui.show(frame, 30))
        self.assertFalse(ui.opened)
        ui.close()
        ui.close()
        self.assertFalse(ui.show(frame, 30))
        self.cv2.imshow.assert_called_once()
        self.cv2.waitKey.assert_called_once()
        self.cv2.destroyWindow.assert_not_called()

    def test_close_tolerates_already_destroyed_qt_receiver_and_is_idempotent(self):
        ui = OverlayUI("Preview", False)
        self.cv2.destroyWindow.side_effect = FakeOpenCVError(
            -27, "cvDestroyWindow", "NULL guiReceiver (please create a window)",
        )
        ui.close()
        ui.close()
        self.assertFalse(ui.opened)
        self.cv2.destroyWindow.assert_called_once_with("Preview")

    def test_unexpected_visibility_errors_propagate(self):
        for error in (
            FakeOpenCVError(-2, "cvGetPropVisible_QT", "backend failure"),
            FakeOpenCVError(-27, "cvGetPropVisible_QT", "NULL window handler"),
            FakeOpenCVError(-27, "different_function", "NULL guiReceiver"),
            RuntimeError("unexpected backend error"),
        ):
            with self.subTest(error=str(error)):
                ui = OverlayUI("Preview", False)
                self.cv2.getWindowProperty.side_effect = error
                with self.assertRaises(type(error)) as caught:
                    ui.show(Frame(0, 0, np.zeros((8, 10, 3), np.uint8)), 30)
                self.assertIs(caught.exception, error)
                ui.close()

    def test_unexpected_destroy_error_propagates_once_and_forgets_window(self):
        error = FakeOpenCVError(-2, "cvDestroyWindow", "backend failure")
        self.cv2.destroyWindow.side_effect = error
        ui = OverlayUI("Preview", False)
        with self.assertRaises(FakeOpenCVError) as caught:
            ui.close()
        self.assertIs(caught.exception, error)
        self.assertFalse(ui.opened)
        ui.close()
        self.cv2.destroyWindow.assert_called_once_with("Preview")

    def test_enrollment_instructions_wrap_and_locked_warning_stays_red(self):
        message = ("Turn your head gently toward the requested pose, vary your expression "
                   "and distance slightly, and keep only the member in the camera frame.")
        ui = OverlayUI("Enrollment", False)
        self.addCleanup(ui.close)
        analysis = FaceAnalysis((), (), stage=2, enrollment_message=message)
        ui.show(Frame(0, 0, np.zeros((480, 640, 3), np.uint8)), 30, analysis)
        calls = [call.args for call in self.cv2.putText.call_args_list]
        title_index = next(i for i, args in enumerate(calls) if args[1].startswith("STAGE"))
        instruction_lines = [args[1] for args in calls[:title_index]]
        self.assertGreater(len(instruction_lines), 1)
        self.assertEqual(" ".join(instruction_lines), message)
        self.assertTrue(all(len(line) <= 68 for line in instruction_lines))
        locked = next(args for args in calls if args[1].startswith("LOCKED"))
        self.assertEqual(locked[5], (0, 0, 255))

    def test_liveness_prompt_follows_mirrored_preview_and_live_remains_locked(self):
        ui = OverlayUI("Liveness", True)
        self.addCleanup(ui.close)
        face = FaceDetection((100, 150, 200, 250), .99)
        track = FaceTrack(1, face.bbox, .99, "GOOD", (), 1000)
        identity = TrackIdentity(1, 0, "member_001", .9, "MATCHED", 5)
        active = TrackLiveness(1, 0, passive_status="LIVE", live_score=.99,
                               challenge_status="ACTIVE", prompt="LEFT", step_index=1, total_steps=7)
        image = np.zeros((480, 640, 3), np.uint8)
        analysis = FaceAnalysis((face,), (track,), (identity,), stage=3, liveness=(active,))
        ui.show(Frame(0, 1000, image), 20, analysis)
        self.assertTrue(any("QUAY MAT SANG PHAI TREN HINH" in call.args[1]
                            for call in self.cv2.putText.call_args_list))
        live = TrackLiveness(1, 0, "LIVE", "LIVE", .99, "PASSED", "",
                              "PAD_AND_CHALLENGE_PASSED", 7, 7, 11000)
        self.cv2.putText.reset_mock()
        ui.show(Frame(1, 1100, image), 20,
                FaceAnalysis((face,), (track,), (identity,), stage=3, liveness=(live,)))
        calls = [call.args for call in self.cv2.putText.call_args_list]
        self.assertTrue(any("Liveness LIVE | LOCKED" in args[1] for args in calls))
        self.assertTrue(all(args[5] != (0, 255, 0) for args in calls))
        self.assertEqual(self.cv2.rectangle.call_args.args[3], (0, 215, 255))

    def test_vietnamese_prompt_directions_follow_raw_and_mirrored_images(self):
        for mirror, prompt, instruction in (
            (False, "LEFT", "QUAY MAT SANG TRAI TREN HINH"),
            (False, "RIGHT", "QUAY MAT SANG PHAI TREN HINH"),
            (True, "LEFT", "QUAY MAT SANG PHAI TREN HINH"),
            (True, "RIGHT", "QUAY MAT SANG TRAI TREN HINH"),
            (False, "CENTER", "NHIN THANG"),
            (True, "CENTER", "NHIN THANG"),
        ):
            with self.subTest(mirror=mirror, prompt=prompt):
                self.cv2.putText.reset_mock()
                ui = OverlayUI("Liveness", mirror)
                self.addCleanup(ui.close)
                active = TrackLiveness(3, 0, passive_status="LIVE", live_score=.99,
                                       challenge_status="ACTIVE", prompt=prompt, reason="WAITING_FOR_POSE",
                                       step_index=1, total_steps=7)
                image = np.zeros((480, 640, 3), np.uint8)
                ui.show(Frame(0, 1000, image), 20, FaceAnalysis((), (), stage=3, liveness=(active,)))
                calls = [call.args for call in self.cv2.putText.call_args_list]
                self.assertTrue(any(f"ID 3 | Buoc 2/7 | {instruction}" == args[1] for args in calls))
                self.assertTrue(any("QUAY DAU NHE; KHONG DICH CA NGUOI" in args[1] for args in calls))
                self.assertTrue(all(args[1].isascii() for args in calls))
                self.assertTrue(np.all(image == 0))

    def test_holding_and_new_target_feedback_are_distinct_and_stay_locked(self):
        ui = OverlayUI("Liveness", True)
        self.addCleanup(ui.close)
        for reason, feedback, excluded in (
            ("HOLDING_POSE", "DA DUNG HUONG - GIU YEN", "SANG BUOC MOI"),
            ("STEP_COMPLETED", "SANG BUOC MOI", "DA DUNG HUONG - GIU YEN"),
        ):
            with self.subTest(reason=reason):
                self.cv2.putText.reset_mock()
                active = TrackLiveness(1, 0, passive_status="LIVE", live_score=.99,
                                       challenge_status="ACTIVE", prompt="RIGHT", reason=reason,
                                       step_index=2, total_steps=7)
                ui.show(Frame(0, 1000, np.zeros((480, 640, 3), np.uint8)), 20,
                        FaceAnalysis((), (), stage=3, liveness=(active,)))
                calls = [call.args for call in self.cv2.putText.call_args_list]
                target = next(args for args in calls if "Buoc 3/7" in args[1])
                self.assertIn("QUAY MAT SANG TRAI TREN HINH", target[1])
                self.assertTrue(any(feedback in args[1] for args in calls))
                self.assertFalse(any(excluded in args[1] for args in calls))
                self.assertEqual(target[5], (0, 215, 255))
                self.assertEqual(next(args for args in calls if args[1].startswith("LOCKED"))[5], (0, 0, 255))
                self.assertTrue(all(args[5] != (0, 255, 0) for args in calls))

    def test_quality_and_context_guidance_is_readable_vietnamese_ascii(self):
        ui = OverlayUI("Liveness", False)
        self.addCleanup(ui.close)
        for reason, guidance in (
            ("INSUFFICIENT_CONTEXT", "THU NHO MAT; CHUA VUNG QUANH MAT"),
            ("PAD_CROP_OTHER_FACE", "TACH XA HAI MAT"),
            ("LOW_QUALITY", "TANG ANH SANG DEU; GIU MAT YEN; THU LAI"),
        ):
            with self.subTest(reason=reason):
                self.cv2.putText.reset_mock()
                uncertain = TrackLiveness(1, 0, reason=reason)
                ui.show(Frame(0, 1000, np.zeros((480, 640, 3), np.uint8)), 20,
                        FaceAnalysis((), (), stage=3, liveness=(uncertain,)))
                calls = [call.args for call in self.cv2.putText.call_args_list]
                instruction = next(args for args in calls if guidance in args[1])
                self.assertTrue(instruction[1].isascii())
                self.assertIn("UNCERTAIN", instruction[1])
                self.assertEqual(instruction[5], (0, 215, 255))

    def test_face_overlay_mirrors_geometry_and_never_shows_verified(self):
        detection = FaceDetection((10, 20, 40, 70), .95)
        track = FaceTrack(3, detection.bbox, .95, "GOOD", (), 1000)
        analysis = FaceAnalysis((detection,), (track,))
        image = np.zeros((100, 200, 3), np.uint8)
        ui = OverlayUI("Faces", True)
        self.addCleanup(ui.close)
        self.assertTrue(ui.show(Frame(0, 1000, image), 30, analysis))
        args = self.cv2.rectangle.call_args.args
        self.assertEqual(args[1:3], ((160, 20), (190, 70)))
        self.assertEqual(args[3], (0, 0, 255))
        labels = [call.args[1] for call in self.cv2.putText.call_args_list]
        self.assertTrue(any("ID 3 | UNKNOWN | LOCKED" in label for label in labels))
        self.assertTrue(any("Verified: 0" in label for label in labels))
        self.assertTrue(np.all(image == 0))

    def test_member_match_is_amber_and_still_locked(self):
        detection = FaceDetection((10, 20, 40, 70), .99)
        track = FaceTrack(3, detection.bbox, .99, "GOOD", (), 1000)
        identity = TrackIdentity(3, 0, "member_001", .9, "MATCHED", 5)
        analysis = FaceAnalysis((detection,), (track,), (identity,), stage=2)
        ui = OverlayUI("Members", False)
        self.addCleanup(ui.close)
        ui.show(Frame(0, 1000, np.zeros((100, 200, 3), np.uint8)), 30, analysis)
        self.assertEqual(self.cv2.rectangle.call_args.args[3], (0, 215, 255))
        labels = [call.args[1] for call in self.cv2.putText.call_args_list]
        self.assertTrue(any("member_001 | LOCKED" in label for label in labels))
        self.assertTrue(any("Verified: 0" in label for label in labels))


class QtEnvironmentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cv2 = SimpleNamespace(__file__=str(self.root / "cv2/__init__.py"))
        self.qt = self.root / "cv2/qt"
        plugin = self.qt / "plugins/platforms/libqxcb.so"
        plugin.parent.mkdir(parents=True)
        plugin.touch()
        self.fonts = self.root / "system-fonts"
        self.fonts.mkdir()
        (self.fonts / "DejaVuSans.ttf").touch()
        for current_patch in (
            patch.dict("os.environ", {"DISPLAY": ":123", "QT_QPA_FONTDIR": str(self.qt / "fonts")}, clear=True),
            patch("src.ui.overlay.sys.platform", "linux"),
            patch("src.ui.overlay._SYSTEM_FONT_DIRS", (self.fonts,)),
        ):
            current_patch.start()
            self.addCleanup(current_patch.stop)

    def test_missing_wheel_fonts_use_existing_system_fonts_and_xcb(self):
        import os
        _configure_qt_environment(self.cv2)
        self.assertEqual(os.environ["QT_QPA_FONTDIR"], str(self.fonts))
        self.assertEqual(os.environ["QT_QPA_PLATFORM"], "xcb")

    def test_valid_explicit_font_is_restored_after_cv2_import_overwrites_it(self):
        import os
        custom = self.root / "custom-fonts"
        custom.mkdir()
        (custom / "custom.otf").touch()
        _configure_qt_environment(self.cv2, str(custom))
        self.assertEqual(os.environ["QT_QPA_FONTDIR"], str(custom))

    def test_existing_valid_font_and_user_platform_are_preserved(self):
        import os
        os.environ["QT_QPA_FONTDIR"] = str(self.fonts)
        os.environ["QT_QPA_PLATFORM"] = "wayland"
        _configure_qt_environment(self.cv2)
        self.assertEqual(os.environ["QT_QPA_FONTDIR"], str(self.fonts))
        self.assertEqual(os.environ["QT_QPA_PLATFORM"], "wayland")

    def test_missing_fonts_have_actionable_error_instead_of_warning_flood(self):
        with patch("src.ui.overlay._SYSTEM_FONT_DIRS", ()):
            with self.assertRaisesRegex(RuntimeError, "fonts-dejavu-core"):
                _configure_qt_environment(self.cv2)

    def test_empty_directory_is_not_mistaken_for_installed_fonts(self):
        empty = self.root / "empty"
        empty.mkdir()
        with patch("src.ui.overlay._SYSTEM_FONT_DIRS", (empty,)):
            with self.assertRaisesRegex(RuntimeError, "Không tìm thấy font"):
                _configure_qt_environment(self.cv2)

    def test_no_xcb_plugin_does_not_force_platform(self):
        import os
        (self.qt / "plugins/platforms/libqxcb.so").unlink()
        _configure_qt_environment(self.cv2)
        self.assertNotIn("QT_QPA_PLATFORM", os.environ)

    def test_non_linux_does_not_alter_environment(self):
        import os
        previous = dict(os.environ)
        with patch("src.ui.overlay.sys.platform", "darwin"):
            _configure_qt_environment(self.cv2)
        self.assertEqual(dict(os.environ), previous)


if __name__ == "__main__":
    unittest.main()
