"""Capture lifecycle and failure behavior using a driver double."""

from dataclasses import FrozenInstanceError
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from src.camera import CameraError, WebcamSource
from src.core import Frame


CV2 = SimpleNamespace(
    CAP_ANY=0,
    CAP_V4L2=200,
    CAP_DSHOW=700,
    CAP_MSMF=1400,
    CAP_AVFOUNDATION=1200,
    CAP_PROP_FRAME_WIDTH=3,
    CAP_PROP_FRAME_HEIGHT=4,
    CAP_PROP_FPS=5,
    CAP_PROP_FOURCC=6,
)


class FakeCapture:
    def __init__(self, frames=None, opened=True):
        self.frames = list(frames if frames is not None else [(True, np.zeros((4, 6, 3), np.uint8))])
        self.opened = opened
        self.release_count = 0
        self.properties = {3: 640.0, 4: 480.0, 5: 30.0}
        self.set_result = True
        self.set_calls = []

    def isOpened(self):
        return self.opened

    def set(self, key, value):
        self.set_calls.append((key, value))
        return self.set_result

    def get(self, key):
        return self.properties[key]

    def getBackendName(self):
        return "TEST_BACKEND"

    def read(self):
        result = self.frames.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def release(self):
        self.release_count += 1
        self.opened = False


