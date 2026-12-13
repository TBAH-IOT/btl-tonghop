from __future__ import annotations

import os
import time

from .controller import AuthSession
from .linking import FaceBox, link_faces
from .settings import ROOT, load_settings, resolve, use_repos


class TeamProvider:
    def __init__(self, config=None, *, settings=None, face_gate=None, person_detector=None, clock=time.monotonic):
        if settings is None:
            runtime = (config or {}).get("runtime", {})
            path = runtime.get("integration_config") or os.environ.get("BTL_SYSTEM_CONFIG") or ROOT / "config/system.json"
            settings = load_settings(path)
        if settings["face"]["mode"] == "off":
            raise ValueError("TeamProvider cần xác thực khuôn mặt; face.mode không được là off")
        self.settings = settings
        self.lease = ((config or {}).get("runtime", {}).get("max_auth_lease_ms", 500)) / 1000
        self.clock = clock
        if face_gate is None or person_detector is None:
            face_root, _ = use_repos(settings)
            from .face_gate import FaceGate
            from .person import MediaPipePose, PersonDetector
            person = settings["person"]
            face_gate = face_gate or FaceGate(face_root, settings["face"])
            person_detector = person_detector or PersonDetector(
                MediaPipePose(resolve(person["model"]), person["max_people"], person["min_detection_confidence"],
                              person["min_presence_confidence"], person["min_tracking_confidence"]), person)
        self.face_gate, self.person_detector = face_gate, person_detector
        face = settings["face"]
        challenge = face["mode"] == "challenge"
        self.session = AuthSession(None if challenge else face["reverify_ms"], settings["person"]["track_gap_ms"],
                                   face["preferred_member"], face["challenge_session_ms"] if challenge else None)
        self.last_ts = -1
        self.last = None

    def process(self, frame_bgr, frame_id, captured_at):
        from airwrite.contracts import TargetContext
        height, width = frame_bgr.shape[:2]
        timestamp_ms = max(int(captured_at * 1000), self.last_ts + 1)
        self.last_ts = timestamp_ms
        state = self.face_gate.process(frame_bgr, frame_id, timestamp_ms)
        persons = self.person_detector.detect(frame_bgr, timestamp_ms)
        min_visibility = self.settings["person"]["min_visibility"]
        links = link_faces([FaceBox(f.key, f.bbox) for f in state.faces], persons, min_visibility,
                           self.settings["link"]["face_margin"], width / height)
        grant = self.session.update(int(self.clock() * 1000), state.faces, links, persons)
        self.last = {"faces": state.faces, "persons": persons, "grant": grant, "error": state.error}
        if grant.status != "granted":
            return None
        return TargetContext(frame_id, grant.label, True, captured_at + self.lease, grant.person.bbox,
                             grant.person.right_wrist(min_visibility), False)

    def close(self):
        for item in (self.person_detector, self.face_gate):
            close = getattr(item, "close", None)
            if callable(close):
                close()
