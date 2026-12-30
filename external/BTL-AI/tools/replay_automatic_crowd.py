"""Causal numeric ablation: automatic labels over recorded upstream evidence.

Reuses recorded detector, identity and raw PAD outputs; never reads a face image
or changes ground truth. A blank array carries geometry only, never inference.
This cannot benchmark a model/camera or establish population spoof accuracy.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

from evaluation.pad_settings import load_optimization
from src.config import ROOT, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, PADResult, TrackAuthorization, TrackIdentity
from src.vision.crowd_verdict import classify_frame
from src.vision.track_liveness import TrackLivenessChecker
from tools.capture_crowd_diagnostic import write_private


def simulate(path, config):
    now = 0
    evidence = {}
    source_labels, labels, by_track = Counter(), Counter(), {}
    started = first_true = None
    frames = pad_calls = 0
    checked_pad_config = False

    class RecordedPAD:
        def check(self, image, face):
            nonlocal pad_calls
            raw = evidence.get(face.bbox)
            if raw is None:
                raise ValueError('Recorded current PAD score unavailable; do not fabricate evidence')
            if raw.get('live_score') is None and raw.get('status') != 'UNCERTAIN':
                raise ValueError('Binary recorded PAD evidence requires a score')
            pad_calls += 1
            return PADResult(**raw)

    def forbidden_challenge(_):
        raise AssertionError('Automatic replay must never create a head-turn challenge')

    optimization = load_optimization(ROOT/'config/pad_optimization.yaml', 'temporal_negative_latch')
    checker = TrackLivenessChecker(config, optimization, pad=RecordedPAD(),
                                  challenge_factory=forbidden_challenge, clock_ms=lambda: now,
                                  active_challenge=False)
    for line in Path(path).read_text().splitlines():
        record = json.loads(line)
        if record.get('event') == 'liveness_initialized':
            fields = ('model_sha256', 'crop_scale', 'min_crop_scale', 'live_threshold', 'spoof_threshold', 'stable_frames')
            if any(record.get('pad_config', {}).get(k) != getattr(config.pad, k) for k in fields):
                raise ValueError('Recorded PAD checkpoint, preprocessing or thresholds differ from replay config')
            checked_pad_config = True
        if record.get('event') != 'face_frame':
            continue
        if not checked_pad_config:
            raise ValueError('Recorded PAD config is required before replaying frames')
        if record.get('stage') != 4:
            raise ValueError('Only per-track stage-4 numeric logs are supported')
        now = record['authorization_timestamp_ms']
        width, height = record['actual_image_size']
        frame = Frame(record['frame_id'], record['timestamp_ms'], np.zeros((height, width, 3), np.uint8))
        if started is None:
            started = frame.timestamp_ms
        faces = tuple(FaceDetection(tuple(f['bbox']), f['detector_score'], tuple(map(tuple, f['landmarks'])),
                                   f['quality_status'], tuple(f['quality_reasons']), f['blur'])
                      for f in record['observation']['faces'])
        tracks = tuple(FaceTrack(**dict(t, bbox=tuple(t['bbox']), quality_reasons=tuple(t['quality_reasons'])))
                       for t in record['tracks'])
        identities = tuple(TrackIdentity(**i) for i in record['identities'])
        raw = {(d['track_id'], d['continuity_epoch']): d['raw_pad']
               for d in record['observation']['per_track_liveness']['tracks']}
        evidence = {t.bbox: raw.get((t.track_id, t.continuity_epoch)) for t in tracks}
        lives = checker.evaluate(frame, faces, tracks, identities)
        auth = tuple(TrackAuthorization(t.track_id, t.continuity_epoch, reason='DISPLAY_ONLY_NO_CONTROL') for t in tracks)
        analysis = FaceAnalysis(faces, tracks, identities, stage=4, liveness=lives, authorizations=auth,
                                crowd_label_mode='automatic_passive')
        verdicts = classify_frame(frame, analysis, config, now_ms=now, isolate_confirmed_spoof=True, automatic=True)
        if first_true is None and any(v.label == 'TRUE' for v in verdicts):
            first_true = frame.timestamp_ms-started
        source_labels.update(v['label'] for v in record['verdicts'])
        labels.update(v.label for v in verdicts)
        for verdict in verdicts:
            by_track.setdefault(str(verdict.track_id), Counter()).update([verdict.label])
        frames += 1
    if not frames:
        raise ValueError('No face-frame records')
    return dict(source_session=Path(path).stem, source_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                frames=frames, recorded_raw_pad_calls=pad_calls, source_labels=dict(source_labels),
                automatic_labels=dict(labels), automatic_labels_by_track=by_track,
                first_true_host_arrival_delta_ms=first_true, active_challenges_created=0,
                control_authority=False, checkpoint_or_threshold_changed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path, nargs='+')
    parser.add_argument('--config', type=Path, default=ROOT/'config/crowd_huan_recovery_candidate.yaml')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    cfg = load_config(args.config)
    result = dict(scope='NUMERIC_AUTOMATIC_LABEL_ABLATION_NOT_NEW_PHYSICAL_TEST',
                  upstream_detection_identity_pad_frozen=True,
                  runs=[simulate(path, cfg) for path in args.inputs])
    write_private(args.output, result)
    print('Replayed', len(result['runs']), 'logs; no model inference, camera, images or motor authority')


if __name__ == '__main__':
    main()
