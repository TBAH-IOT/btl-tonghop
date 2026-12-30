"""Source parity and current-verdict boundary; no camera or physical accuracy claims."""
import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from tonghop.settings import ROOT


def test_vendored_face_files_match_published_manifest():
    manifest = json.loads((ROOT / "BTL_AI_SOURCE.json").read_text())
    assert manifest["private_gallery_included"] is False
    for item in manifest["files"]:
        path = ROOT / "external/BTL-AI" / item["path"]
        assert path.is_file(), item["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"], item["path"]


@pytest.mark.parametrize("current_label", ["FALSE", "SPOOF", "UNKNOWN", "PENDING"])
def test_face_gate_cannot_reuse_previous_true_for_current_rejection(repos, monkeypatch, current_label):
    from src.config import load_config
    from src.core.types import FaceAnalysis, FaceTrack, TrackIdentity, TrackVerdict
    from src.vision import crowd_verdict
    from tonghop.face_gate import FaceGate

    config = load_config(repos[0] / "config/crowd_auth.yaml")
    member = config.recognition.allowed_member_ids[0]
    track = FaceTrack(1, (100, 100, 200, 230), .99, "GOOD", (), 1000)
    identity = TrackIdentity(1, 0, member, .99, "MATCHED", 5)
    analysis = FaceAnalysis((), (track,), (identity,), stage=4)
    results = iter(("TRUE", current_label))
    monkeypatch.setattr(crowd_verdict, "classify_frame", lambda *args, **kwargs:
                        (TrackVerdict(1, 0, next(results), member, "RECORDED_CURRENT_EVIDENCE"),))
    gate = object.__new__(FaceGate)
    gate.mode, gate.config, gate.policy, gate.isolate = "passive", config, None, True
    gate.clock_ms = lambda: 1010
    gate.pipeline = SimpleNamespace(process=lambda frame: analysis)
    image = np.zeros((480, 640, 3), np.uint8)
    first = gate.process(image, 1, 1000)
    second = gate.process(image, 2, 1001)
    assert first.error is None and first.faces[0].eligible
    assert second.error is None and not second.faces[0].eligible
    assert second.faces[0].label == current_label
