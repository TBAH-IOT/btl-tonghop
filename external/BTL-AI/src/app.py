"""Webcam, identity, liveness and per-track eligibility; no motor commands."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import os
from uuid import uuid4
from dataclasses import replace

from src.config import DEFAULT_CONFIG, DEFAULT_FACE_CONFIG, DEFAULT_MEMBER_CONFIG, DEFAULT_LIVENESS_CONFIG, DEFAULT_AUTH_CONFIG, ConfigError, load_config
from src.diagnostics import environment_report
from src.event_log import EventLog, write_json


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="BTL AI — webcam và phát hiện nhiều khuôn mặt")
    parser.add_argument("mode", choices=("preview", "benchmark", "doctor", "faces", "members", "liveness", "auth"), nargs="?", default="preview")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--gallery", type=Path, help="Chọn gallery version đã review cho members/liveness/auth")
    parser.add_argument("--temporal-profile", help="Candidate realtime riêng track; chọn profile trong config/pad_optimization.yaml")
    parser.add_argument('--crowd-labels', action='store_true', help='TRUE/FALSE/SPOOF per face; requires auth and an explicit temporal profile')
    parser.add_argument('--automatic-crowd-labels', action='store_true',
                        help='Automatic member+passive PAD display, no head turns and no control authority; requires --crowd-labels')
    parser.add_argument('--isolate-confirmed-spoof', action='store_true',
                        help='Experimental: isolate only current sustained SPOOF from duplicate member claims; requires --crowd-labels')
    parser.add_argument('--rtsp-env',help='Tên biến môi trường chứa RTSP URI; URI không ghi vào log')
    parser.add_argument('--latest-frame',action='store_true',help='Adapter capture một slot, báo lỗi khi timeout/stale')
    parser.add_argument('--webcam-format', choices=('MJPG', 'YUYV'),
                        help='Định dạng native của webcam; không đổi ảnh đầu vào BGR của model')
    parser.add_argument("--seconds", type=float, help="Thời gian chạy > 0; mặc định từ YAML")
    parser.add_argument("--headless", action="store_true", help="Chạy faces/members/liveness/auth không mở cửa sổ")
    parser.add_argument("--case", dest="test_case", default="unspecified",
                        choices=("unspecified", "live", "phone_photo", "printed_photo", "screen_photo", "replay_video"),
                        help="Nhãn do người thử cung cấp cho phiên liveness/auth, không phải kết luận model")
    parser.add_argument("--capture-private", action="store_true",
                        help="Chủ động lưu tối đa 60 frame gốc có PAD score vào logs/private để đối chiếu offline")
    args = parser.parse_args(argv)
    if args.capture_private and (args.mode != "liveness" or args.test_case == "unspecified"):
        print("Lỗi: --capture-private cần chế độ liveness và nhãn --case rõ ràng", file=sys.stderr)
        return 2
    if args.mode == "doctor":
        print(json.dumps(environment_report(), ensure_ascii=False, indent=2))
        return 0
    try:
        defaults = {"faces": DEFAULT_FACE_CONFIG, "members": DEFAULT_MEMBER_CONFIG, "liveness": DEFAULT_LIVENESS_CONFIG, "auth": DEFAULT_AUTH_CONFIG}
        config_path = args.config or defaults.get(args.mode, DEFAULT_CONFIG)
        config = load_config(config_path)
        if args.gallery:
            if config.recognition is None or not args.gallery.is_file():
                raise ConfigError('--gallery cần file NPZ đã publish và chế độ có recognition')
            config = replace(config, recognition=replace(config.recognition, database_path=args.gallery.resolve()))
        expected_stage = {"faces": 1, "members": 2, "liveness": 3, "auth": 4}.get(args.mode, 0)
        if config.stage != expected_stage:
            raise ConfigError(f"Chế độ {args.mode} cần config stage: {expected_stage}")
        if args.headless and args.mode not in ("faces", "members", "liveness", "auth"):
            raise ConfigError("--headless dùng với faces/members/liveness/auth; benchmark đã không mở cửa sổ")
        if args.test_case != "unspecified" and args.mode not in ("liveness", "auth"):
            raise ConfigError("--case chỉ dùng trong chế độ liveness/auth")
        if args.crowd_labels and (args.mode != 'auth' or not args.temporal_profile):
            raise ConfigError('--crowd-labels cần auth và --temporal-profile')
        if args.automatic_crowd_labels and not args.crowd_labels:
            raise ConfigError('--automatic-crowd-labels cần --crowd-labels và temporal profile; chỉ hiển thị, không cấp quyền')
        if args.isolate_confirmed_spoof and not args.crowd_labels:
            raise ConfigError('--isolate-confirmed-spoof cần --crowd-labels, auth và temporal profile')
        if args.webcam_format and args.rtsp_env:
            raise ConfigError('--webcam-format chỉ áp dụng webcam, không áp dụng RTSP')
        if args.crowd_labels and not config.recognition.database_path.is_file():
            raise ConfigError('Gallery đã review chưa tồn tại; không chạy crowd với gallery trống')
        if args.crowd_labels:
            from src.vision.face_recognizer import load_gallery
            if not load_gallery(config.recognition.database_path, config.recognition.model_sha256,
                                config.recognition.allowed_member_ids, config.recognition.max_templates_per_member):
                raise ConfigError('Crowd cần gallery đã review có ít nhất một thành viên')
        from src.session import run_capture
        pipeline_factory = None
        source_factory = None
        if args.rtsp_env or args.latest_frame or args.webcam_format:
            def source_factory(**camera):
                if args.rtsp_env:
                    from src.camera.rtsp import RTSPSource
                    uri=os.environ.get(args.rtsp_env)
                    if not uri:raise ConfigError('Biến môi trường RTSP trống hoặc không tồn tại')
                    source=RTSPSource(uri,width=camera['width'],height=camera['height'],fps=camera['fps'])
                else:
                    from src.camera.webcam import WebcamSource
                    source=WebcamSource(**camera, **({'pixel_format': args.webcam_format} if args.webcam_format else {}))
                if args.latest_frame:
                    from src.camera.latest import LatestFrameSource
                    source=LatestFrameSource(source)
                return source
        if args.temporal_profile:
            if config.stage < 3:
                raise ConfigError('--temporal-profile cần liveness/auth')
            from evaluation.pad_settings import load_optimization
            from src.config import ROOT
            from src.vision.pipeline import FacePipeline
            record = load_optimization(ROOT/'config/pad_optimization.yaml',args.temporal_profile)
            pipeline_factory = lambda cfg: FacePipeline(cfg,optimization=record,
                                                       active_challenge=not args.automatic_crowd_labels)

        session_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:8]
        log_path = config.log_directory / f"{session_id}.jsonl"
        summary_path = config.log_directory / f"{session_id}.json"
        capture_directory = config.log_directory / f"{session_id}-frames" if args.capture_private else None
        with EventLog(log_path, stage=config.stage) as log:
            result = run_capture(config, args.seconds if args.seconds is not None else config.duration_seconds,
                                 args.mode == "preview" or (args.mode in ("faces", "members", "liveness", "auth") and not args.headless),
                                 log, test_case=args.test_case, capture_directory=capture_directory,
                                 **({'pipeline_factory':pipeline_factory} if pipeline_factory is not None else {}),
                                 **({'crowd_labels':True} if args.crowd_labels else {}),
                                 **({'isolate_confirmed_spoof':True} if args.isolate_confirmed_spoof else {}),
                                 **({'automatic_crowd_labels':True} if args.automatic_crowd_labels else {}),
                                 **({'source_factory':source_factory} if source_factory is not None else {}))
        result["environment"] = environment_report()
        result["environment"]["camera_access"] = "OPENED" if result["camera"] is not None else "NOT_OPENED"
        result["session_id"] = session_id
        result["config_path"] = str(config_path.resolve())
        result["event_log_path"] = str(log_path)
        write_json(summary_path, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"Báo cáo: {summary_path}")
        return 0 if result["status"] in ("completed", "stopped_by_user") else (130 if result["status"] == "interrupted" else 1)
    except (ConfigError, ValueError, RuntimeError, OSError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
