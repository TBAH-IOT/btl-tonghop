from __future__ import annotations

import io
import json
import threading
import time
from pathlib import Path

from .controller import AuthSession, DemoSession
from .linking import FaceBox, HandLock, StableBox, choose_hand, link_faces
from .settings import resolve, use_repos

HAND_REASONS_VI = {
    "owner_verified": "Đã thấy tay phải của người điều khiển",
    "no_controller": "Chưa có người được phép điều khiển",
    "person_briefly_missing": "Tạm mất khung người, đang chờ",
    "wrist_not_visible": "Chưa thấy cổ tay phải của người điều khiển",
    "hand_missing": "Chưa thấy bàn tay phải gần cổ tay phải",
    "side_label_mismatch": "Thấy bàn tay ở cổ tay phải nhưng model gán nhãn tay bên kia (nếu luôn vậy, đổi hand.expected_side)",
    "low_handedness_score": "Thấy bàn tay nhưng chưa chắc là tay phải, đưa tay rõ hơn",
    "ambiguous_hands": "Có hai bàn tay gần cổ tay phải, chưa chọn được",
    "left_hand": "Bàn tay này gần cổ tay trái hơn, bỏ qua",
    "hand_near_other_person": "Bàn tay nằm sát tay người khác, bỏ qua để tránh nhầm",
    "stale_frame": "Xử lý chậm hơn giới hạn tuổi frame",
    "hand_too_small_for_controller": "Bàn tay quá nhỏ so với thân người điều khiển (có thể là tay người đứng sau), bỏ qua",
    "hand_matches_other_face": "Bàn tay khớp với một khuôn mặt khác hơn là người điều khiển, bỏ qua",
    "hand_too_large_for_controller": "Bàn tay quá lớn so với thân người điều khiển (có thể là tay người ngồi trước), bỏ qua",
    "hand_out_of_reach": "Bàn tay nằm ngoài tầm với của người điều khiển, bỏ qua",
    "no_scale_reference": "Chưa thấy vai hoặc mặt người điều khiển để so cỡ bàn tay",
    "owner_tracked": "Đang bám theo bàn tay đã khoá, bỏ qua các tay khác",
}
GRANT_REASONS_VI = {
    "ok": "Đã xác thực, được phép điều khiển",
    "demo_no_face_auth": "Chế độ thử: không xác thực khuôn mặt",
    "no_person": "Chưa thấy người trong khung hình",
    "no_verified_member": "Chưa có thành viên nào được xác thực",
    "verified_face_not_linked_to_person": "Mặt đã xác thực nhưng chưa gắn được với khung người",
    "person_briefly_missing": "Tạm mất khung người",
    "person_lost": "Người điều khiển đã rời khung hình",
    "face_rejected": "Khuôn mặt bị từ chối (FALSE/SPOOF), đã thu hồi quyền",
    "identity_changed": "Danh tính trên khung người đã đổi, đã thu hồi quyền",
    "identity_moved": "Danh tính xuất hiện ở người khác, đã thu hồi quyền",
    "face_not_reverified": "Quá lâu chưa xác thực lại khuôn mặt, đã thu hồi quyền",
    "session_expired": "Hết thời hạn phiên điều khiển",
}


class CommandOnlyTransport:
    def __init__(self, inner, allowed_codes):
        self.inner = inner
        self.physical = bool(getattr(inner, "physical", False))
        self.allowed = set(allowed_codes)
        self.suppressed = 0

    def send(self, code):
        if code in self.allowed:
            self.inner.send(code)
        else:
            self.suppressed += 1

    def close(self):
        self.inner.close()


