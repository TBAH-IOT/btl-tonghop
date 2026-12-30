"""Measured, identity-independent passive PAD trials. Never grants control.

The frozen ``last_frame_v1`` policy uses the last processed frame, rather than
selecting a favourable frame. The sticky LIVE flag describes this classifier's
acceptance only; active challenges and actual authorization are not measured.
"""

from dataclasses import asdict
from datetime import datetime, timezone
import json
import math
import time

from src.camera.webcam import WebcamSource
from src.vision.face_detector import FaceDetector
from src.vision.passive_pad import PassivePAD


FRAME_COLUMNS = (
    "run_id", "trial_id", "frame_idx", "timestamp_ms", "face_detected",
    "pad_score", "pad_label", "inference_ms", "pipeline_ms", "face_count", "reason",
)
DIAGNOSTIC_FRAME_COLUMNS = FRAME_COLUMNS + (
    "decision_label", "decision_reason", "ever_accepted_live", "face_track_id",
    "continuity_epoch", "quality_json", "decision_ms", "decision_timestamp_ms",
)
EXTRA_TRIAL_COLUMNS = ("frames_processed", "measured_seconds", "repeat_of", "phase", "camera_metadata_json")
DECISION_POLICY = "last_frame_v1"


class TrialDisplay:
    """A local preview; only numeric predictions are persisted by the caller."""

    def __init__(self):
        from src.ui.overlay import _check_gui
        _check_gui()  # Probe native GUI initialization in a child before camera access.
        import cv2
        self.cv2 = cv2
        self.title = "PAD evaluation - Q/ESC to abort"
        cv2.namedWindow(self.title, cv2.WINDOW_NORMAL)

    def show(self, image, lines, detections=()):
        cv2 = self.cv2
        shown = image.copy()
        for face in detections:
            x1, y1, x2, y2 = map(int, face.bbox)
            cv2.rectangle(shown, (x1, y1), (x2, y2), (0, 190, 255), 2)
        for index, line in enumerate(lines):
            cv2.putText(shown, line, (12, 28 + 26 * index), cv2.FONT_HERSHEY_SIMPLEX,
                        .60, (0, 215, 255), 2, cv2.LINE_AA)
        cv2.imshow(self.title, shown)
        key = cv2.waitKey(1) & 255
        try:
            visible = cv2.getWindowProperty(self.title, cv2.WND_PROP_VISIBLE)
        except cv2.error:
            return False  # Closing X can destroy the native window before this read.
        return key not in (27, ord("q"), ord("Q")) and visible >= 1

    def close(self):
        self.cv2.destroyAllWindows()


def _utc():
    return datetime.now(timezone.utc).isoformat()


