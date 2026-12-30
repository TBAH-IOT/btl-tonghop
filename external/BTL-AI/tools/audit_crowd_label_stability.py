"""Summarize recorded labels, never infer truth, smooth labels or run a model.

Frame/track counts are not independent trial accuracy. UNKNOWN and missing
member matches remain in denominators. Adjacent TRUE/UNKNOWN changes count
only on the same (track_id, epoch); TRUE run durations are sampled lower bounds.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from src.ui.crowd_labels import CrowdDisplaySettings, CrowdLabelPresentation
from tools.capture_crowd_diagnostic import write_private


def summarize_frames(frames, member='xuan_huan'):
    labels, reasons, member_labels, faces = Counter(), Counter(), Counter(), Counter()
    member_reasons, by_track, raw_member = Counter(), {}, Counter()
    previous = None
    run_start = run_last = None
    longest = changes = true_three = true_false = true_two_false = 0
    control_observations = 0
    last_clock = last_id = None
    for frame in frames:
        clock, frame_id = frame['timestamp_ms'], frame['frame_id']
        if last_clock is not None and (clock <= last_clock or frame_id <= last_id):
            raise ValueError('Frame IDs and timestamps must strictly increase')
        last_clock, last_id = clock, frame_id
        current = Counter(v['label'] for v in frame['verdicts'])
        labels.update(current)
        reasons.update(v['reason'] for v in frame['verdicts'])
        faces[frame['detected_faces']] += 1
        true_three += frame['detected_faces'] >= 3 and current['TRUE'] > 0
        true_false += current['TRUE'] > 0 and current['FALSE'] > 0
        true_two_false += current['TRUE'] > 0 and current['FALSE'] >= 2
        key = lambda item: (item['track_id'], item['continuity_epoch'])
        for verdict in frame['verdicts']:
            by_track.setdefault(str(verdict['track_id']), Counter())[verdict['label']] += 1
        control_observations += sum(a['can_control'] or a['auth_status'] != 'LOCKED'
                                    or a['valid_until_ms'] is not None
                                    for a in frame.get('authorizations', []))
        active = {key(t) for t in frame['tracks'] if t['tracking_status'] == 'ACTIVE'}
        matches = [key(i) for i in frame['identities'] if i['identity'] == member and key(i) in active]
        member_key = matches[0] if len(matches) == 1 else None
        label = 'NO_CURRENT_MATCH' if not matches else 'MULTIPLE_CURRENT_MATCHES'
        if member_key is not None:
            verdicts = [v for v in frame['verdicts'] if key(v) == member_key]
            if len(verdicts) != 1:
                raise ValueError('Current member match requires one recorded verdict')
            label = verdicts[0]['label']
            member_reasons[verdicts[0]['reason']] += 1
            records = (frame.get('observation') or {}).get('per_track_liveness', {}).get('tracks', [])
            raw_member.update(r['raw_pad']['reason'] for r in records if key(r) == member_key)
        member_labels[label] += 1
        if previous is not None and member_key is not None and member_key == previous[0]:
            changes += {previous[1], label} == {'TRUE', 'UNKNOWN'}
        if label == 'TRUE':
            if previous != (member_key, 'TRUE'):
                if run_start is not None:
                    longest = max(longest, run_last - run_start)
                run_start = clock
            run_last = clock
        elif run_start is not None:
            longest = max(longest, run_last - run_start)
            run_start = run_last = None
        previous = member_key, label
    if run_start is not None:
        longest = max(longest, run_last - run_start)
    total = sum(labels.values())
    return dict(frames=len(frames), label_observations=dict(labels),
                label_observation_rates={k: v/total for k, v in labels.items()} if total else {},
                all_verdict_reasons=dict(reasons), by_display_track={k: dict(v) for k, v in by_track.items()},
                detector_face_histogram=dict(faces), member_current_match_labels=dict(member_labels),
                member_current_match_reasons=dict(member_reasons), member_raw_pad_reasons=dict(raw_member),
                adjacent_member_true_unknown_changes_same_epoch=changes,
                longest_member_true_sampled_span_ms=longest,
                frames_at_least_three_detections_and_true=true_three,
                frames_true_and_false=true_false, frames_true_and_two_false=true_two_false,
                control_capable_observations=control_observations)


def audit(path):
    path = Path(path)
    events = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    frames = [event for event in events if event['event'] == 'face_frame']
    report_path = path.with_suffix('.json')
    report = json.loads(report_path.read_text())
    if len(frames) != report['frames_read']:
        raise ValueError('Frame count differs from completed capture summary')
    result = summarize_frames(frames)
    result['ui_projection_ablation'] = summarize_presentation(frames)
    result.update(session_id=report['session_id'], source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  report_sha256=hashlib.sha256(report_path.read_bytes()).hexdigest(),
                  measured_seconds=report['measured_seconds'], fps=report['measured_fps'],
                  pipeline_latency_ms=report['vision']['processing_latency_ms'],
                  read_latency_ms=report['read_latency_ms'], camera=report['camera_after_close'],
                  actual_frame_sizes=report['actual_frame_sizes'], errors=report['errors'],
                  commands_emitted=report['commands_emitted'])
    return result


def summarize_presentation(frames):
    """One-factor display ablation on identical recorded business verdicts."""
    phases = {}
    for name, delay, use_confirmed in (('three_current_labels', 0, False),
                                       ('positive_confirmation_500ms', 500, False),
                                       ('confirmed_result_with_current_status', 500, True)):
        presentation = CrowdLabelPresentation(CrowdDisplaySettings(true_confirmation_ms=delay))
        counts, current_counts, previous = Counter(), Counter(), {}
        changes = extra_current_true = suspended_history_true = 0
        for frame in frames:
            tracks = tuple(SimpleNamespace(**item) for item in frame['tracks'])
            identities = tuple(SimpleNamespace(**item) for item in frame['identities'])
            verdicts = tuple(SimpleNamespace(**item) for item in frame['verdicts'])
            display = presentation.update(frame['frame_id'], frame['timestamp_ms'], tracks, identities, verdicts)
            raw = {(v.track_id, v.continuity_epoch): v.label for v in verdicts}
            labels = {}
            for key, item in display.items():
                current_counts[item.label] += 1
                label = (item.confirmed_label or item.label) if use_confirmed else item.label
                counts[label] += 1
                suspended_history_true += use_confirmed and label == 'TRUE' and item.label != 'TRUE'
                extra_current_true += item.label == 'TRUE' and raw.get(key) != 'TRUE'
                changes += key in previous and previous[key] != label
                labels[key] = label
            previous = labels
        if extra_current_true:
            raise ValueError('Display projection added a current TRUE absent in core evidence')
        phases[name] = dict(main_label_observations=dict(counts), current_display_observations=dict(current_counts),
                           adjacent_main_label_changes_same_epoch=changes,
                           historical_true_but_currently_not_accepted=suspended_history_true,
                           additional_current_true_observations=extra_current_true)
    return phases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs', nargs='+', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    write_private(args.output, dict(scope='RECORDED_LABEL_STABILITY_NOT_ACCURACY',
                                   source_logs_modified=False, model_inference=False,
                                   runs=[audit(path) for path in args.logs]))


if __name__ == '__main__':
    main()
