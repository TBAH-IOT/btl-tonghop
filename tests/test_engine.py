import numpy as np
import pytest

from helpers import Clock, FakeClassifier, FakeFaceGate, FakeHands, FakePose, face, hand, pose, settings

FRAME = np.zeros((480, 640, 3), np.uint8)
STEP = 0.05
WRIST = (0.33, 0.45)


class Rig:
    def __init__(self, repos, tmp_path, classifier=None, face_mode="passive", **overrides):
        from airwrite.collection.core import DrawingRecorder, Observation
        from airwrite.handsfree import HandsFreeControls
        from airwrite.images import render
        from airwrite.protocol import DryTransport, load_config, word
        from airwrite.recognition import DrawingRecognizer
        from airwrite.spi_engine import SpiEngine
        from tonghop.engine import CommandOnlyTransport, SystemEngine
        from tonghop.person import PersonDetector
        from tonghop.settings import ROOT
        self.settings = settings(**overrides)
        self.settings["face"]["mode"] = face_mode
        self.clock = Clock()
        protocol = load_config(ROOT / "config/spi_protocol.json")
        self.wire = DryTransport(verbose=False)
        transport = self.wire
        if self.settings["spi"]["keepalive"] == "off":
            transport = CommandOnlyTransport(self.wire, {word(v["hex"]) for v in protocol["commands"].values()})
        self.spi = SpiEngine(protocol, transport, tmp_path / "spi.sqlite3", primary_model="m",
                             clock=self.clock, background=False)
        self.classifier = classifier or FakeClassifier()
        recognizer = DrawingRecognizer([{"id": "m", "name": "test"}], classifier_factory=lambda spec: self.classifier)
        controls = HandsFreeControls({"max_frame_gap_ms": 400})
        recorder = DrawingRecorder({"min_points": 8, "min_duration_ms": 250, "max_duration_ms": 10000,
                                    "max_hand_gap_ms": 500, "min_extent": 0.04, "min_path": 0.08,
                                    "max_jump": 0.15, "smooth_alpha": 0.45}, 500,
                                   controls.c["tracking_bridge_ms"], controls.c["tracking_bridge_distance"])
        self.faces = FakeFaceGate() if face_mode != "off" else None
        self.plain = FakeFaceGate() if face_mode == "off" else None
        self.pose, self.hands = FakePose(), FakeHands()
        self.engine = SystemEngine(
            self.settings, face_gate=self.faces, person_detector=PersonDetector(self.pose, self.settings["person"]),
            hand_detector=self.hands, gesture=lambda h, aspect: h.pose, controls=controls, recorder=recorder,
            recognizer=recognizer, spi=self.spi, primary_model="m", observation_type=Observation, render=render,
            clock=self.clock, plain_faces=self.plain)

    def frame(self, hands=()):
        self.hands.hands = list(hands)
        self.clock.now += STEP
        state = self.engine.step(FRAME, self.clock.now - 0.01)
        self.spi.tick()
        return state

    def member(self, wrist=WRIST):
        if self.faces is not None:
            self.faces.faces = (face(center=(0.5, 0.25)),)
        self.pose.poses = [pose(center_x=0.5, head_y=0.25, right_wrist=wrist)]

    def write(self, wrist=WRIST):
        tip = (wrist[0], wrist[1] - 0.1)
        for _ in range(18):
            state = self.frame([hand(wrist, tip)])
        assert state["writing"]["state"] == "DRAWING"
        for i in range(24):
            tip = (wrist[0] + 0.004 * i, wrist[1] - 0.1 - 0.008 * i)
            self.frame([hand(wrist, tip)])
        for _ in range(16):
            state = self.frame([hand(wrist, tip, pose_name="FINISH")])
        return state

    def codes(self):
        return [packet.hex().upper() for packet in self.wire.sent]


