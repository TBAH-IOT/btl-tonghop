"""Offline SPOOF-confirmation probes with unresolved-negative safety auditing.

Never edits source data, invokes a camera/model, selects a live profile, or
combines exploratory/independent runs into a misleading accuracy denominator.
"""

import argparse
from collections import Counter
from dataclasses import asdict, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from evaluation.pad_metrics import compute_metrics
from evaluation.pad_protocol import append_csv, file_hash, write_json
from evaluation.pad_report import _distribution
from evaluation.pad_trial_diagnosis import feed, input_hashes, load_records, temporal_input
from src.vision.confirmed_temporal import ConfirmedTemporalDecision
from src.vision.temporal_decision import TemporalConfig, TemporalDecision


VARIANTS = ('temporal_v2', 'latch_off_control', 'confirm_probe', 'confirm_guarded')


def _engine(variant, parameters, thresholds):
    arguments = dict(live_threshold=thresholds['live_threshold'], spoof_threshold=thresholds['spoof_threshold'])
    if variant == 'temporal_v2':
        return TemporalDecision(parameters, **arguments)
    if variant == 'latch_off_control':
        return TemporalDecision(replace(parameters,final_negative_latch=False), **arguments)
    if variant not in VARIANTS:
        raise ValueError('Unknown offline variant')
    return ConfirmedTemporalDecision(parameters, allow_pending_live=variant == 'confirm_probe', **arguments)


def replay(variant, parameters, thresholds, trial, frames, *, finish_ms):
    engine = _engine(variant, parameters, thresholds)
    prefixes = []
    first_valid_arrival = first_valid_decision = first_raw_live = None
    first_live = first_binary = first_veto = None
    first_live_frame = first_veto_frame = None
    pending_acceptances = 0
    for frame in frames:
        item = temporal_input(frame)
        # Exploratory logs have track/epoch but no post-inference clock. Keep
        # their logged arrival clock as an explicitly limited proxy.
        if '_exploratory_track_key' in frame:
            item['track_key'] = frame['_exploratory_track_key']
        if item['score'] is not None and first_valid_arrival is None:
            first_valid_arrival = frame['timestamp_ms']
            first_valid_decision = item['timestamp_ms']
        if item['label'] == 'LIVE' and first_raw_live is None:
            first_raw_live = item['timestamp_ms']
        begin = time.perf_counter_ns()
        if '_exploratory_track_key' in frame:
            result = engine.update(**item)
        else:
            result = feed(engine, frame)
        compute_ms = (time.perf_counter_ns()-begin)/1_000_000
        diagnostic = engine.diagnostics() if isinstance(engine, ConfirmedTemporalDecision) else {}
        if result.spoof_veto and first_veto is None:
            first_veto, first_veto_frame = item['timestamp_ms'], frame['frame_idx']
        if result.current_live_allowed and first_live is None:
            first_live, first_live_frame = item['timestamp_ms'], frame['frame_idx']
        if result.status in ('LIVE','SPOOF') and first_binary is None:
            first_binary = item['timestamp_ms']
        pending_acceptance = bool(result.current_live_allowed and diagnostic.get('unresolved_negative'))
        pending_acceptances += pending_acceptance
        prefixes.append(dict(variant=variant, run_id=trial['run_id'], trial_id=trial['trial_id'],
            frame_idx=frame['frame_idx'], timestamp_ms=item['timestamp_ms'], raw_label=frame['pad_label'],
            raw_score=frame['pad_score'], status=result.status, reason=result.reason,
            ever_accepted_live=result.ever_accepted_live, current_live_allowed=result.current_live_allowed,
            spoof_veto=result.spoof_veto, unresolved_negative=diagnostic.get('unresolved_negative',False),
            negative_latched=engine._negative_latched, stable_live_frames=result.stable_live_frames,
            stable_spoof_frames=result.stable_spoof_frames,
            pending_acceptance_violation=pending_acceptance, compute_ms=compute_ms))
    final = engine.finish(finish_ms, error=trial['final_decision']=='ERROR')
    updated = dict(trial, final_decision=final.status, ever_accepted_live=final.ever_accepted_live,
                   valid_processed=final.status in ('LIVE','SPOOF'), decision_latency_ms=None, avg_fps=None)
    detail = dict(variant=variant, run_id=trial['run_id'], trial_id=trial['trial_id'],
        ground_truth=trial['ground_truth'], attack_type=trial['attack_type'],
        source_final=trial['final_decision'], source_ever_accepted_live=trial['ever_accepted_live'],
        final_decision=final.status, ever_accepted_live=final.ever_accepted_live, final_reason=final.reason,
        first_live_frame=first_live_frame, first_veto_frame=first_veto_frame,
        first_confirmed_ms=(engine.diagnostics()['first_confirmed_ms'] if isinstance(engine,ConfirmedTemporalDecision) else None),
        first_live_from_valid_face_ms=None if first_live is None else first_live-first_valid_arrival,
        first_live_from_valid_decision_ms=None if first_live is None else first_live-first_valid_decision,
        first_live_from_raw_live_ms=None if first_live is None else first_live-first_raw_live,
        first_binary_from_valid_face_ms=None if first_binary is None or first_valid_arrival is None else first_binary-first_valid_arrival,
        pending_acceptance_prefixes=pending_acceptances,
        measured_new_pipeline=False, frames_replayed=len(frames))
    return updated, detail, prefixes


