import json
import threading
import urllib.error
import urllib.request

import numpy as np

from helpers import Clock, FakeFaceGate, FakePose, face, pose, settings

FRAME = np.zeros((480, 640, 3), np.uint8)


def test_team_provider_returns_airwrite_target_context(repos):
    from airwrite.protocol import load_config
    from tonghop.person import PersonDetector
    from tonghop.provider import TeamProvider
    from tonghop.settings import ROOT
    protocol = load_config(ROOT / "config/spi_protocol.json")
    config = settings()
    faces, poses, clock = FakeFaceGate(), FakePose(), Clock()
    provider = TeamProvider(protocol, settings=config, face_gate=faces,
                            person_detector=PersonDetector(poses, config["person"]), clock=clock)
    assert provider.process(FRAME, 1, clock.now) is None
    faces.faces = (face(center=(0.5, 0.25)),)
    poses.poses = [pose(center_x=0.5, right_wrist=(0.33, 0.45))]
    clock.now += 0.05
    target = provider.process(FRAME, 2, clock.now)
    assert target.track_id == "xuan_huan#1" and target.right_wrist == (0.33, 0.45)
    assert target.usable(2, clock.now, clock.now + 0.02, protocol)
    assert not target.usable(3, clock.now, clock.now + 0.02, protocol)
    faces.faces = (face(center=(0.5, 0.25), label="SPOOF", identity="UNKNOWN"),)
    clock.now += 0.05
    assert provider.process(FRAME, 3, clock.now) is None


def test_web_server_is_local_only_and_guards_actions():
    from tonghop.server import make_server

    class Engine:
        glyph_png = b"\x89PNG"
        actions = []

        def action(self, name):
            if name not in ("stop", "clear"):
                raise ValueError("bad")
            self.actions.append(name)

    class Runtime:
        engine, key, running = Engine(), "secret", False

        def state(self):
            return {"ready": False, "key": self.key}

    runtime = Runtime()
    server = make_server(runtime, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"

    def call(path, data=None, headers=None):
        request = urllib.request.Request(base + path, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    try:
        assert call("/")[0] == 200 and b"<!doctype html>" in call("/")[1]
        assert json.loads(call("/api/state")[1])["key"] == "secret"
        assert call("/api/glyph.png")[1] == b"\x89PNG"
        assert call("/nothing")[0] == 404
        assert call("/api/state", headers={"Host": "evil.example"})[0] == 403
        body = json.dumps({"action": "stop"}).encode()
        assert call("/api/action", body, {"Content-Type": "application/json"})[0] == 403
        assert call("/api/action", body, {"Content-Type": "application/json", "X-Tonghop-Key": "secret"})[0] == 200
        bad = json.dumps({"action": "rm"}).encode()
        assert call("/api/action", bad, {"Content-Type": "application/json", "X-Tonghop-Key": "secret"})[0] == 400
        assert runtime.engine.actions == ["stop"]
    finally:
        server.shutdown()
        server.server_close()
