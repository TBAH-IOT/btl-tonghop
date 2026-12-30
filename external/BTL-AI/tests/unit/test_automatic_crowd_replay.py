"""Frozen numeric upstream evidence, never synthetic image/model accuracy."""
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import unittest

from src.config import ROOT, load_config
from src.core.types import FaceDetection, FaceTrack, TrackIdentity
from tools.replay_automatic_crowd import simulate


class AutomaticCrowdReplayTests(unittest.TestCase):
    def replay(self, scores):
        cfg = load_config(ROOT/'config/crowd_huan_recovery_candidate.yaml')
        face = FaceDetection((200., 150., 250., 210.), .99, blur_score=100.)
        records = [dict(event='liveness_initialized', pad_config={k: getattr(cfg.pad, k) for k in
                   ('model_sha256', 'crop_scale', 'min_crop_scale', 'live_threshold', 'spoof_threshold', 'stable_frames')})]
        for i, score in enumerate(scores):
            timestamp = 1000+i*100
            track = FaceTrack(1, face.bbox, .99, 'GOOD', (), timestamp)
            records.append(dict(event='face_frame', stage=4, frame_id=i, timestamp_ms=timestamp,
                authorization_timestamp_ms=timestamp, actual_image_size=[640, 480], tracks=[asdict(track)],
                identities=[asdict(TrackIdentity(1, 0, 'xuan_huan', .9, 'MATCHED', 5))],
                verdicts=[dict(label='PENDING')], observation=dict(faces=[dict(bbox=face.bbox,
                detector_score=.99, landmarks=[], quality_status='GOOD', quality_reasons=[], blur=100.)],
                per_track_liveness=dict(tracks=[dict(track_id=1, continuity_epoch=0, raw_pad=dict(
                status='LIVE' if score >= .9 else 'SPOOF', live_score=score, reason='EXAMPLE_ONLY'))]))))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'example.jsonl'
            original = '\n'.join(json.dumps(r) for r in records)+'\n'
            path.write_text(original)
            result = simulate(path, cfg)
            self.assertEqual(path.read_text(), original)
            return result

    def test_stable_member_has_automatic_true_without_challenge_or_control(self):
        result = self.replay([.99]*20)
        self.assertGreater(result['automatic_labels']['TRUE'], 0)
        self.assertGreaterEqual(result['first_true_host_arrival_delta_ms'], 250)
        self.assertFalse(result['control_authority'])
        self.assertEqual(result['active_challenges_created'], 0)

    def test_matching_photo_and_initial_conflict_cannot_turn_true(self):
        result = self.replay([.01]*20)
        self.assertNotIn('TRUE', result['automatic_labels'])
        self.assertGreater(result['automatic_labels']['SPOOF'], 0)
        result = self.replay([.01]+[.99]*19)
        self.assertNotIn('TRUE', result['automatic_labels'])
        self.assertEqual(result['automatic_labels'], {'UNKNOWN': 20})


if __name__ == '__main__':
    unittest.main()
