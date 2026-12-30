"""Ablate duplicate-claim policy on numeric logs; never infer or rewrite labels.

Run as python -m tools.replay_crowd_authorization INPUT.jsonl [...] --output NEW.json.
Old logs lack the exact policy clock; their latest per-track decision clock is
an explicitly approximate substitute. Report baseline mismatch before comparing.
"""
import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
from pathlib import Path

from src.auth.policy import AuthorizationPolicy
from src.config import ROOT, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, Frame, TrackIdentity, TrackLiveness
from src.event_log import write_json
from src.vision.crowd_verdict import classify_frame


class GuardOnlyPolicy(AuthorizationPolicy):
    """OFFLINE ONLY: retain the extra positive PAD guard, isolate no claims."""
    def __init__(self, config):
        super().__init__(config, isolate_confirmed_spoof=True)

    def _isolated_claims(self, analysis, timestamp_ms, now_ms):
        return frozenset()


def replay_log(path, config):
    policies = {name: AuthorizationPolicy(config, isolate_confirmed_spoof=enabled)
                for name, enabled in [('baseline', False), ('candidate', True)]}
    policies['guard_only_ablation'] = GuardOnlyPolicy(config)
    counts = {name: dict(labels=Counter(), auth=Counter(), true_by_track=Counter(), controllable_by_track=Counter())
              for name in policies}
    clocks = Counter()
    frames = mismatch = changed = recorded_mismatch = 0
    recorded_policy = 'baseline'
    for line in Path(path).read_text().splitlines():
        r = json.loads(line)
        if r.get('event') == 'authorization_initialized':
            if r.get('automatic_crowd_labels') is True:
                raise ValueError('Automatic display logs have no authorization policy; do not compare their TRUE with VERIFIED/ARMED')
            recorded_policy = 'candidate' if r.get('isolate_confirmed_spoof_candidate') is True else 'baseline'
        if r.get('event') != 'face_frame':
            continue
        if r.get('stage') != 4:
            raise ValueError('Policy replay requires stage 4 face frames')
        ds = tuple(FaceDetection(tuple(f['bbox']), f['detector_score'], tuple(map(tuple, f['landmarks'])),
                                f['quality_status'], tuple(f['quality_reasons']), f['blur'])
                   for f in r['observation']['faces'])
        ts = tuple(FaceTrack(**dict(t, bbox=tuple(t['bbox']), quality_reasons=tuple(t['quality_reasons'])))
                   for t in r['tracks'])
        ids = tuple(TrackIdentity(**i) for i in r['identities'])
        ls = tuple(TrackLiveness(**v) for v in r['liveness'])
        analysis = FaceAnalysis(ds, ts, ids, stage=4, liveness=ls)
        now = r.get('authorization_timestamp_ms')
        if now is None:
            diagnostics = r['observation']['per_track_liveness']['tracks']
            now = max([r['timestamp_ms'], *(d['decision_timestamp_ms'] for d in diagnostics)])
            clocks['APPROXIMATE_LATEST_PER_TRACK_DECISION'] += 1
        else:
            clocks['EXACT_LOGGED_AUTHORIZATION_CLOCK'] += 1
        frame = Frame(r['frame_id'], r['timestamp_ms'], None)
        decisions = {}
        for name, policy in policies.items():
            auth = policy.evaluate(frame.frame_id, frame.timestamp_ms, analysis, now_ms=now)
            verdicts = classify_frame(frame, replace(analysis, authorizations=auth), config, now_ms=now,
                                      isolate_confirmed_spoof=name == 'candidate')
            decisions[name] = [(v.track_id, v.continuity_epoch, v.label) for v in verdicts]
            counts[name]['labels'].update(v.label for v in verdicts)
            counts[name]['auth'].update(a.auth_status for a in auth)
            counts[name]['true_by_track'].update(str(v.track_id) for v in verdicts if v.label == 'TRUE')
            counts[name]['controllable_by_track'].update(str(a.track_id) for a in auth if a.can_control)
        logged = [(v['track_id'], v['continuity_epoch'], v['label']) for v in r['verdicts']]
        mismatch += decisions['baseline'] != logged
        recorded_mismatch += decisions[recorded_policy] != logged
        changed += decisions['baseline'] != decisions['candidate']
        frames += 1
    if not frames:
        raise ValueError('No stage 4 frames to replay')
    return dict(source=str(path), sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(), frames=frames,
                clock_sources=dict(clocks), baseline_label_mismatch_frames=mismatch,
                recorded_policy=recorded_policy, recorded_policy_label_mismatch_frames=recorded_mismatch,
                candidate_changed_label_frames=changed, results=counts,
                scope='Same recorded upstream identity/PAD/challenge evidence; no inference, ground-truth change or official accuracy')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', type=Path, nargs='+')
    parser.add_argument('--config', type=Path, default=ROOT/'config/crowd_auth.yaml')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    result = dict(schema_version=1, candidate='isolate_confirmed_spoof',
                  default_policy_unchanged=True, model_or_threshold_changes=False,
                  runs=[replay_log(p, config) for p in args.inputs],
                  limitations=['Not a PAD model/crop ablation', 'Frame observations are correlated',
                               'Approximate clocks cannot prove equality at unlogged deadline boundaries',
                               'No official APCER/BPCER or outsider FAR from these mixed recordings'])
    write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
