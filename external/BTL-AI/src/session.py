"""A camera measurement window; native open/read calls can outlast its duration."""

from dataclasses import asdict, replace
import math
from pathlib import Path
import time
from typing import Callable

from src.camera.webcam import WebcamSource
from src.config import AppConfig
from src.event_log import EventLog
from src.ui.overlay import OverlayUI


def percentile(values: list[float], quantile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower, upper = math.floor(position), math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _authorization_status(results) -> str:
    for state in ("ARMED", "VERIFIED", "CHALLENGE"):
        if any(item.auth_status == state and (state != "ARMED" or item.can_control) for item in results):
            return state
    return "LOCKED"


def run_capture(
    config: AppConfig, duration_seconds: float, preview: bool, log: EventLog,
    source_factory: Callable = WebcamSource,
    ui_factory: Callable = OverlayUI,
    clock: Callable = time.perf_counter,
    pipeline_factory: Callable | None = None,
    test_case: str = "unspecified",
    capture_directory: Path | None = None,
    capture_factory: Callable | None = None,
    policy_factory: Callable | None = None,
    authorization_clock_ms: Callable | None = None,
    crowd_labels: bool = False,
    isolate_confirmed_spoof: bool = False,
    automatic_crowd_labels: bool = False,
) -> dict:
    if type(duration_seconds) not in (int, float) or not math.isfinite(duration_seconds) or duration_seconds <= 0:
        raise ValueError("Thời gian đo phải hữu hạn và > 0")
    if test_case not in {"unspecified", "live", "phone_photo", "printed_photo", "screen_photo", "replay_video"}:
        raise ValueError("Nhãn test_case không hợp lệ")
    if capture_directory is not None and (config.stage != 3 or test_case == "unspecified"):
        raise ValueError("Private capture cần stage 3 và nhãn test_case rõ ràng")
    if type(crowd_labels) is not bool or crowd_labels and config.stage != 4:
        raise ValueError("Crowd labels require stage 4 authorization")
    if type(isolate_confirmed_spoof) is not bool or isolate_confirmed_spoof and not crowd_labels:
        raise ValueError('Confirmed spoof isolation requires explicit crowd labels')
    if type(automatic_crowd_labels) is not bool or automatic_crowd_labels and not crowd_labels:
        raise ValueError('Automatic display requires explicit crowd labels')
    summary = {
        "stage": config.stage,
        "mode": ({1: "faces", 2: "members", 3: "liveness", 4: "auth"}[config.stage] + ("_preview" if preview else "_headless")) if config.stage >= 1 else ("preview" if preview else "benchmark"),
        "status": "failed", "auth_status": "LOCKED", "decision": "DENY",
        "protocol_status": "NOT_CONFIGURED", "commands_emitted": 0,
        "requested_duration_seconds": duration_seconds,
        "warmup_frames_requested": config.warmup_frames, "warmup_frames_read": 0,
        "frames_read": 0, "measured_seconds": None, "measured_fps": None,
        "read_latency_ms": {"p50": None, "p95": None},
        "actual_frame_sizes": [], "camera": None, "errors": [],
        "timestamp_semantics": "Monotonic host arrival after read; not sensor exposure time",
        "latency_semantics": "Time spent in read(), not camera-to-command latency",
    }
    source = None
    ui = None
    started = None
    finished = None
    read_times = []
    sizes = set()
    pipeline = None
    capture = None
    policy = None
    last_policy_now_ms = 0
    previous_authorizations = {}
    processing_times = []
    track_ids = set()
    if config.stage >= 1:
        summary["vision"] = {
            "frames_processed": 0, "max_faces_in_frame": 0,
            "max_retained_tracks": 0, "uncertain_detections": 0,
            "track_ids_seen": [], "processing_latency_ms": {"p50": None, "p95": None},
            "identity_status": "TEMPLATE_MATCHING" if config.stage >= 2 else "NOT_IMPLEMENTED",
            "liveness_status": "PAD_AND_RANDOM_CHALLENGE" if config.stage >= 3 else "NOT_IMPLEMENTED", "member_match_observations": 0,
        }
    if config.stage >= 3:
        summary["test_case"] = test_case
        summary["test_case_source"] = "Operator label; not inferred ground truth"
        summary["vision"]["liveness_observations"] = {"LIVE": 0, "SPOOF": 0, "UNCERTAIN": 0}
        summary["vision"]["passive_pad_observations"] = {
            "LIVE": 0, "SPOOF": 0, "UNCERTAIN": 0, "NOT_SCORED": 0,
        }
        summary["vision"]["challenge_observations"] = {}
        summary["vision"]["liveness_reason_counts"] = {}
    if config.stage == 4:
        summary["authorization"] = {
            "observations": {state: 0 for state in ("LOCKED", "CHALLENGE", "VERIFIED", "ARMED", "EXPIRED")},
            "ever_armed": False, "safe_stop_requests": 0, "transitions": 0,
            "policy_config": asdict(config.authorization) if config.authorization is not None else None,
            "scope": "Per-track eligibility only; no gesture command or transport is implemented",
            "clock_semantics": "Monotonic time after inference, in the same domain as camera arrival timestamps",
        }
        if authorization_clock_ms is None:
            authorization_clock_ms = lambda: time.monotonic_ns() // 1_000_000
    if crowd_labels:
        from src.vision.crowd_verdict import LABELS
        summary['crowd'] = dict(observations={label: 0 for label in LABELS},
            scope='Per-face labels; FALSE is a stable gallery nonmatch, not proof of outsider ground truth',
            physical_crowd_test='OPERATOR_CONFIRMATION_REQUIRED')
        summary['crowd']['isolate_confirmed_spoof_candidate'] = isolate_confirmed_spoof
        summary['crowd']['label_mode'] = 'automatic_passive' if automatic_crowd_labels else 'verified'
    if automatic_crowd_labels:
        summary['crowd']['scope'] = 'TRUE means stable member match + current passive PAD LIVE; no active challenge or control authority'
        summary['mode'] = 'crowd_automatic_preview' if preview else 'crowd_automatic_headless'
        summary['vision']['liveness_status'] = 'PASSIVE_PAD_ONLY_NO_CHALLENGE'
        summary['authorization']['scope'] = 'DISPLAY_ONLY_NO_CONTROL: no authorization policy is evaluated'
    if capture_directory is not None:
        summary["private_capture"] = {"enabled": True, "directory": str(capture_directory),
                                      "frames_saved": 0, "state": "NOT_STARTED"}
    log.write("session_start", mode=summary["mode"], camera_requested=asdict(config.camera))

    def record_authorizations(results, *, frame_id=None, observations=True):
        stats = summary["authorization"]
        for item in results:
            if observations:
                stats["observations"][item.auth_status] += 1
            stats["ever_armed"] |= item.auth_status == "ARMED" and item.can_control
            stats["safe_stop_requests"] += int(item.safe_stop_required)
            key = (item.track_id, item.continuity_epoch)
            old_status = previous_authorizations.get(key, "LOCKED")
            if old_status != item.auth_status or item.safe_stop_required:
                stats["transitions"] += 1
                log.write("authorization_transition", frame_id=frame_id,
                          previous_auth_status=old_status, auth_status=item.auth_status,
                          authorization=asdict(item), reason=item.reason,
                          safe_stop_required=item.safe_stop_required,
                          command_status="NO_GESTURE_COMMAND", commands_emitted=0)
            previous_authorizations[key] = item.auth_status

    try:
        if config.stage >= 1:
            if pipeline_factory is None:
                from src.vision.pipeline import FacePipeline
                pipeline_factory = FacePipeline
            pipeline = pipeline_factory(config)
            if automatic_crowd_labels and getattr(getattr(pipeline, 'liveness_checker', None), 'active_challenge_enabled', True) is not False:
                raise ValueError('Automatic labels require a pipeline with active challenge explicitly disabled')
            log.write("vision_initialized", detector=type(pipeline).__name__,
                      model=str(config.face_detector.model_path),
                      model_sha256=config.face_detector.model_sha256,
                      detector_config={key: str(value) if key == "model_path" else value
                                       for key, value in asdict(config.face_detector).items()},
                      tracker_config=asdict(config.tracker))
            if config.stage >= 2:
                log.write("recognition_initialized", recognition_config={
                    key: str(value) if isinstance(value, Path) else value
                    for key, value in asdict(config.recognition).items()
                }, authorization="LOCKED_NO_MOTOR_POLICY")
            if config.stage >= 3:
                log.write("liveness_initialized", pad_config={
                    key: str(value) if isinstance(value, Path) else value
                    for key, value in asdict(config.pad).items()
                }, challenge_config=asdict(config.challenge), test_case=test_case,
                    active_challenge_enabled=not automatic_crowd_labels,
                    test_case_source="Operator label; not inferred ground truth")
        if config.stage == 4:
            if policy_factory is None and not automatic_crowd_labels:
                from src.auth.policy import AuthorizationPolicy
                policy_factory = AuthorizationPolicy
            if not automatic_crowd_labels:
                policy = (policy_factory(config, isolate_confirmed_spoof=True)
                          if isolate_confirmed_spoof else policy_factory(config))
            log.write("authorization_initialized", policy_config=asdict(config.authorization),
                      isolate_confirmed_spoof_candidate=isolate_confirmed_spoof,
                      automatic_crowd_labels=automatic_crowd_labels,
                      command_status="NO_GESTURE_COMMAND", commands_emitted=0)
        if capture_directory is not None:
            if capture_factory is None:
                from src.private_capture import PrivateFrameCapture
                capture_factory = PrivateFrameCapture
            capture = capture_factory(capture_directory, test_case=test_case)
            log.write("private_capture_enabled", capture=capture.info(),
                      purpose="Explicit local diagnostic samples; no training or authorization")
        source = source_factory(**asdict(config.camera))
        source.open()
        summary["camera"] = source.info()
        log.write("camera_opened", camera=summary["camera"])
        if preview:
            ui = ui_factory(config.window_title, config.mirror)
        for _ in range(config.warmup_frames):
            source.read()
            summary["warmup_frames_read"] += 1
        started = clock()
        while clock() - started < duration_seconds:
            before = clock()
            frame = source.read()
            after = clock()
            read_times.append((after - before) * 1000)
            summary["frames_read"] += 1
            sizes.add((frame.image.shape[1], frame.image.shape[0]))
            analysis = None
            if pipeline is not None:
                processing_start = clock()
                analysis = pipeline.process(frame)
                processing_times.append((clock() - processing_start) * 1000)
                auth_fields = {}
                if policy is not None or automatic_crowd_labels:
                    policy_now_ms = authorization_clock_ms()
                    if automatic_crowd_labels and (type(policy_now_ms) is not int or policy_now_ms < last_policy_now_ms):
                        raise ValueError('Automatic display clock must be an increasing integer')
                    if type(policy_now_ms) is int and policy_now_ms >= last_policy_now_ms:
                        last_policy_now_ms = policy_now_ms
                    if automatic_crowd_labels:
                        if type(policy_now_ms) is not int or policy_now_ms < frame.timestamp_ms:
                            raise ValueError('Invalid automatic display clock')
                        from src.core.types import TrackAuthorization
                        authorizations = tuple(TrackAuthorization(t.track_id, t.continuity_epoch,
                                              reason='DISPLAY_ONLY_NO_CONTROL') for t in analysis.tracks)
                    else:
                        authorizations = policy.evaluate(frame.frame_id, frame.timestamp_ms, analysis,
                                                         now_ms=policy_now_ms)
                    analysis = replace(analysis, authorizations=authorizations)
                    record_authorizations(authorizations, frame_id=frame.frame_id)
                    summary["auth_status"] = _authorization_status(authorizations)
                    auth_fields = {"authorizations": [asdict(item) for item in authorizations],
                                   "authorization_timestamp_ms": policy_now_ms,
                                   "auth_status": summary["auth_status"], "reason": "NO_GESTURE_COMMAND"}
                    if crowd_labels:
                        from src.vision.crowd_verdict import classify_frame
                        verdicts = classify_frame(frame, analysis, config, now_ms=policy_now_ms,
                                                 isolate_confirmed_spoof=isolate_confirmed_spoof,
                                                 automatic=automatic_crowd_labels)
                        analysis = replace(analysis, verdicts=verdicts,
                                           crowd_label_mode='automatic_passive' if automatic_crowd_labels else 'verified')
                        auth_fields['verdicts'] = [asdict(item) for item in verdicts]
                        if automatic_crowd_labels:
                            auth_fields['crowd_label_mode'] = 'automatic_passive'
                        for verdict in verdicts:
                            summary['crowd']['observations'][verdict.label] += 1
                vision = summary["vision"]
                vision["frames_processed"] += 1
                vision["max_faces_in_frame"] = max(vision["max_faces_in_frame"], len(analysis.detections))
                vision["max_retained_tracks"] = max(vision["max_retained_tracks"], len(analysis.tracks))
                vision["uncertain_detections"] += sum(d.quality_status != "GOOD" for d in analysis.detections)
                track_ids.update(track.track_id for track in analysis.tracks)
                vision["member_match_observations"] += sum(
                    result.identity != "UNKNOWN" for result in analysis.identities)
                if config.stage >= 3:
                    for result in analysis.liveness:
                        vision["liveness_observations"][result.status] += 1
                        passive_status = "NOT_SCORED" if result.live_score is None else result.passive_status
                        vision["passive_pad_observations"][passive_status] += 1
                        challenges = vision["challenge_observations"]
                        challenges[result.challenge_status] = challenges.get(result.challenge_status, 0) + 1
                        reasons = vision["liveness_reason_counts"]
                        reasons[result.reason] = reasons.get(result.reason, 0) + 1
                log.write("face_frame", frame_id=frame.frame_id, timestamp_ms=frame.timestamp_ms,
                          actual_image_size=[frame.image.shape[1], frame.image.shape[0]],
                          observation=(pipeline.diagnostics() if callable(getattr(pipeline, 'diagnostics', None)) else None),
                          detected_faces=len(analysis.detections),
                          tracks=[asdict(track) for track in analysis.tracks],
                          identities=[asdict(result) for result in analysis.identities],
                          liveness=[asdict(result) for result in analysis.liveness],
                          identity_status=vision["identity_status"], liveness_status=vision["liveness_status"],
                          **auth_fields)
                if capture is not None and capture.consider(frame, analysis):
                    log.write("private_frame_saved", frame_id=frame.frame_id,
                              timestamp_ms=frame.timestamp_ms,
                              frames_saved=capture.info()["frames_saved"])
            elapsed = clock() - started
            fps = summary["frames_read"] / elapsed if elapsed > 0 else 0
            keep_running = True
            if ui is not None:
                keep_running = ui.show(frame, fps, analysis) if analysis is not None else ui.show(frame, fps)
            if not keep_running:
                summary["status"] = "stopped_by_user"
                break
        else:
            summary["status"] = "completed"
        finished = clock()
        if not read_times:
            raise RuntimeError("Không đọc được frame nào trong khoảng đo")
    except KeyboardInterrupt:
        summary["status"] = "interrupted"
        summary["errors"].append("KeyboardInterrupt")
    except Exception as exc:
        summary["status"] = "failed"
        summary["errors"].append(f"{type(exc).__name__}: {exc}")
    finally:
        if policy is not None:
            try:
                try:
                    cleanup_now_ms = authorization_clock_ms()
                    if type(cleanup_now_ms) is not int or cleanup_now_ms < last_policy_now_ms:
                        raise ValueError("Authorization clock invalid during cleanup")
                except Exception as exc:
                    # Clock failure cannot prevent in-memory revocation. The
                    # last validated decision time is sufficient to clear rights.
                    cleanup_now_ms = last_policy_now_ms
                    summary["status"] = "failed"
                    summary["errors"].append(f"Authorization clock {type(exc).__name__}: {exc}")
                revocations = policy.revoke_all("SESSION_END" if summary["status"] in {"completed", "stopped_by_user"}
                                                else "SESSION_ERROR", now_ms=cleanup_now_ms)
                record_authorizations(revocations, observations=False)
                log.write("authorization_revoked", auth_status="LOCKED",
                          authorizations=[asdict(item) for item in revocations],
                          reason="SESSION_CLOSED", commands_emitted=0)
            except Exception as exc:
                summary["status"] = "failed"
                summary["errors"].append(f"Authorization cleanup {type(exc).__name__}: {exc}")
            summary["auth_status"] = "LOCKED"
        if started is not None:
            try:
                elapsed = (finished if finished is not None else clock()) - started
                summary["measured_seconds"] = round(elapsed, 6)
                if elapsed > 0 and read_times:
                    summary["measured_fps"] = round(len(read_times) / elapsed, 3)
            except Exception as exc:
                summary["status"] = "failed"
                summary["errors"].append(f"Measurement clock {type(exc).__name__}: {exc}")
        summary["read_latency_ms"] = {key: percentile(read_times, q) for key, q in (("p50", .5), ("p95", .95))}
        summary["actual_frame_sizes"] = [list(size) for size in sorted(sizes)]
        if "vision" in summary:
            summary["vision"]["track_ids_seen"] = sorted(track_ids)
            summary["vision"]["processing_latency_ms"] = {
                key: percentile(processing_times, q) for key, q in (("p50", .5), ("p95", .95))
            }
        for resource in (ui, source, capture):
            if resource is not None:
                try:
                    resource.close()
                except Exception as exc:
                    summary["status"] = "failed"
                    summary["errors"].append(f"Cleanup {type(exc).__name__}: {exc}")
        if capture is not None:
            try:
                summary["private_capture"] = capture.info()
            except Exception as exc:
                summary["status"] = "failed"
                summary["errors"].append(f"Capture diagnostics {type(exc).__name__}: {exc}")
        if source is not None:
            # Include warnings produced by read/release after the opening snapshot.
            try:
                summary["camera_after_close"] = source.info()
            except Exception as exc:
                summary["errors"].append(f"Camera diagnostics {type(exc).__name__}: {exc}")
        log.write("session_end", result=summary)
    return summary