class WebcamSourceTest(unittest.TestCase):
    def test_pixel_format_precedes_coupled_size_negotiation_and_reports_final_mode(self):
        class CoupledCapture(FakeCapture):
            def set(self, key, value):
                self.set_calls.append((key, value))
                if key == 6:
                    self.properties[6] = value
                if key == 4 and value == 720:
                    self.properties.update({3: 1280, 4: 720})
                return True
        source, capture = self.make_source(CoupledCapture(), width=1280, height=720, pixel_format='MJPG')
        source.open()
        self.assertEqual(capture.set_calls[0][0], 6)
        self.assertEqual(source.info()['reported'], dict(width=1280., height=720., fps=30.))
        self.assertEqual(source.info()['pixel_format'], dict(requested='MJPG', reported='MJPG'))
        self.assertEqual(source.info()['warnings'], [])

    def test_rejected_or_misreported_explicit_format_releases_camera(self):
        for code in (0, float('nan'), sum(ord(c) << (8*i) for i, c in enumerate('YUYV'))):
            source, capture = self.make_source(pixel_format='MJPG')
            capture.properties[6] = code
            with self.assertRaises(CameraError):
                source.open()
            self.assertFalse(source.is_open)
            self.assertEqual(capture.release_count, 1)
        source, capture = self.make_source(pixel_format='MJPG')
        capture.set_result = False
        with self.assertRaisesRegex(CameraError, 'rejected requested pixel format'):
            source.open()
        self.assertEqual(capture.release_count, 1)

    def setUp(self):
        self.import_patch = patch.dict("sys.modules", {"cv2": CV2})
        self.import_patch.start()
        self.addCleanup(self.import_patch.stop)

    def make_source(self, capture=None, **kwargs):
        capture = capture if capture is not None else FakeCapture()
        source = WebcamSource(capture_factory=lambda device, backend: capture, **kwargs)
        self.addCleanup(source.close)
        return source, capture

    def test_frame_contract_is_frozen(self):
        frame = Frame(0, 125, object())
        with self.assertRaises(FrozenInstanceError):
            frame.frame_id = 1

    def test_constructor_is_lazy_and_validates_arguments(self):
        with patch("src.camera.webcam.importlib.import_module") as imported:
            self.make_source()
            imported.assert_not_called()
        for kwargs in (
            {"device": -1}, {"device": True}, {"device": 0.5},
            {"width": 0}, {"width": 1.5}, {"height": -1}, {"height": False},
            {"fps": 0}, {"fps": float("nan")}, {"fps": float("inf")},
            {"fps": True}, {"backend": "invalid"}, {"backend": None},
            {"capture_factory": 42}, {"clock_ns": None},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                WebcamSource(**kwargs)

    def test_context_reads_frames_with_monotonic_arrival_time_and_releases(self):
        image = np.zeros((4, 6, 3), np.uint8)
        capture = FakeCapture([(True, image), (True, image)])
        ticks = iter((1_234_567_890, 1_235_000_001))
        source, _ = self.make_source(capture, clock_ns=lambda: next(ticks))
        with source as opened:
            self.assertIs(opened, source)
            self.assertTrue(source.is_open)
            first, second = source.read(), source.read()
            self.assertEqual((first.frame_id, second.frame_id), (0, 1))
            self.assertEqual((first.timestamp_ms, second.timestamp_ms), (1234, 1235))
            self.assertIs(first.image, image)
        self.assertFalse(source.is_open)
        self.assertEqual(capture.release_count, 1)
        source.close()
        self.assertEqual(capture.release_count, 1)

    def test_context_releases_on_application_error(self):
        source, capture = self.make_source()
        with self.assertRaisesRegex(RuntimeError, "application error"):
            with source:
                raise RuntimeError("application error")
        self.assertFalse(source.is_open)
        self.assertEqual(capture.release_count, 1)

    def test_duplicate_open_rejected_without_releasing_current_device(self):
        source, capture = self.make_source()
        source.open()
        with self.assertRaisesRegex(CameraError, "already open"):
            source.open()
        self.assertTrue(source.is_open)
        self.assertEqual(capture.release_count, 0)

    def test_explicit_reopen_resets_frame_sequence(self):
        source, capture = self.make_source()
        source.open()
        self.assertEqual(source.read().frame_id, 0)
        source.close()
        capture.opened = True
        capture.frames.append((True, np.zeros((4, 6, 3), np.uint8)))
        source.open()
        self.assertEqual(source.read().frame_id, 0)

    def test_read_before_open_does_not_implicitly_acquire(self):
        factory = unittest.mock.Mock()
        source = WebcamSource(capture_factory=factory)
        with self.assertRaisesRegex(CameraError, "closed"):
            source.read()
        factory.assert_not_called()

    def test_backend_and_requested_properties_are_passed_to_capture(self):
        for name, code in (("auto", 0), ("v4l2", 200), ("dshow", 700), ("msmf", 1400), ("avfoundation", 1200)):
            with self.subTest(backend=name):
                capture = FakeCapture()
                factory = unittest.mock.Mock(return_value=capture)
                source = WebcamSource(2, 800, 600, 25, name, factory)
                with source:
                    factory.assert_called_once_with(2, code)
                    self.assertEqual(capture.set_calls, [(3, 800), (4, 600), (5, 25.0)])

    def test_info_separates_requests_from_driver_reports(self):
        source, capture = self.make_source(width=800, fps=60)
        capture.properties = {3: 320, 4: 0, 5: float("nan")}
        capture.set_result = False
        self.assertIsNone(source.info()["reported"]["width"])
        source.open()
        info = source.info()
        self.assertEqual(info["requested"], {"width": 800, "height": 480, "fps": 60.0})
        self.assertEqual(info["reported"], {"width": 320.0, "height": None, "fps": None})
        self.assertEqual(info["backend"], {"requested": "auto", "reported": "TEST_BACKEND"})
        self.assertTrue(info["is_open"])
        self.assertEqual(len(info["warnings"]), 6)
        info["warnings"].clear()
        info["requested"]["width"] = 99
        self.assertEqual(source.info()["requested"]["width"], 800)
        self.assertEqual(len(source.info()["warnings"]), 6)

    def test_failed_open_releases_and_stays_closed(self):
        source, capture = self.make_source(FakeCapture(opened=False))
        with self.assertRaisesRegex(CameraError, "Cannot open webcam"):
            source.open()
        self.assertFalse(source.is_open)
        self.assertEqual(capture.release_count, 1)

    def test_factory_exception_is_wrapped_and_stays_closed(self):
        factory = unittest.mock.Mock(side_effect=RuntimeError("acquire failed"))
        source = WebcamSource(capture_factory=factory)
        with self.assertRaisesRegex(CameraError, "acquire failed"):
            source.open()
        self.assertFalse(source.is_open)

    def test_open_probe_and_setup_exceptions_release(self):
        for method in ("isOpened", "set", "get", "getBackendName"):
            with self.subTest(method=method):
                source, capture = self.make_source()
                setattr(capture, method, unittest.mock.Mock(side_effect=RuntimeError("driver exception")))
                with self.assertRaisesRegex(CameraError, "driver exception"):
                    source.open()
                self.assertFalse(source.is_open)
                self.assertEqual(capture.release_count, 1)

    def test_keyboard_interrupt_during_setup_releases_without_wrapping(self):
        source, capture = self.make_source()
        capture.set = unittest.mock.Mock(side_effect=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            source.open()
        self.assertFalse(source.is_open)
        self.assertEqual(capture.release_count, 1)

    def test_failed_read_releases_and_requires_explicit_reopen(self):
        for result in ((False, None), RuntimeError("read exception"), (True, None)):
            with self.subTest(result=str(result)):
                source, capture = self.make_source(FakeCapture([result]))
                source.open()
                with self.assertRaises(CameraError):
                    source.read()
                self.assertFalse(source.is_open)
                self.assertEqual(capture.release_count, 1)
                with self.assertRaisesRegex(CameraError, "closed"):
                    source.read()
                self.assertEqual(capture.release_count, 1)

    def test_invalid_image_shapes_and_types_fail_closed(self):
        for image in (
            [], object(), np.zeros((0, 3, 3), np.uint8), np.zeros((3, 0, 3), np.uint8),
            np.zeros((3,), np.uint8), np.zeros((3, 3), np.uint8),
            np.zeros((3, 3, 1), np.uint8), np.zeros((3, 3, 4), np.uint8),
            np.zeros((3, 3, 3), np.float32),
        ):
            with self.subTest(shape=getattr(image, "shape", None)):
                source, capture = self.make_source(FakeCapture([(True, image)]))
                source.open()
                with self.assertRaisesRegex(CameraError, "invalid image"):
                    source.read()
                self.assertFalse(source.is_open)
                self.assertEqual(capture.release_count, 1)

    def test_invalid_clock_fails_closed(self):
        for clock in (lambda: -1, lambda: None, lambda: True, lambda: 0.25):
            source, capture = self.make_source(clock_ns=clock)
            source.open()
            with self.assertRaisesRegex(CameraError, "clock"):
                source.read()
            self.assertFalse(source.is_open)
            self.assertEqual(capture.release_count, 1)

    def test_clock_exception_releases(self):
        source, capture = self.make_source(clock_ns=unittest.mock.Mock(side_effect=RuntimeError("clock failed")))
        source.open()
        with self.assertRaisesRegex(CameraError, "clock failed"):
            source.read()
        self.assertEqual(capture.release_count, 1)
        self.assertFalse(source.is_open)

    def test_keyboard_interrupt_during_read_releases_without_wrapping(self):
        source, capture = self.make_source()
        source.open()
        capture.read = unittest.mock.Mock(side_effect=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            source.read()
        self.assertFalse(source.is_open)
        self.assertEqual(capture.release_count, 1)

    def test_timestamp_cannot_move_backwards(self):
        image = np.zeros((4, 6, 3), np.uint8)
        source, capture = self.make_source(FakeCapture([(True, image), (True, image)]))
        ticks = iter((2_000_000, 1_000_000))
        source._clock_ns = lambda: next(ticks)
        source.open()
        source.read()
        with self.assertRaisesRegex(CameraError, "backwards"):
            source.read()
        self.assertFalse(source.is_open)
        self.assertEqual(capture.release_count, 1)

    def test_release_exception_still_forgets_handle(self):
        source, capture = self.make_source()
        source.open()
        capture.release = unittest.mock.Mock(side_effect=RuntimeError("release failed"))
        with self.assertRaisesRegex(CameraError, "release failed"):
            source.close()
        self.assertFalse(source.is_open)
        source.close()
        capture.release.assert_called_once()

    def test_read_failure_is_preserved_when_release_also_fails(self):
        source, capture = self.make_source(FakeCapture([(False, None)]))
        source.open()
        capture.release = unittest.mock.Mock(side_effect=RuntimeError("release failed"))
        with self.assertRaisesRegex(CameraError, "did not return a frame"):
            source.read()
        self.assertFalse(source.is_open)
        self.assertTrue(any("release failed" in message for message in source.info()["warnings"]))


if __name__ == "__main__":
    unittest.main()
