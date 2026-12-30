"""Read-only chronological diagnosis of one frozen temporal PAD trial."""

import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path

from evaluation.pad_metrics import load_trials
from evaluation.pad_protocol import (append_csv, check_run, file_hash, validate_run_trials,
                                     write_json)
from evaluation.pad_report import _distribution, _frames
from src.vision.temporal_decision import TemporalConfig, TemporalDecision


INPUTS = ('config.json', 'manifest.json', 'trials.csv', 'frame_predictions.csv')


def input_hashes(directory):
    return {name: file_hash(Path(directory) / name) for name in INPUTS}


def load_records(directory):
    """Validate historical evidence without refreshing its frozen fingerprint."""
    directory = Path(directory)
    if (directory / 'pending_trial.json').exists():
        raise ValueError('Recover pending trial before diagnosis')
    config, manifest = check_run(directory, check_fingerprint=False)
    trials = validate_run_trials(config, manifest, load_trials(directory / 'trials.csv'))
    frames = _frames(directory / 'frame_predictions.csv', trials, config['run_id'], config['fingerprint'])
    return config, manifest, trials, frames


def temporal_input(row):
    """Use recorded post-inference/continuity inputs, or explicit legacy proxy."""
    if '_temporal_input' in row:
        payload = row['_temporal_input']
        return dict(timestamp_ms=row['decision_timestamp_ms'], label=payload['label'],
                    score=payload['score'], face_count=row['face_count'],
                    track_key=tuple(payload['track_key']) if payload['track_key'] is not None else None,
                    quality_good=payload['quality_good'], reason=payload['invalidate_reason'] or row['reason'])
    if not float(row['timestamp_ms']).is_integer():
        raise ValueError('Replay requires integer acquisition timestamps')
    return dict(timestamp_ms=int(row['timestamp_ms']), label=row['pad_label'], score=row['pad_score'],
                face_count=row['face_count'], track_key=None,
                quality_good=True if row['pad_score'] is not None else None, reason=row['reason'])


def feed(engine, row):
    result = engine.update(**temporal_input(row))
    payload = row.get('_temporal_input')
    if payload and payload['invalidate_reason'] is not None:
        result = engine.invalidate_current(payload['invalidate_reason'], spoof_evidence=payload['spoof_veto_only'])
    return result


def negative_bursts(rows, parameters):
    """Audit raw trusted runs even when old conflict code stops accumulation."""
    groups = []
    current = []
    for row in rows:
        item = temporal_input(row)
        boundary = current and (item['track_key'] != current[-1][1]['track_key'] or
                    item['timestamp_ms'] - current[-1][1]['timestamp_ms'] >= parameters.max_gap_ms)
        if boundary or item['label'] != 'SPOOF':
            if current:
                groups.append(current)
            current = []
        if item['label'] == 'SPOOF':
            current.append((row, item))
    if current:
        groups.append(current)
    result = []
    for group in groups:
        confirmation = None
        window = []
        for row, item in group:
            window = [(r, x) for r, x in window if item['timestamp_ms'] - x['timestamp_ms'] <= parameters.window_ms]
            window.append((row, item))
            if (len(window) >= parameters.min_spoof_frames and
                    item['timestamp_ms'] - window[0][1]['timestamp_ms'] >= parameters.min_spoof_ms):
                confirmation = row['frame_idx']
                break
        result.append(dict(start_frame=group[0][0]['frame_idx'], end_frame=group[-1][0]['frame_idx'],
                           frames=len(group), decision_span_ms=group[-1][1]['timestamp_ms']-group[0][1]['timestamp_ms'],
                           arrival_span_ms=group[-1][0]['timestamp_ms']-group[0][0]['timestamp_ms'],
                           first_confirmable_frame=confirmation))
    return result


def _range(values):
    return {'minimum': min(values), 'maximum': max(values)} if values else None


