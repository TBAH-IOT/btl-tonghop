from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Grant:
    status: str
    label: str
    identity: str
    person: object = None
    reason: str = ""


class AuthSession:
    def __init__(self, reverify_ms=2500, person_gap_ms=400, preferred_member=None, max_session_ms=None):
        self.reverify_ms = reverify_ms
        self.person_gap_ms = person_gap_ms
        self.preferred_member = preferred_member
        self.max_session_ms = max_session_ms
        self.active = None
        self.last_reason = "no_verified_member"
        self.revoked_ms = None
        self.now_ms = 0
        self.serial = 0

    def revoke(self, reason):
        self.active = None
        self.last_reason = reason
        self.revoked_ms = self.now_ms

    def _acquire(self, now_ms, faces, links):
        candidates = []
        for face in faces:
            person = links.get(face.key, (None, ""))[0]
            if not face.eligible or person is None:
                continue
            if self.preferred_member and face.identity != self.preferred_member:
                continue
            candidates.append((face.area, face, person))
        if not candidates:
            if any(face.eligible for face in faces):
                self.last_reason = "verified_face_not_linked_to_person"
            elif self.revoked_ms is None or now_ms - self.revoked_ms > 3000:
                self.last_reason = "no_verified_member"
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        _, face, person = candidates[0]
        self.serial += 1
        self.active = {"identity": face.identity, "person_id": person.person_id, "serial": self.serial,
                       "started_ms": now_ms, "last_true_ms": now_ms, "last_seen_ms": now_ms}
        self.last_reason = "ok"
        return person

    def _label(self):
        return f"{self.active['identity']}#{self.active['serial']}"

    def update(self, now_ms, faces, links, persons):
        self.now_ms = now_ms
        if self.active is not None:
            session = self.active
            person = next((p for p in persons if p.person_id == session["person_id"]), None)
            if person is None:
                if now_ms - session["last_seen_ms"] > self.person_gap_ms:
                    self.revoke("person_lost")
                else:
                    return Grant("grace", self._label(), session["identity"], None, "person_briefly_missing")
            else:
                session["last_seen_ms"] = now_ms
                linked = [face for face in faces if links.get(face.key, (None, ""))[0] is person]
                elsewhere = [face for face in faces if face.eligible and face.identity == session["identity"]
                             and links.get(face.key, (None, ""))[0] not in (None, person)]
                if any(face.label in ("SPOOF", "FALSE") for face in linked):
                    self.revoke("face_rejected")
                elif any(face.eligible and face.identity != session["identity"] for face in linked):
                    self.revoke("identity_changed")
                elif elsewhere:
                    self.revoke("identity_moved")
                else:
                    if any(face.eligible and face.identity == session["identity"] for face in linked):
                        session["last_true_ms"] = now_ms
                    if self.reverify_ms is not None and now_ms - session["last_true_ms"] > self.reverify_ms:
                        self.revoke("face_not_reverified")
                    elif self.max_session_ms is not None and now_ms - session["started_ms"] > self.max_session_ms:
                        self.revoke("session_expired")
                    else:
                        return Grant("granted", self._label(), session["identity"], person, "ok")
        person = self._acquire(now_ms, faces, links)
        if person is None:
            return Grant("none", "", "", None, self.last_reason)
        return Grant("granted", self._label(), self.active["identity"], person, "ok")


class DemoSession:
    def __init__(self, person_gap_ms=400):
        self.person_gap_ms = person_gap_ms
        self.person_id = None
        self.last_seen_ms = 0
        self.serial = 0

    def revoke(self, reason):
        self.person_id = None

    def update(self, now_ms, faces, links, persons):
        person = next((p for p in persons if p.person_id == self.person_id), None)
        if person is None and self.person_id is not None and now_ms - self.last_seen_ms <= self.person_gap_ms:
            return Grant("grace", f"DEMO#{self.serial}", "DEMO", None, "person_briefly_missing")
        if person is None:
            if not persons:
                self.person_id = None
                return Grant("none", "", "", None, "no_person")
            person = max(persons, key=lambda p: (p.bbox[2] - p.bbox[0]) * (p.bbox[3] - p.bbox[1]))
            self.person_id = person.person_id
            self.serial += 1
        self.last_seen_ms = now_ms
        return Grant("granted", f"DEMO#{self.serial}", "DEMO", person, "demo_no_face_auth")