def analyze_run(directory):
    before = input_hashes(directory)
    config, manifest, trials, frames = load_records(directory)
    if config['phase'] != 'pilot':
        raise ValueError('Confirmation experiments accept pilot/validation only, never official test')
    stored = config.get('optimization',{}).get('settings',{}).get('temporal')
    parameters = TemporalConfig(**stored) if stored else TemporalConfig(keep_scored_gray=True, final_negative_latch=True)
    planned_ids = {row['trial_id'] for row in manifest}
    variants, details, prefixes = {}, [], []
    for variant in VARIANTS:
        transformed = []
        for trial in trials:
            sequence = [frame for frame in frames if frame['trial_id']==trial['trial_id']]
            metadata = json.loads(trial.get('camera_metadata_json') or '{}')
            finish_ms = (metadata['decision_finish_timestamp_ms'] if 'decision_finish_timestamp_ms' in metadata else
                         int(sequence[-1]['timestamp_ms']) if sequence else None)
            updated, detail, history = replay(variant, parameters, config['fingerprint']['pad'],
                                              trial, sequence, finish_ms=finish_ms)
            transformed.append(updated)
            details.append(detail)
            prefixes.extend(history)
        variants[variant] = dict(
            parameters=asdict(replace(parameters,final_negative_latch=False)) if variant=='latch_off_control' else asdict(parameters),
            all_attempts=compute_metrics(transformed),
            planned_only=compute_metrics([row for row in transformed if row['trial_id'] in planned_ids]),
            pending_acceptance_prefixes=sum(row['pending_acceptance_prefixes'] for row in details if row['variant']==variant),
            decision_compute_ms=_distribution([row['compute_ms'] for row in prefixes if row['variant']==variant]))
    # Do not let a late UNKNOWN conceal a newly accepted attack prefix.
    old={row['trial_id']:row for row in details if row['variant']=='temporal_v2'}
    for variant in VARIANTS:
        variants[variant]['new_attack_accepts_vs_old']=[row['trial_id'] for row in details
            if row['variant']==variant and row['ground_truth']=='SPOOF' and row['ever_accepted_live']
            and not old[row['trial_id']]['ever_accepted_live']]
        variants[variant]['decision'] = ('REJECT_OFFLINE_PROBE: unresolved-negative acceptance is prohibited'
            if variant=='confirm_probe' else 'DIAGNOSTIC_CANDIDATE_NOT_DEPLOYED' if variant=='confirm_guarded' else
            'ABLATION_CONTROL_NOT_DEPLOYED' if variant=='latch_off_control' else 'RECORDED_POLICY_REFERENCE')
    if input_hashes(directory)!=before:
        raise ValueError('Original run changed during offline experiment')
    return dict(run_id=config['run_id'], parameters=asdict(parameters),
        original_recorded_metrics=compute_metrics(trials), variants=variants, input_sha256=before,
        clock_scope='Recorded post-inference clock and actual finish' if stored else 'Legacy acquisition and last-observation finish proxy',
        source_fingerprint_sha256=config['fingerprint_sha256'],
        source_commit=config['fingerprint'].get('commit'),
        new_camera_trials=0, new_model_inferences=0), details, prefixes


def load_exploratory(path):
    """Use complete numeric face_frame history; do not extract only good scores."""
    path=Path(path)
    rows=[]
    with path.open() as stream:
        for line in stream:
            event=json.loads(line)
            if event.get('event')!='face_frame':
                continue
            timestamp=event['timestamp_ms']
            count=event['detected_faces']
            tracks=[track for track in event.get('tracks',[]) if track['last_seen_ms']==timestamp
                    and track['tracking_status']!='OCCLUDED']
            current=tracks[0] if count==1 and len(tracks)==1 else None
            key=(current['track_id'],current['continuity_epoch']) if current else None
            matching=[item for item in event.get('liveness',[]) if key and
                      (item['track_id'],item['continuity_epoch'])==key]
            item=matching[0] if len(matching)==1 else None
            score=item.get('live_score') if item else None
            if score is not None:
                if current['quality_status']!='GOOD' or current['tracking_status']!='ACTIVE':
                    raise ValueError('Exploratory score lacks current GOOD ACTIVE track')
                label={'LIVE':'LIVE','SPOOF':'SPOOF','UNCERTAIN':'UNKNOWN'}[item['passive_status']]
            else:
                label='NO_FACE' if count==0 else 'UNKNOWN'
            rows.append(dict(frame_idx=len(rows), timestamp_ms=timestamp, face_count=count,
                pad_score=score, pad_label=label, reason=item['reason'] if item else label,
                _exploratory_track_key=key))
    if not rows:
        raise ValueError('No numeric exploratory frame history')
    return rows


