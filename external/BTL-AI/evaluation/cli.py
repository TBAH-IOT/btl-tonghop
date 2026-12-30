"""Separate evaluation entry point; existing preview/benchmark commands are unchanged."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from src.config import DEFAULT_LIVENESS_CONFIG, load_config
from evaluation.pad_metrics import load_trials
from evaluation.pad_protocol import (GROUPS, check_run, choose_trial, freeze_pilot, plan_run,
                                     read_json, run_lock, save_trial, validate_run_trials, write_json)
from evaluation.pad_runner import run_trial


def parser():
    result = argparse.ArgumentParser(description="Đánh giá passive Face PAD độc lập danh tính (TEST.md)")
    commands = result.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan", help="Tạo kế hoạch; không mở webcam")
    plan.add_argument("--output", type=Path, required=True)
    plan.add_argument("--phase", choices=("pilot", "test"), default="pilot")
    plan.add_argument("--seconds", type=float, default=8)
    plan.add_argument("--config", type=Path, default=DEFAULT_LIVENESS_CONFIG)
    plan.add_argument("--validation", type=Path)
    plan.add_argument("--optimization", type=Path, help="YAML riêng cho validation candidate; không đổi liveness.yaml")
    plan.add_argument("--profile", help="Chọn tường minh một profile trong --optimization")
    plan.add_argument("--conditions", type=Path, help="JSON list: lighting/distance_cm/angle_deg")
    team = commands.add_parser('plan-team',help='50 solo trials: operator LIVE + four identities shown on phone')
    team.add_argument('--output',type=Path,required=True)
    team.add_argument('--config',type=Path,default=DEFAULT_LIVENESS_CONFIG)
    team.add_argument('--assets',type=Path,required=True)
    team.add_argument('--root',type=Path,required=True)
    team.add_argument('--operator-id',required=True)
    team.add_argument('--operator-session',required=True)
    team.add_argument('--camera-id',required=True)
    team.add_argument('--display-id',required=True)
    team.add_argument('--seconds',type=float,default=8)
    team.add_argument('--profile',default='temporal_negative_latch')
    team.add_argument('--phase',choices=('pilot','test'),default='pilot')
    team.add_argument('--validation',type=Path)
    for _, _, attack in GROUPS:
        plan.add_argument(f'--{attack.lower().replace("_", "-")}-source',
                          help="ID nguồn do người thử đặt; dùng nguồn mới cho test")
    trial = commands.add_parser("trial", help="Đếm ngược và đo một lượt; tự chọn lượt tiếp theo")
    trial.add_argument("--run-dir", type=Path, required=True)
    trial.add_argument("--countdown", type=int, default=8)
    group = trial.add_mutually_exclusive_group()
    group.add_argument("--trial-id")
    group.add_argument("--repeat-of", help="Lượt thử lại mới; luôn giữ lượt gốc")
    trial.add_argument("--notes", default="")
    freeze = commands.add_parser("freeze", help="Ghi xác nhận validation sau 20 lượt pilot")
    freeze.add_argument("--run-dir", type=Path, required=True)
    freeze.add_argument("--note", required=True, help="Nhận xét đã kiểm tra nhãn, log và decision policy")
    report = commands.add_parser("report", help="Tính lại từ CSV; không mở camera")
    report.add_argument("--run-dir", type=Path, required=True)
    report.add_argument("--no-plots", action="store_true")
    recover = commands.add_parser("recover", help="Giữ lượt bị ngắt process thành ERROR; không mở camera")
    recover.add_argument("--run-dir", type=Path, required=True)
    ablate = commands.add_parser("ablate", help="Replay causal trên CSV pilot; không mở camera hoặc sửa run gốc")
    ablate.add_argument("--run-dir", type=Path, required=True)
    ablate.add_argument("--output", type=Path, required=True)
    return result


def recover_pending(directory):
    pending = Path(directory) / "pending_trial.json"
    data = read_json(pending)
    trials = load_trials(Path(directory) / "trials.csv")
    if any(row["trial_id"] == data["spec"]["trial_id"] for row in trials):
        pending.unlink()
        return
    spec = data["spec"]
    row = {key: spec.get(key, "") for key in (
        "run_id", "trial_id", "person_id", "ground_truth", "attack_type", "lighting",
        "distance_cm", "angle_deg", "display_device", "source_id", "phase", "repeat_of")}
    frames = data.get("frames", [])
    config, _ = check_run(directory, check_fingerprint=False)
    optimization = config.get('optimization')
    temporal = optimization is not None and optimization['settings']['decision_policy'] == 'temporal_v2'
    if temporal:
        sticky_values = [frame.get('ever_accepted_live') for frame in frames]
        if any(type(value) is not bool for value in sticky_values):
            raise ValueError("Temporal recovery requires durable boolean acceptance history")
        sticky = any(sticky_values)
    else:
        sticky = any(frame['pad_label'] == 'LIVE' for frame in frames)
    layers=dict(ever_passive_live=any(frame['pad_label']=='LIVE' for frame in frames),
                ever_temporal_live=sticky if temporal else None,ever_authorized=None,
                ever_command_emitted=None,authorized_status='NOT_MEASURED',command_status='NOT_MEASURED')
    metadata = (json.dumps({'optimization_profile': optimization['profile'],
                            'acceptance_layers': layers,
                            'decision_finish_timestamp_ms': None,
                            'recovery': 'PROCESS_INTERRUPTED; final clock/metadata unavailable'})
                if optimization else json.dumps({'acceptance_layers':layers}))
    # Numeric journal snapshots retain a transient classifier LIVE even on a hard kill.
    row.update(start_time=data["started_at"], end_time=datetime.now(timezone.utc).isoformat(),
               final_decision="ERROR", ever_accepted_live=sticky,
               valid_processed=False, decision_latency_ms=None, avg_fps=None,
               notes="INTERRUPTED: recovered pending attempt; elapsed/FPS unknown; " + spec.get("notes", ""),
               frames_processed=len(frames), measured_seconds=None, camera_metadata_json=metadata)
    save_trial(directory, data.get("result", row), frames)
    pending.unlink()


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == 'plan-team':
            from evaluation.team_protocol import plan_team
            run_id=plan_team(args.output,args.config,args.assets,args.root,
                operator_id=args.operator_id,operator_session=args.operator_session,
                camera_id=args.camera_id,display_id=args.display_id,seconds=args.seconds,
                profile=args.profile,phase=args.phase,validation=args.validation)
            print(f'Kế hoạch {run_id}: 50 lượt; PRINT NOT_TESTED; chưa mở camera.');return 0
        if args.command == "plan":
            sources = {attack: getattr(args, attack.lower() + "_source") or f"P01_{attack}_{args.phase}"
                       for _, _, attack in GROUPS}
            run_id = plan_run(args.output, args.config, phase=args.phase, seconds=args.seconds,
                              validation=args.validation,
                              conditions=read_json(args.conditions) if args.conditions else None,
                              sources=sources, optimization=args.optimization, profile=args.profile)
            print(f"Kế hoạch {run_id}: {args.output}/manifest.json")
            print("Chưa chạy webcam. Đọc lịch ánh sáng/khoảng cách/góc và chuẩn bị đúng nguồn P01 trước mỗi lượt.")
            print("LIVE/PAD ở đây chỉ là bộ phân loại thụ động; không đo quyền điều khiển hoặc active challenge.")
        elif args.command == "freeze":
            freeze_pilot(args.run_dir, args.note)
            print(f"Đã ghi validation review: {args.run_dir}/freeze.json; chưa có kết quả test chính thức.")
        elif args.command == "report":
            from evaluation.pad_report import report_run
            report_run(args.run_dir, plots=not args.no_plots)
            print(f"Báo cáo tính lại từ CSV: {args.run_dir}/REPORT.md")
        elif args.command == "recover":
            with run_lock(args.run_dir):
                recover_pending(args.run_dir)
            print("Đã giữ lại lượt bị gián đoạn; dùng --repeat-of để thử lại với ID mới.")
        elif args.command == 'ablate':
            from evaluation.pad_ablation import write_ablation
            write_ablation(args.run_dir, args.output)
            print(f"So sánh offline: {args.output}/REPORT.md; không thay đổi pilot gốc.")
        else:
            with run_lock(args.run_dir):
                config, manifest = check_run(args.run_dir)
                if (args.run_dir / "freeze.json").exists():
                    raise ValueError("Pilot đã chốt; tạo run mới thay vì thêm/sửa dữ liệu validation")
                if (args.run_dir / "pending_trial.json").exists():
                    raise ValueError("Có lượt bị gián đoạn: chạy recover trước để giữ bằng chứng lỗi")
                trials = validate_run_trials(config, manifest, load_trials(args.run_dir / "trials.csv"))
                spec = choose_trial(config, manifest, trials, args.trial_id, args.repeat_of)
                spec["notes"] = args.notes
                print(json.dumps(spec, ensure_ascii=False, indent=2), flush=True)
                journal = {"spec": spec, "started_at": datetime.now(timezone.utc).isoformat(), "frames": []}
                pending = args.run_dir / "pending_trial.json"
                write_json(pending, journal, exclusive=True)

                def record_frame(row):
                    journal["frames"].append(row)
                    # Write a fresh file then rename so interruption cannot erase the
                    # last durable sticky LIVE flag. No image data enters this journal.
                    temporary = args.run_dir / "pending_trial.tmp"
                    write_json(temporary, journal)
                    temporary.replace(pending)

                trial, frames = run_trial(load_config(config["fingerprint"]["config_path"]), spec,
                                          countdown_seconds=args.countdown, on_frame=record_frame,
                                          optimization=(config['optimization']['settings']
                                                        if config.get('optimization') else None))
                journal.update(result=trial, frames=frames)
                temporary = args.run_dir / "pending_trial.tmp"
                write_json(temporary, journal)
                temporary.replace(pending)
                save_trial(args.run_dir, trial, frames)
                pending.unlink()
                print(json.dumps(trial, ensure_ascii=False, indent=2), flush=True)
                print("Đã lưu trials.csv và frame_predictions.csv; không lưu ảnh/video.")
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"Không thể đánh giá: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
