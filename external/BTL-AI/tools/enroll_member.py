"""python -m tools.enroll_member: local, explicit single-member enrollment."""

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time
from uuid import uuid4

import numpy as np

from src.camera.webcam import WebcamSource
from src.config import DEFAULT_MEMBER_CONFIG, ConfigError, load_config
from src.core.types import FaceAnalysis, FaceTrack
from src.event_log import EventLog
from src.ui.overlay import OverlayUI
from src.vision.enrollment import EnrollmentCollector
from src.vision.face_detector import FaceDetector, VisionError
from src.vision.face_recognizer import SFaceEncoder, load_gallery, save_gallery


def collect_samples(config, encoder, detector, seconds: float, log, *,
                    source_factory=None, ui_factory=None, clock=None) -> EnrollmentCollector:
    """Collect a complete session or raise, closing camera/UI before returning.

    No gallery is written here. Native camera calls can outlast the requested
    duration; a sample finishing after the deadline is not committed to disk.
    Cleanup failures prevent saving and do not replace an earlier failure reason.
    """
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Enrollment duration must be finite and positive")
    source_factory = source_factory or WebcamSource
    ui_factory = ui_factory or OverlayUI
    clock = clock or time.perf_counter
    collector = EnrollmentCollector(config.enrollment, encoder)
    source = ui = None
    failure = None
    cleanup_errors = []
    try:
        source = source_factory(**asdict(config.camera))
        source.open()
        log.write("enrollment_camera_opened", camera=source.info())
        ui = ui_factory(config.window_title, config.mirror)
        for _ in range(config.warmup_frames):
            source.read()
        started = clock()
        frames = 0
        while not collector.complete:
            if clock() - started >= seconds:
                raise VisionError("Enrollment timed out; incomplete samples were not saved")
            frame = source.read()
            detections = detector.detect(frame.image)
            if clock() - started >= seconds:
                raise VisionError("Enrollment timed out; samples were not saved")
            accepted = collector.consider(frame.image, detections, frame.timestamp_ms)
            if accepted:
                log.write("enrollment_sample_accepted", frame_id=frame.frame_id,
                          samples=len(collector.samples), pose_counts=dict(collector.pose_counts))
            tracks = ()
            if len(detections) == 1:
                face = detections[0]
                tracks = (FaceTrack(1, face.bbox, face.confidence, face.quality_status,
                                    face.quality_reasons, frame.timestamp_ms),)
            analysis = FaceAnalysis(tuple(detections), tracks, stage=2,
                                    enrollment_message=collector.message)
            frames += 1
            elapsed = clock() - started
            if not ui.show(frame, frames / elapsed if elapsed > 0 else 0, analysis):
                raise VisionError("Enrollment cancelled by user; samples were not saved")
            if clock() - started >= seconds:
                raise VisionError("Enrollment timed out; samples were not saved")
    except BaseException as exc:
        failure = exc
    finally:
        for name, resource in (("UI", ui), ("camera", source)):
            if resource is not None:
                try:
                    resource.close()
                except Exception as exc:
                    cleanup_errors.append(f"{name}: {type(exc).__name__}: {exc}")
    if failure is not None:
        if cleanup_errors:
            failure.add_note("Cleanup also failed: " + "; ".join(cleanup_errors))
        raise failure
    if cleanup_errors:
        raise VisionError("Enrollment cleanup failed; gallery was not saved: " + "; ".join(cleanup_errors))
    return collector


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Đăng ký template cục bộ; chỉ người được chỉ định đứng một mình")
    parser.add_argument("--config", type=Path, default=DEFAULT_MEMBER_CONFIG)
    parser.add_argument("--member", default="member_001")
    parser.add_argument("--seconds", type=float, help="Thời gian thu mẫu tối đa; mặc định từ YAML")
    parser.add_argument("--replace", action="store_true", help="Thay dữ liệu của member đã đăng ký")
    args = parser.parse_args(argv)
    log = None
    saved = False
    exit_code = 1
    try:
        config = load_config(args.config)
        if config.stage != 2 or config.recognition is None or config.enrollment is None or config.face_detector is None:
            raise ConfigError("Enrollment cần cấu hình stage: 2 đầy đủ")
        recognition = config.recognition
        if args.member not in recognition.allowed_member_ids:
            raise ConfigError(f"Không được đăng ký ID ngoài danh sách thành viên: {args.member}")
        seconds = args.seconds if args.seconds is not None else config.enrollment.timeout_seconds
        if not math.isfinite(seconds) or seconds <= 0:
            raise ConfigError("--seconds phải hữu hạn và > 0")
        if config.enrollment.samples_per_pose * 3 > recognition.max_templates_per_member:
            raise ConfigError("Số mẫu ba tư thế vượt max_templates_per_member")
        database_path = recognition.database_path
        gallery_existed = database_path.exists()
        gallery = load_gallery(database_path, recognition.model_sha256,
                               recognition.allowed_member_ids, recognition.max_templates_per_member)
        if args.member in gallery and not args.replace:
            raise ConfigError(f"{args.member} đã có template; chỉ thay khi chạy lại với --replace")
        session_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-enroll-" + uuid4().hex[:8]
        log_path = config.log_directory / f"{session_id}.jsonl"
        log = EventLog(log_path, stage=2)
        log.write("enrollment_start", member_id=args.member, replace=args.replace,
                  config_path=str(args.config.resolve()), model_sha256=recognition.model_sha256,
                  enrollment_config=asdict(config.enrollment), liveness_status="NOT_IMPLEMENTED")
        print(f"Chỉ {args.member} đứng trước webcam. Không đổi người trong phiên thu mẫu.")
        print("Thu đủ ba tư thế; Q/ESC để hủy. Bước này chưa xác minh người thật và không cấp quyền điều khiển.")
        encoder = SFaceEncoder(recognition)
        detector = FaceDetector(config.face_detector)
        collector = collect_samples(config, encoder, detector, seconds, log)
        if not collector.complete or len(collector.samples) != config.enrollment.samples_per_pose * 3:
            raise VisionError("Enrollment is incomplete; gallery was not saved")
        templates = dict(gallery)
        templates[args.member] = np.stack(collector.samples)
        log.write("enrollment_ready_to_save", member_id=args.member, samples=len(collector.samples),
                  pose_counts=dict(collector.pose_counts))
        save_gallery(database_path, templates, recognition.model_sha256,
                     recognition.allowed_member_ids, recognition.max_templates_per_member,
                     overwrite=gallery_existed)
        saved = True
        log.write("enrollment_saved", member_id=args.member, samples=len(collector.samples),
                  pose_counts=dict(collector.pose_counts), database_path=str(database_path))
        print(json.dumps({"status": "saved", "member_id": args.member, "samples": len(collector.samples),
                          "pose_counts": collector.pose_counts, "database_path": str(database_path),
                          "event_log_path": str(log_path), "auth_status": "LOCKED", "decision": "DENY",
                          "liveness_status": "NOT_IMPLEMENTED"}, ensure_ascii=False, indent=2))
        exit_code = 0
    except (KeyboardInterrupt, Exception) as exc:
        reason = f"{type(exc).__name__}: {exc}"
        notes = getattr(exc, "__notes__", ())
        if notes:
            reason += "; " + "; ".join(notes)
        if log is not None:
            try:
                log.write("enrollment_error", reason=reason, templates_saved=saved)
            except Exception as log_exc:
                print(f"Lỗi ghi log: {log_exc}", file=sys.stderr)
        message = "Đã lưu đầy đủ template nhưng báo cáo gặp lỗi" if saved else "Không lưu mẫu thu được trong phiên này"
        print(f"{message}. {reason}", file=sys.stderr)
        exit_code = 130 if isinstance(exc, KeyboardInterrupt) else 1
    finally:
        if log is not None:
            try:
                log.close()
            except Exception as exc:
                print(f"Lỗi đóng log: {exc}", file=sys.stderr)
                exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