def diagnose_trial(directory, trial_id):
    before = input_hashes(directory)
    config, _, trials, frames = load_records(directory)
    settings = config.get('optimization', {}).get('settings', {})
    if settings.get('decision_policy') != 'temporal_v2':
        raise ValueError('Diagnosis requires the recorded temporal_v2 inputs')
    matches = [trial for trial in trials if trial['trial_id'] == trial_id]
    if len(matches) != 1:
        raise ValueError('Trial ID must identify exactly one retained trial')
    trial = matches[0]
    rows = [row for row in frames if row['trial_id'] == trial_id]
    if not rows:
        raise ValueError('Trial has no recorded frames')
    parameters = TemporalConfig(**settings['temporal'])
    engine = TemporalDecision(parameters, live_threshold=config['fingerprint']['pad']['live_threshold'],
                              spoof_threshold=config['fingerprint']['pad']['spoof_threshold'])
    audit = []
    first_veto = None
    first_live = None
    for row in rows:
        observation = temporal_input(row)
        was_veto = engine._spoof_veto
        result = feed(engine, row)
        if result.spoof_veto and not was_veto and first_veto is None:
            first_veto = dict(frame_idx=row['frame_idx'], arrival_ms=row['timestamp_ms'],
                              decision_ms=observation['timestamp_ms'], score=row['pad_score'],
                              elapsed_arrival_ms=row['timestamp_ms']-rows[0]['timestamp_ms'],
                              condition='Single trusted current quality-gated score <= spoof_threshold; no duration requirement')
        if row['pad_label'] == 'LIVE' and first_live is None:
            first_live = row['frame_idx']
        check = row['_diagnostics']['quality'].get('check') or {}
        audit.append(dict(frame_idx=row['frame_idx'], arrival_ms=int(row['timestamp_ms']),
                          decision_timestamp_ms=observation['timestamp_ms'], raw_label=row['pad_label'],
                          raw_score=row['pad_score'], raw_reason=row['reason'],
                          decision=result.status, decision_reason=result.reason,
                          stable_live_frames=result.stable_live_frames, stable_spoof_frames=result.stable_spoof_frames,
                          spoof_veto=result.spoof_veto, negative_latched=engine._negative_latched,
                          raw_live_seen=engine._raw_live_seen, ever_accepted_live=result.ever_accepted_live,
                          quality_status=check.get('quality_status'), context_status=check.get('context_status'),
                          track_id=row['face_track_id'], continuity_epoch=row['continuity_epoch']))
    metadata = json.loads(trial['camera_metadata_json'])
    final = engine.finish(metadata['decision_finish_timestamp_ms'], error=trial['final_decision'] == 'ERROR')
    if asdict(final) != metadata['temporal_final']:
        raise ValueError('Forensic replay does not match stored final state')
    checks = [row['_diagnostics']['quality'].get('check') for row in rows]
    checks = [check for check in checks if check]
    counts = Counter(row['pad_label'] for row in rows)
    reasons = Counter(row['reason'] for row in rows)
    bursts = negative_bursts(rows, parameters)
    document = dict(schema_version=1, run_id=config['run_id'], trial_id=trial_id,
        ground_truth=trial['ground_truth'], scope='One recorded presentation, not independent frame accuracy',
        frame_count=len(rows), scored_frames=sum(row['pad_score'] is not None for row in rows),
        raw_labels={label:counts[label] for label in ('LIVE','SPOOF','UNKNOWN','NO_FACE','ERROR')},
        raw_reasons=dict(reasons), low_quality_frames=reasons['LOW_QUALITY'],
        insufficient_context_frames=reasons['INSUFFICIENT_CONTEXT'],
        temporal_labels=dict(Counter(row['decision'] for row in audit)),
        temporal_reasons=dict(Counter(row['decision_reason'] for row in audit)),
        first_spoof_veto=first_veto, first_raw_live_frame=first_live,
        negative_latch_ever=any(row['negative_latched'] for row in audit), final=asdict(final),
        negative_bursts=bursts,
        confirmed_bursts_before_first_live=[burst for burst in bursts if burst['first_confirmable_frame'] is not None
                                           and first_live is not None and burst['first_confirmable_frame'] < first_live],
        quality_states=dict(Counter(check['quality_status'] for check in checks)),
        context_states=dict(Counter(check['context_status'] for check in checks)),
        tracking_states=dict(Counter(row['_diagnostics']['selected_tracking_status'] for row in rows)),
        confidence=_range([check['confidence'] for check in checks]),
        blur_variance=_range([check['current_blur_score'] for check in checks]),
        face_width_pixels=_range([check['face_size_original'][0] for check in checks]),
        face_height_pixels=_range([check['face_size_original'][1] for check in checks]),
        effective_crop_scale=_range([value for check in checks for value in (check['effective_crop_scale'] or [])]),
        frame_age_ms=_range([row['_diagnostics']['frame_age_ms'] for row in rows]),
        timing={'inference_ms':_distribution([row['inference_ms'] for row in rows if row['pad_score'] is not None]),
                'pipeline_ms':_distribution([row['pipeline_ms'] for row in rows]),
                'decision_ms':_distribution([row['decision_ms'] for row in rows]),
                'measured_seconds':trial['measured_seconds'], 'avg_fps':trial['avg_fps'],
                'first_live_acceptance_ms':None if not final.ever_accepted_live else 'See prefix audit'},
        parameters=asdict(parameters), input_sha256=before,
        provenance={'source_commit':config['fingerprint']['commit'],
                    'source_fingerprint_sha256':config['fingerprint_sha256'],
                    'analysis_source_sha256':file_hash(__file__),
                    'temporal_source_sha256':file_hash(Path(__file__).resolve().parents[1]/'src/vision/temporal_decision.py')},
        limits=['No raw pixels retained: lighting, glare and 80x80 image appearance cannot be verified.',
                'GOOD quality and available context do not prove the PAD model is correct.',
                'A transient LIVE in any counterfactual must be retained even if the final becomes UNKNOWN.'])
    if input_hashes(directory) != before:
        raise ValueError('Source evidence changed during diagnosis')
    return document, audit


def write_diagnosis(directory, trial_id, output):
    directory, output = Path(directory).resolve(), Path(output).resolve()
    if output == directory or output.is_relative_to(directory) or directory.is_relative_to(output):
        raise ValueError('Use a separate new output directory')
    if output.exists():
        raise ValueError('Output already exists; never overwrite evidence')
    document, audit = diagnose_trial(directory, trial_id)
    output.mkdir(parents=True, mode=0o700)
    write_json(output/'diagnosis.json', document, exclusive=True)
    append_csv(output/'all_frames.csv', tuple(audit[0]), audit)
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--trial-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    document = write_diagnosis(args.run_dir, args.trial_id, args.output)
    print(json.dumps({'frames':document['frame_count'], 'labels':document['raw_labels'],
                      'first_veto':document['first_spoof_veto'],
                      'negative_latch_ever':document['negative_latch_ever']}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