def run_trial(config, spec, *, source=None, detector=None, pad=None,
              clock=time.monotonic, utc_now=_utc, display_factory=TrialDisplay,
              countdown_seconds=8, on_frame=None, optimization=None,
              pad_factory=None, audit_capture=None):
    """Return (trial row, frame rows); injected dependencies never require a camera.

    Setup/warmup/countdown are excluded from measurements. Every frame completed
    before the duration deadline is included; blocking read/inference may overrun
    the requested duration, and actual elapsed time is always reported. A fatal
    error overrides the final result, preserving any prior classifier acceptance.
    One multi-face observation invalidates a solo trial without deleting it.
    """
    duration = float(spec["duration_seconds"])
    if not math.isfinite(duration) or not 5 <= duration <= 10:
        raise ValueError("Passive PAD trial duration must be 5-10 seconds")
    if type(countdown_seconds) is not int or not 0 <= countdown_seconds <= 120:
        raise ValueError("countdown_seconds must be an integer in [0,120]")
    if config.face_detector is None or config.pad is None:
        raise ValueError("A face detector and passive PAD config are required")
    rows = []
    ui = None
    started = None
    end = None
    start_time = utc_now()
    final = "NO_FACE"
    ever_live = False
    multi_face = False
    error = None
    quality_adapter = None
    tracker = None
    temporal = None
    temporal_result = None
    source = source or WebcamSource(**vars(config.camera))
    last_clock = None
    clock_failed = False
    actual_sizes = set()
    camera_metadata = {
        "requested": asdict(config.camera), "source_info": None,
        "source_info_status": "NOT_EXPOSED", "actual_frame_sizes": [],
    }

    def now():
        nonlocal last_clock, clock_failed
        try:
            value = clock()
        except (Exception, KeyboardInterrupt):
            clock_failed = True
            raise
        try:
            finite = not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            clock_failed = True
            raise ValueError("Measurement clock returned a non-finite number")
        if last_clock is not None and value < last_clock:
            clock_failed = True
            raise ValueError("Measurement clock moved backwards")
        last_clock = value
        return value

    def record_camera_info():
        info = getattr(source, "info", None)
        if callable(info):
            snapshot = info()
            if not isinstance(snapshot, dict):
                raise ValueError("Camera info must return a metadata dictionary")
            # Snapshot only JSON metadata; arrays/nonfinite measurements cannot
            # accidentally enter the CSV as image data or invented numbers.
            snapshot = json.loads(json.dumps(snapshot, allow_nan=False))
            camera_metadata.update(source_info=snapshot, source_info_status="REPORTED")

    def read_frame():
        frame = source.read()
        shape = frame.image.shape
        if len(shape) < 2 or shape[0] <= 0 or shape[1] <= 0:
            raise ValueError("Source returned an invalid frame size")
        actual_sizes.add((int(shape[1]), int(shape[0])))
        return frame

    try:
        detector = detector or FaceDetector(config.face_detector)
        if pad_factory is not None and (not callable(pad_factory) or pad is not None):
            raise ValueError('Select either an injected pad or a callable pad_factory')
        pad = pad or (pad_factory(config.pad) if pad_factory is not None else PassivePAD(config.pad))
        if optimization is not None:
            from src.vision.adaptive_quality import AdaptiveQuality, AdaptiveQualityConfig
            from src.vision.temporal_decision import TemporalConfig, TemporalDecision
            from src.vision.tracker import FaceTracker

            if (not isinstance(optimization, dict)
                    or set(optimization) != {"profile", "decision_policy", "temporal", "quality", "tracking"}
                    or not isinstance(optimization["profile"], str) or not optimization["profile"]
                    or optimization["decision_policy"] not in ("last_frame_v1", "temporal_v2")
                    or type(optimization["tracking"]) is not bool):
                raise ValueError("Invalid effective optimization settings")
            options = dict(optimization["quality"])
            if isinstance(options.get("retry_scales"), list):
                options["retry_scales"] = tuple(options["retry_scales"])
            quality_adapter = AdaptiveQuality(config, options=AdaptiveQualityConfig(**options),
                                              detector=detector, pad=pad)
            detector = pad = quality_adapter
            if optimization["tracking"]:
                tracker = FaceTracker(config.tracker)
            if optimization["decision_policy"] == "temporal_v2":
                if tracker is None:
                    raise ValueError("Temporal live trials require current-face tracking")
                temporal = TemporalDecision(TemporalConfig(**optimization["temporal"]),
                                            live_threshold=config.pad.live_threshold,
                                            spoof_threshold=config.pad.spoof_threshold)
            elif optimization["temporal"] is not None:
                raise ValueError("Raw decision profile cannot contain temporal settings")
        ui = display_factory() if display_factory is not None else None
        source.open()
        record_camera_info()
        # Discard acquisition startup; no classifier acceptance or score is kept.
        for _ in range(config.warmup_frames):
            read_frame()
        prepare_start = now()
        while now() - prepare_start < countdown_seconds:
            frame = read_frame()
            remaining = max(0, countdown_seconds - (now() - prepare_start))
            if ui and not ui.show(frame.image, [spec["trial_id"],
                    f'GT: {spec["ground_truth"]} / {spec["attack_type"]}',
                    f'PREPARE: {math.ceil(remaining)}s', 'ONE FACE ONLY; NO CONTROL']):
                raise RuntimeError("OPERATOR_ABORT_DURING_COUNTDOWN")
        start_time = utc_now()
        started = now()
        while now() - started < duration:
            frame = read_frame()
            t0 = now()
            detections = tuple(detector.detect(frame.image))
            tracks = tracker.update(list(detections), frame.timestamp_ms) if tracker is not None else []
            score, inference = None, None
            reason = "NO_FACE"
            label = "NO_FACE"
            if len(detections) > 1:
                multi_face = True
                label, reason = "UNKNOWN", "MULTI_FACE"
            elif len(detections) == 1:
                p0 = now()
                result = pad.check(frame.image, detections[0])
                inference = (now() - p0) * 1000
                score = result.live_score
                if score is not None and (isinstance(score, bool) or not math.isfinite(score) or not 0 <= score <= 1):
                    raise ValueError("PAD returned an invalid score")
                if result.status not in ("LIVE", "SPOOF", "UNCERTAIN"):
                    raise ValueError("PAD returned an invalid label")
                if result.status in ("LIVE", "SPOOF") and score is None:
                    raise ValueError("A binary PAD decision requires a finite score")
                label = "UNKNOWN" if result.status == "UNCERTAIN" else result.status
                reason = result.reason
                # Keep gray-zone inference samples; unscored quality/context is not inference.
                if score is None:
                    inference = None
            pipeline_ms = (now() - t0) * 1000
            if pipeline_ms < 0 or (inference is not None and inference < 0):
                raise ValueError("Measurement clock moved backwards")
            final = label
            ever_live |= label == "LIVE"
            row = dict(zip(FRAME_COLUMNS, (
                spec["run_id"], spec["trial_id"], len(rows), frame.timestamp_ms,
                bool(detections), score, label, inference, pipeline_ms, len(detections), reason,
            )))
            guidance = []
            if optimization is not None:
                decision_start = now()
                decision_timestamp_ms = int(round(decision_start * 1000))
                if type(frame.timestamp_ms) is not int or frame.timestamp_ms < 0:
                    raise ValueError("Frame arrival timestamp must be a nonnegative integer")
                age_ms = decision_timestamp_ms - frame.timestamp_ms
                matched = [track for track in tracks if len(detections) == 1
                           and track.bbox == detections[0].bbox and track.last_seen_ms == frame.timestamp_ms
                           and track.tracking_status != "OCCLUDED"]
                selected = matched[0] if len(matched) == 1 else None
                track_key = (selected.track_id, selected.continuity_epoch) if selected is not None else None
                diagnostics = {"quality": quality_adapter.diagnostics(), "tracks": [asdict(track) for track in tracks],
                               "selected_tracking_status": selected.tracking_status if selected is not None else None,
                               "frame_age_ms": age_ms, "temporal_input": None}
                face_info = diagnostics["quality"]["detection"]
                if face_info is not None:
                    guidance.extend(face_info.get("guidance", []))
                    for item in face_info["faces"]:
                        guidance.extend(item.get("guidance", []))
                check_info = diagnostics["quality"].get("check")
                if check_info:
                    guidance.extend(check_info.get("guidance", []))
                decision_label, decision_reason = label, reason
                if temporal is not None:
                    invalidate = None
                    if len(detections) == 1:
                        if age_ms < 0:
                            invalidate = "FUTURE_FRAME"
                        elif age_ms > temporal.config.max_gap_ms:
                            invalidate = "STALE_FRAME"
                        elif selected is None:
                            invalidate = "TRACK_ASSOCIATION_UNCERTAIN"
                        elif selected.tracking_status != "ACTIVE":
                            invalidate = "TRACK_" + selected.tracking_status
                    fed_label, fed_score = ("UNKNOWN", None) if invalidate else (label, score)
                    fed_quality = fed_score is not None
                    temporal_result = temporal.update(decision_timestamp_ms, fed_label, score=fed_score,
                                                      face_count=len(detections), track_key=track_key,
                                                      quality_good=fed_quality, reason=invalidate or reason)
                    if invalidate:
                        temporal_result = temporal.invalidate_current(invalidate, spoof_evidence=label == "SPOOF")
                    decision_label, decision_reason = temporal_result.status, temporal_result.reason
                    ever_live = temporal_result.ever_accepted_live
                    final = decision_label
                    diagnostics["temporal_input"] = {
                        "label": fed_label, "score": fed_score, "quality_good": fed_quality,
                        "track_key": list(track_key) if track_key is not None else None,
                        "invalidate_reason": invalidate, "spoof_veto_only": bool(invalidate and label == "SPOOF"),
                    }
                row.update(decision_label=decision_label, decision_reason=decision_reason,
                           ever_accepted_live=ever_live, face_track_id=selected.track_id if selected is not None else None,
                           continuity_epoch=selected.continuity_epoch if selected is not None else None,
                           quality_json=json.dumps(diagnostics, sort_keys=True, allow_nan=False),
                           decision_ms=(now() - decision_start) * 1000, decision_timestamp_ms=decision_timestamp_ms)
            rows.append(row)
            if on_frame:
                on_frame(row)
            if ui:
                lines = [spec["trial_id"], f'GT: {spec["ground_truth"]} / {spec["attack_type"]}',
                         f'{max(0, duration - (now()-started)):.1f}s | PAD: {label}', 'CLASSIFIER ONLY; NO CONTROL']
                if optimization is not None:
                    lines[2] = f'RAW PAD: {label} | DECISION: {decision_label}'
                    lines[3:3] = [decision_reason, *list(dict.fromkeys(guidance))[:2]]
                lines.extend([f"SUBJECT: {spec['person_id']} SOURCE: {spec['source_id']}",
                              'PHONE/PRINT: REAL FACE OUTSIDE; REPLAY: KEEP PLAYING'])
                if not ui.show(frame.image, lines, detections):
                    raise RuntimeError("OPERATOR_ABORT")
        end = now()
        if end < started:
            raise ValueError("Measurement clock moved backwards")
    except (Exception, KeyboardInterrupt) as exc:
        error = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
    finally:
        # Attempt every cleanup even if timing or an earlier resource release fails.
        for resource in (source, ui, audit_capture):
            if resource is not None:
                try:
                    resource.close()
                except Exception as exc:
                    error = f"{error + '; ' if error else ''}CLEANUP: {exc}"
        try:
            record_camera_info()
        except Exception as exc:
            camera_metadata["source_info_status"] = "ERROR"
            error = f"{error + '; ' if error else ''}CAMERA_METADATA: {exc}"
        if audit_capture is not None:
            try:
                camera_metadata['score_crop_capture'] = json.loads(json.dumps(audit_capture.info(), allow_nan=False))
            except Exception as exc:
                error = f"{error + '; ' if error else ''}CAPTURE_METADATA: {exc}"
        if started is not None and end is None:
            try:
                end = now()
            except Exception as exc:
                error = f"{error + '; ' if error else ''}CLOCK: {exc}"
        if temporal is not None:
            finish_timestamp_ms = None
            try:
                finish_timestamp_ms = int(round(now() * 1000))
                temporal_result = temporal.finish(finish_timestamp_ms, error=error is not None)
            except (Exception, KeyboardInterrupt) as exc:
                error = f"{error + '; ' if error else ''}TEMPORAL_FINISH: {exc}"
                temporal_result = temporal.finish(error=True)
            final, ever_live = temporal_result.status, temporal_result.ever_accepted_live
            camera_metadata.update(decision_finish_timestamp_ms=finish_timestamp_ms,
                                   temporal_final=asdict(temporal_result),
                                   optimization_profile=optimization["profile"])
        elif (error is not None and isinstance(optimization, dict)
              and optimization.get("decision_policy") == "temporal_v2"
              and isinstance(optimization.get("profile"), str) and optimization["profile"]):
            # Model/setup may fail before the temporal engine exists. This is
            # still a retained ERROR trial under the frozen temporal protocol,
            # with no observed/accepted frames and no trustworthy finish clock.
            from src.vision.temporal_decision import TemporalResult
            temporal_result = TemporalResult(status="ERROR", reason="PIPELINE_ERROR")
            camera_metadata.update(decision_finish_timestamp_ms=None,
                                   temporal_final=asdict(temporal_result),
                                   optimization_profile=optimization["profile"])
    elapsed = end - started if started is not None and end is not None and not clock_failed else None
    if error:
        final = "ERROR"
    elif multi_face:
        final = "UNKNOWN"
    note_parts = [str(spec.get("notes", ""))]
    if multi_face:
        note_parts.append("MULTI_FACE: solo trial contaminated; retained")
    if error:
        note_parts.append(error)
    if temporal_result is not None:
        note_parts.append("TEMPORAL_FINAL: " + temporal_result.reason)
    trial = {key: spec.get(key, "") for key in (
        "run_id", "trial_id", "person_id", "ground_truth", "attack_type", "lighting",
        "distance_cm", "angle_deg", "display_device", "source_id", "repeat_of", "phase",
    )}
    camera_metadata["actual_frame_sizes"] = [list(size) for size in sorted(actual_sizes)]
    camera_metadata['acceptance_layers'] = dict(
        ever_passive_live=any(row['pad_label']=='LIVE' for row in rows),
        ever_temporal_live=(ever_live if temporal is not None else None),
        ever_authorized=None,ever_command_emitted=None,
        authorized_status='NOT_MEASURED',command_status='NOT_MEASURED',
        temporal_status='MEASURED' if temporal is not None else 'NOT_MEASURED')
    trial.update(start_time=start_time, end_time=utc_now(), final_decision=final,
                 ever_accepted_live=ever_live, valid_processed=final in ("LIVE", "SPOOF"),
                 decision_latency_ms=elapsed * 1000 if elapsed is not None else None,
                 avg_fps=len(rows) / elapsed if elapsed is not None and elapsed > 0 else None,
                 notes="; ".join(part for part in note_parts if part),
                 frames_processed=len(rows), measured_seconds=elapsed,
                 camera_metadata_json=json.dumps(camera_metadata, sort_keys=True, allow_nan=False))
    return trial, rows