def analyze_exploratory(path, parameters):
    checksum=file_hash(path)
    companion=Path(path).with_suffix('.json')
    declared=json.loads(companion.read_text())
    if declared.get('test_case')!='replay_video' or declared.get('session_id')!=Path(path).stem:
        raise ValueError('Exploratory replay requires its matching recorded operator replay_video label')
    companion_checksum=file_hash(companion)
    frames=load_exploratory(path)
    trial=dict(run_id=Path(path).stem, trial_id='EXPLORATORY_REPLAY_NOT_OFFICIAL',ground_truth='SPOOF',
               attack_type='REPLAY_VIDEO',final_decision='NOT_RECORDED_PASSIVE_TRIAL',ever_accepted_live=None)
    # The source label is a prior operator declaration, not newly inferred GT.
    variants={}
    histories=[]
    for variant in VARIANTS:
        _,detail,history=replay(variant,parameters,dict(live_threshold=.9,spoof_threshold=.2),
                                trial,frames,finish_ms=frames[-1]['timestamp_ms'])
        variants[variant]=detail
        histories.extend(history)
    if file_hash(path)!=checksum or file_hash(companion)!=companion_checksum:
        raise ValueError('Exploratory source changed during replay')
    return dict(session_id=trial['run_id'], source_sha256=checksum,companion_sha256=companion_checksum,
                operator_test_case=declared['test_case'],frames=len(frames),
                raw_labels=dict(Counter(row['pad_label'] for row in frames)), variants=variants,
                scope='Prior operator-labelled replay, complete logged passive observations, arrival-clock proxy; '
                      'identity-gated source and no independent PLAY proof; not original active challenge or official trial metric'),histories


def write_comparison(directories, output, *, exploratory=None):
    inputs=[Path(path).resolve() for path in directories]
    output=Path(output).resolve()
    if output.exists() or any(output==path or output.is_relative_to(path) or path.is_relative_to(output) for path in inputs):
        raise ValueError('Output must be a new directory separate from every source run')
    runs,details,prefixes=[],[],[]
    for path in inputs:
        run,local_details,local_prefixes=analyze_run(path)
        runs.append(run);details.extend(local_details);prefixes.extend(local_prefixes)
    record=dict(schema_version=1,status='OFFLINE_DIAGNOSIS_ONLY',generated_at=datetime.now(timezone.utc).isoformat(),
        runs=runs,provenance={'confirmation_source_sha256':file_hash(Path(__file__).resolve().parents[1]/'src/vision/confirmed_temporal.py'),
                             'legacy_source_sha256':file_hash(Path(__file__).resolve().parents[1]/'src/vision/temporal_decision.py'),
                             'analysis_source_sha256':file_hash(__file__)},
        deployment='No new policy is selectable by the live runner. Probe is rejected, safe policy does not resolve model conflict.',
        latency='Time from first valid observed face to causal decision; blocked trials are censored/None. '
                'A faster forbidden acceptance is not a latency improvement; compute microbenchmark excludes model/UI/I/O.',
        data_integrity='Every source trial/label/UNKNOWN/ERROR retained; derived counterfactual outputs only; no original CSV writes.')
    if exploratory is not None:
        extra,history=analyze_exploratory(exploratory,TemporalConfig(keep_scored_gray=True,final_negative_latch=True))
        record['exploratory']=extra;prefixes.extend(history)
    output.mkdir(parents=True,mode=0o700)
    write_json(output/'comparison.json',record,exclusive=True)
    if details:
        append_csv(output/'trial_comparison.csv',tuple(details[0]),details)
    if prefixes:
        append_csv(output/'prefix_comparison.csv',tuple(prefixes[0]),prefixes)
    return record


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',action='append',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--exploratory-log',type=Path)
    args=parser.parse_args(argv)
    record=write_comparison(args.run_dir,args.output,exploratory=args.exploratory_log)
    print('Offline comparison saved; probe rejected; no camera, model, original CSV or live profile changed.')
    for run in record['runs']:
        print(run['run_id'], {name:value['all_attempts']['counts']['final_decisions'] for name,value in run['variants'].items()})
    return 0


if __name__=='__main__':
    raise SystemExit(main())
