from __future__ import annotations

import time
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class FaceView:
    key: tuple
    bbox: tuple
    bbox_px: tuple
    label: str
    identity: str
    reason: str
    eligible: bool
    area: float
    prompt: str = ""
    step: str = ""


@dataclass(frozen=True)
class FaceState:
    faces: tuple = ()
    error: str | None = None


class FaceGate:
    def __init__(self, face_root, config, clock_ms=None):
        from src.config import load_config
        from src.vision.pipeline import FacePipeline
        from evaluation.pad_settings import load_optimization
        face_root = Path(face_root)
        self.mode = config["mode"]
        if self.mode not in ("passive", "challenge"):
            raise ValueError("FaceGate chỉ dùng cho chế độ passive hoặc challenge")
        path = Path(config["config"])
        self.config = load_config(path if path.is_absolute() else face_root / path)
        if self.config.stage != 4:
            raise ValueError("Cấu hình khuôn mặt phải là stage 4")
        if config.get("gallery"):
            gallery = Path(config["gallery"])
            gallery = gallery if gallery.is_absolute() else face_root / gallery
            self.config = replace(self.config, recognition=replace(self.config.recognition, database_path=gallery.resolve()))
        if not self.config.recognition.database_path.is_file():
            raise ValueError(f"Chưa có gallery khuôn mặt: {self.config.recognition.database_path}")
        record = load_optimization(face_root / "config/pad_optimization.yaml", config["temporal_profile"])
        self.isolate = bool(config["isolate_confirmed_spoof"])
        self.pipeline = FacePipeline(self.config, optimization=record, decision_clock_ms=clock_ms,
                                     active_challenge=self.mode == "challenge")
        if not self.pipeline.gallery:
            raise ValueError("Gallery khuôn mặt trống: chưa có thành viên nào được đăng ký")
        self.policy = None
        if self.mode == "challenge":
            from src.auth.policy import AuthorizationPolicy
            self.policy = (AuthorizationPolicy(self.config, isolate_confirmed_spoof=True) if self.isolate
                           else AuthorizationPolicy(self.config))
        self.clock_ms = clock_ms or (lambda: time.monotonic_ns() // 1_000_000)
        self.members = tuple(self.config.recognition.allowed_member_ids)

    def process(self, image, frame_id, timestamp_ms):
        from src.core.types import Frame, TrackAuthorization
        from src.vision.crowd_verdict import classify_frame
        frame = Frame(int(frame_id), int(timestamp_ms), image)
        try:
            analysis = self.pipeline.process(frame)
            now_ms = max(int(self.clock_ms()), frame.timestamp_ms)
            if self.policy is None:
                authorizations = tuple(TrackAuthorization(t.track_id, t.continuity_epoch, reason="DISPLAY_ONLY_NO_CONTROL")
                                       for t in analysis.tracks)
            else:
                try:
                    authorizations = self.policy.evaluate(frame.frame_id, frame.timestamp_ms, analysis, now_ms=now_ms)
                except ValueError as error:
                    self.policy.revoke_all("POLICY_INPUT_ERROR", now_ms=now_ms)
                    return FaceState((), f"policy: {error}")
            analysis = replace(analysis, authorizations=authorizations)
            verdicts = classify_frame(frame, analysis, self.config, now_ms=now_ms,
                                      isolate_confirmed_spoof=self.isolate, automatic=self.policy is None)
        except Exception as error:
            return FaceState((), f"{type(error).__name__}: {error}")
        height, width = image.shape[:2]
        by_key = {(v.track_id, v.continuity_epoch): v for v in verdicts}
        auth_by_key = {(a.track_id, a.continuity_epoch): a for a in authorizations}
        live_by_key = {(l.track_id, l.continuity_epoch): l for l in analysis.liveness}
        faces = []
        for track in analysis.tracks:
            key = (track.track_id, track.continuity_epoch)
            verdict = by_key.get(key)
            if verdict is None or track.tracking_status != "ACTIVE":
                continue
            x0, y0, x1, y1 = track.bbox
            eligible = verdict.label == "TRUE"
            if self.policy is not None:
                auth = auth_by_key.get(key)
                eligible = bool(eligible and auth is not None and auth.auth_status == "ARMED" and auth.can_control
                                and type(auth.valid_until_ms) is int and now_ms < auth.valid_until_ms)
            live = live_by_key.get(key)
            prompt = live.prompt if live is not None and live.challenge_status == "ACTIVE" else ""
            step = f"{live.step_index}/{live.total_steps}" if prompt else ""
            faces.append(FaceView(key, (x0 / width, y0 / height, x1 / width, y1 / height),
                                  (int(x0), int(y0), int(x1), int(y1)), verdict.label, verdict.identity,
                                  verdict.reason, eligible, float((x1 - x0) * (y1 - y0)), prompt, step))
        return FaceState(tuple(faces), None)

    def close(self):
        if self.policy is not None:
            try:
                self.policy.revoke_all("SESSION_END", now_ms=int(self.clock_ms()))
            except ValueError:
                pass