class SystemEngine:
    def __init__(self, settings, *, face_gate, person_detector, hand_detector, gesture, controls, recorder,
                 recognizer, spi, primary_model, observation_type, render, session=None,
                 clock=time.monotonic, event_log=None, plain_faces=None):
        self.settings = settings
        self.face_gate = face_gate
        self.plain_faces = plain_faces if face_gate is None else None
        self.hand_info = {"scale_ratio": None, "wrist_visibility": None}
        self.person_detector = person_detector
        self.hand_detector = hand_detector
        self.gesture = gesture
        self.controls = controls
        self.recorder = recorder
        self.recognizer = recognizer
        self.spi = spi
        self.primary_model = primary_model
        self.Observation = observation_type
        self.render = render
        self.clock = clock
        self.event_log = event_log
        self.lock = threading.RLock()
        runtime = spi.config["runtime"]
        self.max_frame_age = runtime["max_frame_age_ms"] / 1000
        self.lease = runtime["max_auth_lease_ms"] / 1000
        self.mirror = bool(settings["camera"]["mirror"])
        self.min_visibility = settings["person"]["min_visibility"]
        self.keepalive = settings["spi"]["keepalive"]
        self.hand_grace = settings["spi"]["hand_grace_ms"] / 1000
        self.auto_next = settings["writing"]["review_auto_next_ms"]
        face = settings["face"]
        if session is not None:
            self.session = session
        elif face_gate is None:
            self.session = DemoSession(settings["person"]["track_gap_ms"])
        else:
            challenge = face["mode"] == "challenge"
            self.session = AuthSession(
                reverify_ms=None if challenge else face["reverify_ms"],
                person_gap_ms=settings["person"]["track_gap_ms"],
                preferred_member=face["preferred_member"],
                max_session_ms=face["challenge_session_ms"] if challenge else None)
        self.source = "local_demo" if face_gate is None else "team_provider"
        self.crop = StableBox()
        self.hand_lock = HandLock(settings["hand"]["lock_gap_ms"], settings["hand"]["lock_radius"])
        self.face_memory = []
        self.frame_counter = 0
        self.last_ts = -1
        self.last_label = ""
        self.last_sample_id = None
        self.last_hand_ok = -1e9
        self.review_since = 0.0
        self.result = None
        self.results = []
        self.glyph_version = 0
        self.glyph_points = -1
        self.glyph_png = b""
        self.view = {}
        self.state = {"ready": False}
        self.times = []
        self.closed = False

    def _foreign_faces(self, faces, links, person, own_face, now):
        from .person import iou
        memory_s = self.settings["hand"]["other_face_memory_ms"] / 1000
        current = [f.bbox for f in faces if links.get(f.key, (None, ""))[0] is not person]
        kept = [(box, seen) for box, seen in self.face_memory
                if now - seen <= memory_s and all(iou(box, c) < 0.3 for c in current)
                and (own_face is None or iou(box, own_face) < 0.3)]
        self.face_memory = [(box, now) for box in current] + kept
        return [box for box, _ in self.face_memory]

    def _glyph(self):
        pending = self.recorder.pending
        strokes = pending.strokes if pending is not None else self.recorder.strokes
        count = sum(len(s) for s in strokes)
        key = (count, pending.sample_id if pending is not None else None)
        if key == self.glyph_points:
            return
        self.glyph_points = key
        buffer = io.BytesIO()
        self.render(strokes).save(buffer, format="PNG")
        self.glyph_png = buffer.getvalue()
        self.glyph_version += 1

    def _complete(self, now):
        pending = self.recorder.pending
        if pending is None or pending.sample_id == self.last_sample_id:
            return
        self.last_sample_id = pending.sample_id
        self.review_since = now
        ticket = self.spi.ticket(pending.target_id)
        prediction = self.recognizer.recognize(pending)
        decision = self.spi.submit_prediction(prediction, pending.target_id, ticket)
        model = prediction["models"].get(self.primary_model, {})
        self.result = {
            "sample_id": pending.sample_id,
            "target": pending.target_id,
            "label": model.get("label"),
            "decision_label": model.get("decision_label"),
            "score": model.get("score"),
            "margin": model.get("margin"),
            "accepted": bool(model.get("accepted")),
            "rejection_reason": model.get("rejection_reason"),
            "quality_ok": bool(prediction.get("quality_ok")),
            "quality_reasons": list(prediction.get("quality_reasons", [])),
            "spi_outcome": decision.get("outcome"),
            "spi_reason": decision.get("reason"),
            "spi_bytes": decision.get("hex_bytes"),
            "spi_action": decision.get("action"),
            "unix_time": time.time(),
        }
        self.results = (self.results + [self.result])[-8:]
        if self.event_log is not None:
            self.event_log.write(json.dumps(self.result, ensure_ascii=False) + "\n")
            self.event_log.flush()

    def step(self, frame, captured_at):
        with self.lock:
            if self.closed:
                return self.state
            started = self.clock()
            height, width = frame.shape[:2]
            aspect = width / height
            self.frame_counter += 1
            timestamp_ms = max(int(captured_at * 1000), self.last_ts + 1)
            self.last_ts = timestamp_ms
            faces, face_error = (), None
            if self.face_gate is not None:
                face_state = self.face_gate.process(frame, self.frame_counter, timestamp_ms)
                faces, face_error = face_state.faces, face_state.error
            elif self.plain_faces is not None:
                faces = self.plain_faces.process(frame, self.frame_counter, timestamp_ms).faces
            session_active = getattr(self.session, "active", None) is not None
            need_pose = (self.face_gate is None or self.settings["person"]["always_detect"]
                         or session_active or any(face.eligible for face in faces))
            persons = self.person_detector.detect(frame, timestamp_ms) if need_pose else []
            links = link_faces([FaceBox(face.key, face.bbox) for face in faces], persons,
                               self.min_visibility, self.settings["link"]["face_margin"], aspect)
            grant = self.session.update(int(self.clock() * 1000), faces, links, persons)
            if grant.label != self.last_label:
                self.crop.reset()
                self.hand_lock.clear()
                self.face_memory = []
                self.last_label = grant.label
            hands, selected, hand_reason, crop = [], None, "no_controller", None
            if grant.status == "granted":
                crop = self.crop.update(grant.person.bbox)
                hands = self.hand_detector.detect(frame, crop, captured_at)
                others = [p for p in persons if p is not grant.person]
                own = [f.bbox for f in faces if links.get(f.key, (None, ""))[0] is grant.person]
                own_face = own[0] if len(own) == 1 else None
                foreign = self._foreign_faces(faces, links, grant.person, own_face, captured_at)
                gestures = [self.gesture(hand, aspect) for hand in hands]
                was_locked = self.hand_lock.active
                tracked = self.hand_lock.match(hands, captured_at, aspect)
                busy = self.recorder.state != "READY" or self.controls.key == "start"
                if was_locked and not self.hand_lock.active and self.recorder.state in ("DRAWING", "PEN_UP"):
                    self.recorder.cancel("Mất bàn tay đang viết")
                    self.controls.reset()
                    busy = False
                if self.hand_lock.active and busy:
                    selected = tracked
                    hand_reason = "owner_tracked" if tracked is not None else "hand_missing"
                else:
                    selected, hand_reason, self.hand_info = choose_hand(
                        hands, grant.person, others, self.settings["hand"], aspect, self.min_visibility,
                        own_face=own_face, other_faces=foreign, gestures=gestures, sticky=tracked)
                    if selected is not None:
                        self.hand_lock.set(selected, captured_at, aspect)
                    else:
                        self.hand_lock.clear()
            elif grant.status == "grace":
                hand_reason = "person_briefly_missing"
            now = self.clock()
            fresh = 0 <= now - captured_at <= self.max_frame_age
            authorized = grant.status in ("granted", "grace") and fresh
            if grant.status == "granted" and not fresh:
                hand_reason = "stale_frame"
            point, gesture = None, "MISSING"
            if selected is not None:
                x = float(selected.points[8][0])
                point = ((1.0 - x if self.mirror else x) * aspect, float(selected.points[8][1]))
                point = (min(max(point[0], 0.0), aspect), min(max(point[1], 0.0), 1.0))
                gesture = self.gesture(selected, aspect)
            self.recorder.tick(now)
            if self.recorder.state == "REVIEW" and self.recorder.pending is not None:
                changed = grant.status == "granted" and grant.label != self.recorder.pending.target_id
                expired = self.auto_next and (now - self.review_since) * 1000 >= self.auto_next
                if changed or expired:
                    self.recorder.cancel("Sẵn sàng chữ mới")
                    self.controls.reset()
            observation = self.Observation(
                self.frame_counter, captured_at, now, (width, height), grant.label if authorized else "",
                point, authorized=authorized, owner_verified=selected is not None, gesture=gesture,
                missing_reason="ambiguous_hands" if hand_reason in ("ambiguous_hands", "hand_near_other_person")
                else "hand_missing")
            self.controls.observe(self.recorder, observation)
            if selected is not None:
                self.last_hand_ok = now
            if self.controls.event in ("cancelled", "cancelled_review"):
                self.spi.stop("gesture_cancel")
            else:
                granted = authorized and grant.status == "granted"
                if self.keepalive == "hand":
                    context_ok = granted and selected is not None
                    hold = authorized and not context_ok and now - self.last_hand_ok <= self.hand_grace
                else:
                    context_ok = granted
                    hold = authorized and grant.status == "grace"
                if context_ok:
                    self.spi.observe(grant.label, captured_at, captured_at + self.lease,
                                     authorized=True, owner_verified=True, source=self.source)
                elif not hold:
                    self.spi.observe(None, now, now, authorized=False, owner_verified=False)
            self._complete(now)
            self._glyph()
            finished = self.clock()
            self.times = (self.times + [(finished, finished - started)])[-30:]
            self.view = {"faces": faces, "persons": persons, "links": links, "grant": grant, "hands": hands,
                         "selected": selected, "crop": crop, "mirror": self.mirror,
                         "strokes": [list(s) for s in self.recorder.strokes],
                         "recorder_state": self.recorder.state, "ink": bool(self.controls.ink_active)}
            self.state = self._state(faces, face_error, persons, links, grant, selected, hand_reason, gesture,
                                     (width, height))
            return self.state

    def _state(self, faces, face_error, persons, links, grant, selected, hand_reason, gesture, size):
        fps = None
        if len(self.times) >= 2 and self.times[-1][0] > self.times[0][0]:
            fps = (len(self.times) - 1) / (self.times[-1][0] - self.times[0][0])
        mean_ms = sum(t[1] for t in self.times) / len(self.times) * 1000 if self.times else None
        spi = self.spi.status()
        suppressed = getattr(self.spi.transport, "suppressed", None)
        control = self.controls.status()
        return {
            "ready": True,
            "frame_id": self.frame_counter,
            "frame_size": list(size),
            "fps": fps,
            "processing_ms": mean_ms,
            "face_mode": self.settings["face"]["mode"],
            "face_error": face_error,
            "faces": [{"label": f.label, "identity": f.identity, "reason": f.reason, "eligible": f.eligible,
                       "prompt": f.prompt, "step": f.step,
                       "person_id": getattr(links.get(f.key, (None, ""))[0], "person_id", None),
                       "link": links.get(f.key, (None, "no_person"))[1]} for f in faces],
            "people": [{"person_id": p.person_id, "controller": p is grant.person,
                        "right_wrist": p.right_wrist(self.min_visibility) is not None} for p in persons],
            "controller": {"status": grant.status, "identity": grant.identity, "label": grant.label,
                           "reason": grant.reason, "reason_vi": GRANT_REASONS_VI.get(grant.reason, grant.reason)},
            "hand": {"verified": selected is not None, "reason": hand_reason,
                     "reason_vi": HAND_REASONS_VI.get(hand_reason, hand_reason), "gesture": gesture,
                     "score": float(selected.score) if selected is not None else None,
                     "scale_ratio": self.hand_info.get("scale_ratio"),
                     "pose_confirmed": self.hand_info.get("pose_confirmed"),
                     "min_scale_ratio": self.settings["hand"]["min_scale_ratio"],
                     "wrist_visibility": self.hand_info.get("wrist_visibility") if grant.status == "granted" else None},
            "writing": {"state": self.recorder.state, "hint": control["hint"], "progress": control["progress"],
                        "armed": control["armed"], "ink_active": bool(self.controls.ink_active),
                        "strokes": len(self.recorder.strokes),
                        "points": sum(len(s) for s in self.recorder.strokes),
                        "glyph_version": self.glyph_version},
            "result": self.result,
            "history": self.results[::-1],
            "spi": {"mode": spi["mode"], "physical_output": spi["physical_output"],
                    "mapping_confirmed": spi["mapping_confirmed"], "context_valid": spi["context_valid"],
                    "active_command": spi["active_command"], "fault": spi["fault"], "counts": spi["counts"],
                    "mapping": spi["mapping"], "control": spi["control"], "last_command": spi["last_command"],
                    "last_tx": spi["last_tx"], "events": spi["events"], "keepalive": self.keepalive,
                    "suppressed_control_frames": suppressed},
        }

    def idle(self):
        with self.lock:
            if not self.closed:
                self.recorder.tick(self.clock())

    def action(self, name):
        with self.lock:
            if self.closed:
                return
            if name == "stop":
                self.spi.stop("operator_stop")
                self.recorder.cancel("Đã dừng theo yêu cầu")
                self.controls.reset()
            elif name == "clear":
                self.recorder.cancel("Đã xoá nét")
                self.controls.reset()
            else:
                raise ValueError("Thao tác không hợp lệ")
            self._glyph()

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            try:
                self.spi.close()
            finally:
                for item in (self.hand_detector, self.person_detector, self.face_gate, self.event_log):
                    close = getattr(item, "close", None)
                    if callable(close):
                        try:
                            close()
                        except Exception:
                            pass


