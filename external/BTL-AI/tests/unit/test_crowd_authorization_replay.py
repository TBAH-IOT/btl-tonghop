"""Same-log policy ablation with explicit clock provenance, no image IO."""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tests.unit import test_spoof_isolation as fixture
from tools.replay_crowd_authorization import replay_log


class CrowdAuthorizationReplayTests(unittest.TestCase):
    def test_automatic_true_cannot_be_compared_as_verified_authorization(self):
        config, record = self.record()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'automatic.jsonl'
            path.write_text(json.dumps(dict(event='authorization_initialized', automatic_crowd_labels=True))+'\n'
                            +json.dumps(record)+'\n')
            with self.assertRaisesRegex(ValueError, 'no authorization policy'):
                replay_log(path, config)
    def record(self):
        data = fixture.SpoofIsolationTests()
        data.setUp()
        _, labels = data.evaluate(candidate=False)
        return data.cfg, dict(event='face_frame', stage=4, frame_id=10, timestamp_ms=1000,
            authorization_timestamp_ms=1000,
            tracks=[asdict(t) for t in data.tracks], identities=[asdict(i) for i in data.ids],
            liveness=[asdict(data.real), asdict(data.spoof)], verdicts=[asdict(v) for v in labels],
            observation=dict(faces=[dict(bbox=f.bbox, detector_score=f.confidence,
                landmarks=f.landmarks, quality_status=f.quality_status, quality_reasons=f.quality_reasons,
                blur=f.blur_score) for f in data.faces], per_track_liveness=dict(tracks=[])))

    def test_exact_clock_ablation_separates_guard_and_claim_isolation_without_mutating_source(self):
        config, record = self.record()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'source.jsonl'
            path.write_text(json.dumps(record)+'\n')
            before = path.read_bytes()
            result = replay_log(path, config)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(result['sha256'], hashlib.sha256(before).hexdigest())
            self.assertEqual(result['baseline_label_mismatch_frames'], 0)
            self.assertEqual(result['clock_sources'], {'EXACT_LOGGED_AUTHORIZATION_CLOCK': 1})
            self.assertNotIn('TRUE', result['results']['baseline']['labels'])
            self.assertNotIn('TRUE', result['results']['guard_only_ablation']['labels'])
            self.assertEqual(result['results']['candidate']['labels']['TRUE'], 1)
            self.assertEqual(result['results']['candidate']['labels']['SPOOF'], 1)

    def test_old_clock_is_marked_approximate(self):
        config, record = self.record()
        del record['authorization_timestamp_ms']
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'old.jsonl'
            path.write_text(json.dumps(record)+'\n')
            self.assertEqual(replay_log(path, config)['clock_sources'],
                             {'APPROXIMATE_LATEST_PER_TRACK_DECISION': 1})

    def test_candidate_recording_compares_against_its_recorded_policy(self):
        config, record = self.record()
        data = fixture.SpoofIsolationTests()
        data.setUp()
        _, verdicts = data.evaluate(candidate=True)
        record['verdicts'] = [asdict(v) for v in verdicts]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'candidate.jsonl'
            path.write_text(json.dumps(dict(event='authorization_initialized', isolate_confirmed_spoof_candidate=True))
                            +'\n'+json.dumps(record)+'\n')
            result = replay_log(path, config)
            self.assertEqual(result['recorded_policy'], 'candidate')
            self.assertEqual(result['recorded_policy_label_mismatch_frames'], 0)
            self.assertEqual(result['baseline_label_mismatch_frames'], 1)

    def test_no_auth_frames_are_not_reported_as_successful_ablation(self):
        config, record = self.record()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'bad.jsonl'
            for value in [dict(event='session_start'), dict(record, stage=1)]:
                path.write_text(json.dumps(value)+'\n')
                with self.assertRaises(ValueError):
                    replay_log(path, config)
