"""Dedicated diagnostic CLI; audit data is never an official accuracy test."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from evaluation.pad_crop_capture import CropCapture, delete_capture, inspect_capture
from evaluation.pad_distance_audit import (check_distance, plan_distance,
                                           report_distance, save_distance_trial)
from evaluation.pad_metrics import load_trials
from evaluation.pad_protocol import (choose_trial, read_json, run_lock,
                                     validate_run_trials, write_json)
from evaluation.pad_runner import run_trial
from evaluation.pad_score_audit import write_score_audit
from src.config import DEFAULT_LIVENESS_CONFIG, ROOT, load_config
from src.vision.passive_pad import PassivePAD


def parser():
    result=argparse.ArgumentParser(description='PAD Score & Crop Audit; chẩn đoán riêng, không đánh giá accuracy chính thức')
    commands=result.add_subparsers(dest='command',required=True)
    correlate=commands.add_parser('correlate',help='Đồ thị/correlation từ CSV; không mở camera')
    correlate.add_argument('--run-dir',type=Path,required=True)
    correlate.add_argument('--trial-id',required=True)
    correlate.add_argument('--output',type=Path,required=True)
    plan=commands.add_parser('plan-distance',help='Lập phiên bản dữ liệu khoảng cách 60/80/100 cm')
    plan.add_argument('--output',type=Path,required=True)
    plan.add_argument('--repeats',type=int,default=3)
    plan.add_argument('--seconds',type=float,default=8)
    trial=commands.add_parser('trial',help='Chạy một lượt audit theo manifest; mặc định không lưu ảnh')
    trial.add_argument('--run-dir',type=Path,required=True)
    trial.add_argument('--countdown',type=int,default=8)
    choice=trial.add_mutually_exclusive_group()
    choice.add_argument('--trial-id')
    choice.add_argument('--repeat-of')
    trial.add_argument('--notes',default='')
    trial.add_argument('--save-input-crops',action='store_true',
        help='TÔI CHO PHÉP lưu cục bộ tối đa20 crop model80×80 cho riêng lượt này; không lưu full frame')
    for name in ('report','recover'):
        command=commands.add_parser(name,help='Chỉ xử lý metadata cục bộ; không mở camera')
        command.add_argument('--run-dir',type=Path,required=True)
    delete=commands.add_parser('delete-crops',help='Xóa PNG thuộc capture đã chọn, giữ CSV và dấu vết xóa')
    delete.add_argument('--run-dir',type=Path,required=True)
    delete.add_argument('--capture-id',required=True)
    return result


def _journal(path,data):
    temporary=path.with_suffix('.tmp')
    write_json(temporary,data)
    temporary.replace(path)


def recover_audit(directory):
    directory=Path(directory)
    config,manifest=check_distance(directory,runtime=False)
    pending=directory/'pending_trial.json'
    data=read_json(pending)
    spec=data['spec']
    trials=validate_run_trials(config,manifest,load_trials(directory/'trials.csv'))
    if any(row['trial_id']==spec['trial_id'] for row in trials):
        pending.unlink()
        return
    frames=data.get('frames',[])
    values=[row.get('ever_accepted_live') for row in frames]
    temporal=config['optimization']['settings']['decision_policy']=='temporal_v2'
    if temporal and any(type(value) is not bool for value in values):
        raise ValueError('Temporal recovery requires durable boolean acceptance history')
    if 'result' in data:
        trial=data['result']
    else:
        metadata={'optimization_profile':config['optimization']['profile'],
                  'decision_finish_timestamp_ms':None,
                  'recovery':'PROCESS_INTERRUPTED; elapsed and final clock unavailable'}
        capture=data.get('capture')
        if capture:
            metadata['score_crop_capture']=inspect_capture(directory,capture['capture_id'],run_id=config['run_id'])
        trial={key:spec.get(key,'') for key in ('run_id','trial_id','person_id','ground_truth','attack_type',
            'lighting','distance_cm','angle_deg','display_device','source_id','repeat_of','phase')}
        trial.update(start_time=data['started_at'],end_time=datetime.now(timezone.utc).isoformat(),
            final_decision='ERROR',ever_accepted_live=any(values) if temporal else any(row['pad_label']=='LIVE' for row in frames),
            valid_processed=False,decision_latency_ms=None,avg_fps=None,frames_processed=len(frames),
            measured_seconds=None,camera_metadata_json=json.dumps(metadata,allow_nan=False),
            notes='INTERRUPTED: recovered audit; retain original failure; '+spec.get('notes',''))
    save_distance_trial(directory,trial,frames)
    pending.unlink()


def execute_trial(args):
    directory=args.run_dir
    with run_lock(directory):
        config,manifest=check_distance(directory,runtime=True)
        pending=directory/'pending_trial.json'
        if pending.exists():
            raise ValueError('Có lượt bị ngắt; chạy recover trước, không xóa pending hoặc kết quả cũ')
        trials=validate_run_trials(config,manifest,load_trials(directory/'trials.csv'))
        spec=choose_trial(config,manifest,trials,args.trial_id,args.repeat_of)
        spec['notes']=args.notes
        print(json.dumps(spec,ensure_ascii=False,indent=2),flush=True)
        print('AUDIT ONLY. Chỉ đổi khoảng cách; giữ góc/ánh sáng/thiết bị như manifest. Không phải accuracy chính thức.',flush=True)
        journal={'spec':spec,'started_at':datetime.now(timezone.utc).isoformat(),'frames':[]}
        write_json(pending,journal,exclusive=True)
        capture=None
        try:
            if args.save_input_crops:
                capture=CropCapture(directory,run_id=config['run_id'],trial_id=spec['trial_id'],consent=True)
                journal['capture']=capture.info()
                _journal(pending,journal)

            def on_frame(row):
                # Persist classifier/temporal acceptance first. A subsequent
                # image error must not erase a real earlier LIVE prefix.
                journal['frames'].append(row)
                _journal(pending,journal)
                if capture is not None and capture.consider(row):
                    journal['capture']=capture.info()
                    _journal(pending,journal)

            keywords=dict(countdown_seconds=args.countdown,on_frame=on_frame,
                          optimization=config['optimization']['settings'])
            if capture is not None:
                keywords.update(pad_factory=lambda cfg:capture.attach(PassivePAD(cfg)),audit_capture=capture)
            trial,frames=run_trial(load_config(config['fingerprint']['config_path']),spec,**keywords)
            journal.update(result=trial,frames=frames)
            _journal(pending,journal)
            save_distance_trial(directory,trial,frames)
            pending.unlink()
            print(json.dumps(trial,ensure_ascii=False,indent=2),flush=True)
            print('Đã lưu CSV audit; '+('crop chỉ lưu cục bộ theo consent của lượt này.' if capture else 'không lưu ảnh/video.'))
        finally:
            if capture is not None:
                capture.close()


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        if args.command=='correlate':
            result=write_score_audit(args.run_dir,args.trial_id,args.output)
            print(f"Đã audit {result['frame_count']} frame: {args.output}; correlation không chứng minh nguyên nhân.")
        elif args.command=='plan-distance':
            run_id=plan_distance(args.output,DEFAULT_LIVENESS_CONFIG,ROOT/'config/pad_optimization.yaml',
                                  repeats=args.repeats,seconds=args.seconds)
            print(f'Kế hoạch {run_id}: {args.output}/manifest.json; chưa mở camera và chưa đồng ý lưu crop.')
        elif args.command=='trial':
            execute_trial(args)
        elif args.command=='report':
            result=report_distance(args.run_dir)
            print(f"Báo cáo audit {result['status']}: {args.run_dir}/DISTANCE_REPORT.md; không phải accuracy chính thức.")
        elif args.command=='recover':
            with run_lock(args.run_dir):
                recover_audit(args.run_dir)
            print('Đã giữ lượt gián đoạn thành ERROR; dùng --repeat-of để thử lại.')
        elif args.command=='delete-crops':
            with run_lock(args.run_dir):
                config,_=check_distance(args.run_dir,runtime=False)
                result=delete_capture(args.run_dir,args.capture_id,run_id=config['run_id'])
            print(json.dumps(result,ensure_ascii=False,indent=2))
            print('Đã unlink PNG cục bộ; CSV/metadata vẫn giữ. Không cam kết xóa vật lý SSD hoặc bản sao lưu.')
        return 0
    except (ValueError,OSError,KeyError,TypeError) as exc:
        print(f'Không thể chạy PAD audit: {exc}',file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