def test_verified_member_writes_letter_and_two_bytes_go_out(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    state = rig.write()
    assert state["writing"]["state"] == "REVIEW"
    assert state["result"]["accepted"] and state["result"]["label"] == "S"
    assert state["result"]["spi_outcome"] == "simulated" and state["result"]["spi_bytes"] == "E0 34"
    assert rig.codes()[0] == "0000" and rig.codes().count("E034") == 1
    assert "A55A" in rig.codes()
    assert state["controller"]["identity"] == "xuan_huan" and state["hand"]["verified"]
    assert rig.hands.calls, "hand model must only run inside the controller box"
    for _ in range(40):
        rig.frame([hand(WRIST, pose_name="OPEN")])
    assert rig.codes().count("E034") == 1


def test_strokes_are_mirrored_to_the_writer_view(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    rig.write()
    xs = [p[0] for stroke in rig.engine.recorder.pending.strokes for p in stroke]
    assert xs[-1] < xs[0]


def test_rejected_letter_sends_no_command(repos, tmp_path):
    rig = Rig(repos, tmp_path, classifier=FakeClassifier("UNKNOWN", 0.6, accepted=False))
    rig.member()
    state = rig.write()
    assert not state["result"]["accepted"] and state["result"]["spi_outcome"] == "rejected"
    assert set(rig.codes()) <= {"0000", "A55A"}


def test_outsider_hand_cannot_write_while_member_stands_still(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.faces.faces = (face(key=(1, 0), center=(0.25, 0.25)),
                       face(key=(2, 0), center=(0.75, 0.25), label="FALSE", identity="UNKNOWN"))
    rig.pose.poses = [pose(center_x=0.25, right_wrist=(0.08, 0.7)), pose(center_x=0.75, right_wrist=(0.55, 0.4))]
    for i in range(70):
        state = rig.frame([hand((0.55, 0.41), (0.55 + 0.003 * i, 0.31))])
    assert state["controller"]["identity"] == "xuan_huan"
    assert not state["hand"]["verified"] and state["writing"]["state"] == "READY"
    assert state["result"] is None and set(rig.codes()) <= {"0000", "A55A"}


def test_nonmember_alone_gets_nothing(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.faces.faces = (face(center=(0.5, 0.25), label="FALSE", identity="UNKNOWN"),)
    rig.pose.poses = [pose(center_x=0.5, right_wrist=WRIST)]
    for _ in range(40):
        state = rig.frame([hand(WRIST)])
    assert state["controller"]["status"] == "none" and not rig.hands.calls
    assert rig.codes() == ["0000"]


def test_leaving_the_frame_cancels_writing_and_stops_motor(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    rig.write()
    assert rig.spi.status()["active_command"]
    rig.faces.faces, rig.pose.poses = (), []
    for _ in range(20):
        state = rig.frame()
    assert state["controller"]["status"] == "none"
    assert not rig.spi.status()["active_command"] and rig.codes()[-1] == "0000"


def test_spoof_during_writing_discards_the_drawing(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    tip = (WRIST[0], WRIST[1] - 0.1)
    for _ in range(18):
        state = rig.frame([hand(WRIST, tip)])
    assert state["writing"]["state"] == "DRAWING"
    rig.faces.faces = (face(center=(0.5, 0.25), label="SPOOF", identity="UNKNOWN"),)
    state = rig.frame([hand(WRIST, tip)])
    assert state["controller"]["reason"] == "face_rejected" and state["writing"]["state"] == "READY"


def test_keepalive_hand_stops_when_the_hand_drops(repos, tmp_path):
    rig = Rig(repos, tmp_path, spi={"keepalive": "hand"})
    rig.member()
    rig.write()
    assert rig.spi.status()["active_command"]
    for _ in range(20):
        rig.frame()
    assert not rig.spi.status()["active_command"] and rig.codes()[-1] == "0000"


def test_keepalive_person_keeps_running_without_the_hand(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    rig.write()
    for _ in range(20):
        rig.frame()
    assert rig.spi.status()["active_command"] and rig.codes()[-1] == "A55A"


def test_keepalive_off_puts_only_letter_codes_on_the_wire(repos, tmp_path):
    rig = Rig(repos, tmp_path, spi={"keepalive": "off"})
    rig.member()
    state = rig.write()
    assert rig.codes() == ["E034"] and state["spi"]["suppressed_control_frames"] > 0


def test_cancel_gesture_sends_stop(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    rig.write()
    for _ in range(20):
        rig.frame([hand(WRIST, pose_name="CANCEL")])
    assert not rig.spi.status()["active_command"] and "0000" in rig.codes()[1:]


def test_demo_mode_works_without_faces(repos, tmp_path):
    rig = Rig(repos, tmp_path, face_mode="off")
    rig.member()
    state = rig.write()
    assert state["controller"]["identity"] == "DEMO" and state["result"]["spi_bytes"] == "E0 34"


def test_review_returns_to_ready_automatically(repos, tmp_path):
    rig = Rig(repos, tmp_path, writing={"review_auto_next_ms": 1000})
    rig.member()
    assert rig.write()["writing"]["state"] == "REVIEW"
    for _ in range(25):
        state = rig.frame([hand(WRIST, pose_name="OTHER")])
    assert state["writing"]["state"] == "READY"


def test_stale_frames_never_authorize(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    rig.clock.now += 5
    state = rig.engine.step(FRAME, rig.clock.now - 2.0)
    assert state["hand"]["reason"] == "stale_frame" and not state["spi"]["context_valid"]


def test_operator_stop_and_overlay(repos, tmp_path):
    from tonghop.overlay import draw
    rig = Rig(repos, tmp_path)
    rig.member()
    rig.write()
    image = draw(FRAME, rig.engine.view)
    assert image.shape == FRAME.shape and image.any()
    assert rig.engine.glyph_png[:4] == b"\x89PNG"
    rig.engine.action("stop")
    assert rig.codes()[-1] == "0000" and rig.engine.recorder.state == "READY"
    with pytest.raises(ValueError):
        rig.engine.action("format-disk")


def test_person_behind_cannot_write_when_only_the_front_person_has_a_pose(repos, tmp_path):
    for mode in ("passive", "off"):
        rig = Rig(repos, tmp_path / mode, face_mode=mode)
        front = face(key=(1, 0), center=(0.35, 0.3), size=0.11)
        back = face(key=(2, 0), center=(0.67, 0.37), size=0.06, label="FALSE", identity="UNKNOWN")
        (rig.faces or rig.plain).faces = (front, back)
        rig.pose.poses = [pose(center_x=0.35, head_y=0.3, size=0.2, right_wrist=(0.72, 0.38))]
        for i in range(80):
            state = rig.frame([hand((0.72, 0.38), (0.70 + 0.002 * i, 0.26), palm=0.085)])
        assert state["controller"]["status"] == "granted"
        assert not state["hand"]["verified"]
        assert state["hand"]["reason"] in ("hand_too_small_for_controller", "hand_matches_other_face")
        assert state["writing"]["state"] == "READY" and state["result"] is None
        assert set(rig.codes()) <= {"0000", "A55A"}


def test_another_hand_entering_does_not_break_the_stroke(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    tip = (WRIST[0], WRIST[1] - 0.1)
    for _ in range(18):
        state = rig.frame([hand(WRIST, tip)])
    assert state["writing"]["state"] == "DRAWING"
    for i in range(24):
        tip = (WRIST[0] + 0.004 * i, WRIST[1] - 0.1 - 0.008 * i)
        state = rig.frame([hand((0.62, 0.55), (0.62, 0.45)), hand(WRIST, tip)])
        assert state["writing"]["state"] == "DRAWING" and state["hand"]["reason"] == "owner_tracked"
    assert state["writing"]["strokes"] == 1
    for _ in range(16):
        state = rig.frame([hand((0.62, 0.55), pose_name="OPEN"), hand(WRIST, tip, pose_name="FINISH")])
    assert state["result"]["accepted"] and state["result"]["spi_bytes"] == "E0 34"


def test_front_person_writes_while_pose_points_at_the_hand_behind(repos, tmp_path):
    rig = Rig(repos, tmp_path, face_mode="off")
    rig.plain.faces = (face(key=(1, 0), center=(0.35, 0.3), size=0.085),)
    rig.pose.poses = [pose(center_x=0.35, head_y=0.3, size=0.2, right_wrist=(0.72, 0.38))]
    behind = hand((0.72, 0.38), palm=0.094, pose_name="OPEN")
    own_wrist = (0.55, 0.78)
    tip = (0.55, 0.62)
    for _ in range(18):
        state = rig.frame([behind, hand(own_wrist, tip, palm=0.11)])
    assert state["writing"]["state"] == "DRAWING"
    for i in range(24):
        tip = (0.55 + 0.004 * i, 0.62 - 0.008 * i)
        rig.frame([behind, hand(own_wrist, tip, palm=0.11)])
    for _ in range(16):
        state = rig.frame([behind, hand(own_wrist, tip, palm=0.11, pose_name="FINISH")])
    assert state["result"]["accepted"] and rig.codes().count("E034") == 1


def test_hand_behind_alone_cannot_start_even_when_pose_points_at_it(repos, tmp_path):
    rig = Rig(repos, tmp_path, face_mode="off")
    rig.plain.faces = (face(key=(1, 0), center=(0.35, 0.3), size=0.11),)
    rig.pose.poses = [pose(center_x=0.35, head_y=0.3, size=0.2, right_wrist=(0.72, 0.38))]
    for i in range(80):
        state = rig.frame([hand((0.72, 0.38), (0.70 + 0.002 * i, 0.26), palm=0.094)])
    assert not state["hand"]["verified"] and state["writing"]["state"] == "READY" and state["result"] is None


def test_losing_the_locked_hand_discards_the_stroke_instead_of_handing_it_over(repos, tmp_path):
    rig = Rig(repos, tmp_path)
    rig.member()
    tip = (WRIST[0], WRIST[1] - 0.1)
    for _ in range(18):
        state = rig.frame([hand(WRIST, tip)])
    assert state["writing"]["state"] == "DRAWING"
    for _ in range(14):
        state = rig.frame([hand((0.62, 0.55), (0.62, 0.45))])
    assert state["writing"]["state"] == "READY" and state["result"] is None
