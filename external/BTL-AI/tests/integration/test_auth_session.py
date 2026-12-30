"""Per-track authorization wiring with a fake camera/clock and the real policy."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from src.config import DEFAULT_AUTH_CONFIG, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, TrackIdentity, TrackLiveness
from src.event_log import EventLog
from src.session import run_capture
from tests.integration.test_session import FakeClock, FakeSource


class AuthSource(FakeSource):
    def read(self):
        frame = super().read()
        return replace(frame, image=np.zeros((480, 640, 3), np.uint8))


class PassedPipeline:
    def __init__(self, *, outsider=False, fail_at=None, clock=None, inference_delay=0):
        self.outsider = outsider
        self.fail_at = fail_at
        self.clock = clock
        self.inference_delay = inference_delay

    def process(self, frame):
        if frame.frame_id == self.fail_at:
            raise RuntimeError("model failed")
        face = FaceDetection((100., 100., 200., 250.), .99)
        track = FaceTrack(1, face.bbox, .99, "GOOD", (), frame.timestamp_ms)
        identity = TrackIdentity(1, 0, "member_001", .9, "MATCHED", 5)
        live = TrackLiveness(1, 0, "LIVE", "LIVE", .99, "PASSED", "",
                             "PAD_AND_CHALLENGE_PASSED", 7, 7, 5000)
        faces, tracks, identities, liveness = [face], [track], [identity], [live]
        if self.outsider:
            other = FaceDetection((350., 100., 450., 250.), .99)
            faces.append(other)
            tracks.append(FaceTrack(2, other.bbox, .99, "GOOD", (), frame.timestamp_ms))
            identities.append(TrackIdentity(2, 0, "UNKNOWN", .2, "BELOW_THRESHOLD", 0))
            liveness.append(TrackLiveness(2, 0, reason="IDENTITY_NOT_CONFIRMED"))
        if self.inference_delay:
            self.clock.now += self.inference_delay
            liveness[0] = replace(live, valid_until_ms=frame.timestamp_ms + 200)
        return FaceAnalysis(tuple(faces), tuple(tracks), tuple(identities), stage=4, liveness=tuple(liveness))


class AuthSessionTests(unittest.TestCase):
    def run_auth(self, *, pipeline=None, source_options=None, ui_factory=None, source_type=AuthSource,
                 clock_fail_after=None, fps_clock_type=FakeClock, crowd_labels=False, isolate_confirmed_spoof=False,
                 automatic_crowd_labels=False):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "audit.jsonl"
        self.clock = fps_clock_type()
        self.source = source_type(self.clock, **(source_options or {}))
        if pipeline is None:
            pipeline = PassedPipeline()
        if pipeline.clock == "session":
            pipeline.clock = self.clock
        config = replace(load_config(DEFAULT_AUTH_CONFIG), warmup_frames=0)
        clock_calls = 0

        def authorization_clock_ms():
            nonlocal clock_calls
            clock_calls += 1
            if clock_fail_after is not None and clock_calls > clock_fail_after:
                raise RuntimeError("authorization clock failed")
            return int(self.clock() * 1000)

        with EventLog(self.path, stage=4) as log:
            result = run_capture(config, 1, ui_factory is not None, log,
                                 source_factory=lambda **_: self.source, pipeline_factory=lambda _: pipeline,
                                 clock=self.clock, ui_factory=ui_factory,
                                 authorization_clock_ms=authorization_clock_ms, test_case="live", crowd_labels=crowd_labels,
                                 isolate_confirmed_spoof=isolate_confirmed_spoof,
                                 automatic_crowd_labels=automatic_crowd_labels)
        self.events = [json.loads(line) for line in self.path.read_text().splitlines()]
        self.frames = [event for event in self.events if event["event"] == "face_frame"]
        self.assertTrue(self.source.closed)
        self.assertEqual(result["auth_status"], "LOCKED")
        self.assertEqual(result["commands_emitted"], 0)
        self.assertEqual(result["protocol_status"], "NOT_CONFIGURED")
        self.assertTrue(all(event["decision"] == "DENY" for event in self.events))
        return result

    def test_automatic_true_never_constructs_policy_or_arms_even_with_camera_failure(self):
        class AutomaticPipeline(PassedPipeline):
            liveness_checker = SimpleNamespace(active_challenge_enabled=False)

            def process(self, frame):
                analysis = super().process(frame)
                lives = tuple(replace(l, status='UNCERTAIN', challenge_status='DISABLED', prompt='',
                              step_index=0, total_steps=0, valid_until_ms=None,
                              passive_status='LIVE', live_score=.99, pad_temporal_status='LIVE',
                              pad_valid_until_ms=frame.timestamp_ms+500) for l in analysis.liveness)
                return replace(analysis, liveness=lives)

        with patch('src.auth.policy.AuthorizationPolicy', side_effect=AssertionError('No control policy in display-only mode')):
            result = self.run_auth(pipeline=AutomaticPipeline(), crowd_labels=True, automatic_crowd_labels=True)
            self.assertEqual(result['mode'], 'crowd_automatic_headless')
            self.assertEqual(result['crowd']['observations']['TRUE'], 8)
            self.assertFalse(result['authorization']['ever_armed'])
            self.assertTrue(all(a['auth_status']=='LOCKED' and not a['can_control']
                                for f in self.frames for a in f['authorizations']))
            self.assertTrue(all(f['crowd_label_mode']=='automatic_passive' for f in self.frames))
            result = self.run_auth(pipeline=AutomaticPipeline(), crowd_labels=True, automatic_crowd_labels=True,
                                   source_options={'fail_at': 3})
            self.assertEqual(result['status'], 'failed')
            self.assertFalse(result['authorization']['ever_armed'])

    def test_automatic_refuses_enabled_challenge_before_opening_camera(self):
        config = load_config(DEFAULT_AUTH_CONFIG)
        source_factory = Mock()
        with tempfile.TemporaryDirectory() as directory:
            with EventLog(Path(directory)/'log.jsonl', stage=4) as log:
                result = run_capture(config, 1, False, log, source_factory=source_factory,
                                     pipeline_factory=lambda _: PassedPipeline(), crowd_labels=True,
                                     automatic_crowd_labels=True)
        source_factory.assert_not_called()
        self.assertEqual(result['status'], 'failed')
        self.assertIn('challenge explicitly disabled', result['errors'][0])
        self.assertEqual(result['commands_emitted'], 0)

    def test_candidate_session_records_flag_clock_and_cannot_bypass_missing_temporal(self):
        result = self.run_auth(crowd_labels=True, isolate_confirmed_spoof=True)
        self.assertTrue(result['crowd']['isolate_confirmed_spoof_candidate'])
        self.assertEqual(result['crowd']['observations']['TRUE'], 0)
        self.assertFalse(result['authorization']['ever_armed'])
        self.assertTrue(all(type(r['authorization_timestamp_ms']) is int for r in self.frames))

    def test_crowd_labels_are_logged_per_track_and_missing_temporal_never_looks_true(self):
        result = self.run_auth(pipeline=PassedPipeline(outsider=True), crowd_labels=True)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['crowd']['observations']['TRUE'], 0)
        self.assertGreater(result['crowd']['observations']['UNKNOWN'], 0)
        self.assertTrue(all(len(frame['verdicts']) == 2 for frame in self.frames))
        self.assertTrue(all(v['label'] == 'UNKNOWN' for frame in self.frames for v in frame['verdicts']))

    def test_crowd_session_logs_true_and_false_independently_without_commands(self):
        class TemporalFixture(PassedPipeline):
            def process(self, frame):
                analysis = super().process(frame)
                lives = [replace(item, pad_temporal_status='LIVE', pad_valid_until_ms=frame.timestamp_ms + 500,
                                 passive_status='LIVE', live_score=.99) for item in analysis.liveness]
                identities = list(analysis.identities)
                identities[1] = replace(identities[1], nonmember_stable_frames=5)
                return replace(analysis, liveness=tuple(lives), identities=tuple(identities))
        result = self.run_auth(pipeline=TemporalFixture(outsider=True), crowd_labels=True)
        self.assertGreater(result['crowd']['observations']['TRUE'], 0)
        self.assertGreater(result['crowd']['observations']['FALSE'], 0)
        for frame in self.frames:
            self.assertEqual({item['track_id']: item['label'] for item in frame['verdicts']}, {1: 'TRUE', 2: 'FALSE'})

    def test_real_policy_verifies_then_arms_member_and_cleanup_revokes(self):
        result = self.run_auth(pipeline=PassedPipeline(outsider=True))
        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["authorization"]["ever_armed"])
        self.assertEqual(result["authorization"]["observations"]["VERIFIED"], 1)
        self.assertEqual(result["authorization"]["observations"]["ARMED"], 7)
        self.assertEqual(result["authorization"]["safe_stop_requests"], 1)
        for frame in self.frames:
            by_id = {item["track_id"]: item for item in frame["authorizations"]}
            self.assertEqual(by_id[2]["auth_status"], "LOCKED")
            self.assertFalse(by_id[2]["can_control"])
        reset = next(event for event in self.events if event["event"] == "authorization_revoked")
        self.assertTrue(any(item["track_id"] == 1 and item["safe_stop_required"] for item in reset["authorizations"]))
        self.assertNotIn("private_capture", result)

    def test_camera_error_after_arming_revokes_and_requests_logical_stop(self):
        result = self.run_auth(source_options={"fail_at": 4})
        self.assertEqual(result["status"], "failed")
        self.assertTrue(result["authorization"]["ever_armed"])
        self.assertEqual(result["authorization"]["safe_stop_requests"], 1)

    def test_model_error_after_arming_revokes(self):
        result = self.run_auth(pipeline=PassedPipeline(fail_at=3))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["authorization"]["safe_stop_requests"], 1)

    def test_ui_error_after_arming_revokes_and_closes_window(self):
        class UI:
            closed = False

            def __init__(self, *_):
                self.calls = 0

            def show(self, *_):
                self.calls += 1
                if self.calls == 2:
                    raise RuntimeError("display failed")
                return True

            def close(self):
                UI.closed = True

        result = self.run_auth(ui_factory=UI)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(UI.closed)
        self.assertEqual(result["authorization"]["safe_stop_requests"], 1)

    def test_expiry_during_inference_cannot_arm(self):
        result = self.run_auth(pipeline=PassedPipeline(clock="session", inference_delay=.25))
        self.assertFalse(result["authorization"]["ever_armed"])
        self.assertFalse(any(frame["auth_status"] == "ARMED" for frame in self.frames))

    def test_policy_metadata_error_preserves_stop_audit_and_cleanup(self):
        class RepeatedFrameSource(AuthSource):
            def read(self):
                frame = super().read()
                return replace(frame, frame_id=1) if frame.frame_id == 2 else frame

        result = self.run_auth(source_type=RepeatedFrameSource)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(result["authorization"]["ever_armed"])
        self.assertEqual(result["authorization"]["safe_stop_requests"], 1)

    def test_clock_failure_cannot_prevent_final_revocation(self):
        result = self.run_auth(clock_fail_after=2)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(result["authorization"]["ever_armed"])
        self.assertEqual(result["authorization"]["safe_stop_requests"], 1)

    def test_failed_measurement_clock_cannot_skip_camera_or_ui_cleanup(self):
        owner = self

        class FailedClock(FakeClock):
            failed = False

            def __call__(self):
                if self.failed:
                    raise RuntimeError("measurement clock failed")
                return super().__call__()

        class UI:
            closed = False

            def __init__(self, *_):
                pass

            def show(self, frame, *_):
                if frame.frame_id == 1:
                    owner.clock.failed = True
                return True

            def close(self):
                UI.closed = True

        result = self.run_auth(ui_factory=UI, fps_clock_type=FailedClock)
        self.assertEqual(result["status"], "failed")
        self.assertTrue(UI.closed)
        self.assertEqual(result["authorization"]["safe_stop_requests"], 1)
        self.assertTrue(any("Measurement clock" in error for error in result["errors"]))


if __name__ == "__main__":
    unittest.main()