def build_engine(settings, spi_real=False):
    face_root, air_root = use_repos(settings)
    from airwrite.collection.core import DrawingRecorder, Observation
    from airwrite.handsfree import HandsFreeControls
    from airwrite.images import render
    from airwrite.protocol import DryTransport, SpiTransport, load_config, word
    from airwrite.recognition import DrawingRecognizer
    from airwrite.spi_engine import SpiEngine
    from airwrite.vision import HandDetector, gesture
    from .face_gate import FaceGate
    from .person import MediaPipePose, PersonDetector

    face_mode = settings["face"]["mode"]
    protocol = load_config(resolve(settings["spi"]["protocol"]))
    if spi_real and face_mode == "off":
        raise ValueError("SPI thật cần xác thực khuôn mặt (face.mode passive hoặc challenge)")
    recognition = json.loads(resolve(settings["writing"]["recognition_config"], air_root).read_text(encoding="utf-8"))
    capture = json.loads(resolve(recognition["capture_config"], air_root).read_text(encoding="utf-8"))
    hand_model = resolve(settings["hand"]["model"])
    pose_model = resolve(settings["person"]["model"])
    for path in (hand_model, pose_model):
        if not path.is_file():
            raise ValueError(f"Thiếu file model {path}. Hãy chạy: python tools/download_models.py")
    specifications = []
    for model in recognition["models"]:
        spec = dict(model)
        spec["checkpoint"] = str(resolve(model["checkpoint"], air_root))
        spec["calibration"] = str(resolve(model["calibration"], air_root))
        specifications.append(spec)
    device, threads = recognition.get("device", "cpu"), recognition.get("threads", 2)

    def classifier_factory(spec):
        import torch
        from airwrite.model import Classifier
        torch.set_num_threads(threads)
        return Classifier(spec["checkpoint"], spec["calibration"], device, require_confirmed=spi_real)

    recognizer = DrawingRecognizer(specifications, device, threads, classifier_factory)
    primary = recognition["primary_model"]
    handsfree = {**recognition.get("handsfree", {}), **settings["writing"]["handsfree"]}
    controls = HandsFreeControls(handsfree)
    recorder_config = dict(capture["recorder"])
    if "recognition_min_points" in recognition:
        recorder_config["min_points"] = recognition["recognition_min_points"]
    recorder = DrawingRecorder(recorder_config, protocol["runtime"]["max_frame_age_ms"],
                               controls.c["tracking_bridge_ms"], controls.c["tracking_bridge_distance"])
    face_gate = None if face_mode == "off" else FaceGate(face_root, settings["face"])
    plain_faces = None
    yunet = face_root / "models" / "public_models" / "face_detection_yunet_2023mar.onnx"
    if face_gate is None and yunet.is_file():
        from .plain_faces import PlainFaceDetector
        plain_faces = PlainFaceDetector(yunet)
    person = settings["person"]
    pose = MediaPipePose(pose_model, person["max_people"], person["min_detection_confidence"],
                         person["min_presence_confidence"], person["min_tracking_confidence"])
    person_detector = PersonDetector(pose, person)
    hand_detector = HandDetector(hand_model)
    transport = SpiTransport(protocol) if spi_real else DryTransport(verbose=False, history_limit=256)
    if settings["spi"]["keepalive"] == "off":
        transport = CommandOnlyTransport(transport, {word(v["hex"]) for v in protocol["commands"].values()})
    journal = resolve(settings["spi"]["journal_directory"]) / ("hardware.sqlite3" if spi_real else "dry_run.sqlite3")
    spi = SpiEngine(protocol, transport, journal, primary_model=primary, mode="spi" if spi_real else "dry_run")
    log_path = resolve("runs/events.jsonl")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    return SystemEngine(settings, face_gate=face_gate, person_detector=person_detector,
                        hand_detector=hand_detector, gesture=gesture, controls=controls, recorder=recorder,
                        recognizer=recognizer, spi=spi, primary_model=primary, observation_type=Observation,
                        render=render, event_log=open(log_path, "a", encoding="utf-8"), plain_faces=plain_faces)
