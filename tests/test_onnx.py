import json
import sys

import numpy as np
import pytest

from tonghop.settings import ROOT


@pytest.fixture
def model_paths(repos):
    pytest.importorskip("onnxruntime")
    root = repos[1] / "models" / "experiments" / "personalized_v5"
    return root / "classifier.pt", root / "calibration.json"


def test_onnx_matches_all_reference_strokes_without_loading_torch(model_paths):
    from airwrite.images import render
    from phan_loai_onnx import OnnxClassifier
    classifier = OnnxClassifier(*model_paths)
    samples = json.loads((ROOT / "mau_chuan.json").read_text(encoding="utf-8"))
    assert len(samples) == 36
    for sample in samples:
        result = classifier.predict(render(sample["strokes"]), include_probabilities=True)
        assert result["label"] == sample["label"]
        assert result["decision_label"] == sample["decision_label"]
        assert result["score"] == pytest.approx(sample["score"], abs=2e-4)
        assert sum(result["probabilities"].values()) == pytest.approx(1.0)
    assert "torch" not in sys.modules


def test_onnx_rejects_unconfirmed_deployment(model_paths):
    from phan_loai_onnx import OnnxClassifier
    with pytest.raises(ValueError, match="real air-writing"):
        OnnxClassifier(*model_paths, require_confirmed=True)


def test_small_model_cannot_drive_real_spi(model_paths):
    from phan_loai_onnx import OnnxClassifier
    with pytest.raises(ValueError, match="SPI"):
        OnnxClassifier(*model_paths, require_confirmed=True, nho=True)


def test_onnx_rejects_calibration_for_another_checkpoint(model_paths, tmp_path):
    from phan_loai_onnx import OnnxClassifier
    calibration = json.loads(model_paths[1].read_text(encoding="utf-8"))
    calibration["checkpoint_sha256"] = "0" * 64
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(calibration), encoding="utf-8")
    with pytest.raises(ValueError, match="different classifier"):
        OnnxClassifier(model_paths[0], path)


def test_onnx_rejects_changed_pytorch_checkpoint(model_paths, tmp_path):
    from phan_loai_onnx import OnnxClassifier
    checkpoint = tmp_path / "personalized_v5" / "classifier.pt"
    checkpoint.parent.mkdir()
    checkpoint.write_bytes(b"changed checkpoint")
    with pytest.raises(ValueError, match="classifier.pt da doi"):
        OnnxClassifier(checkpoint, model_paths[1])


def test_smoke_checkpoint_cannot_drive_real_spi(model_paths, tmp_path):
    from airwrite.images import RENDER_VERSION
    from phan_loai_onnx import OnnxClassifier
    checkpoint = tmp_path / "classifier.pt"
    checkpoint.with_suffix(".onnx").touch()
    np.savez(tmp_path / "classifier_personal.npz",
             classes=np.array(["S", "G", "R", "T", "UNKNOWN"]),
             render_version=np.array(RENDER_VERSION), source_sha256=np.array("test"),
             smoke_test=np.array(True))
    calibration = tmp_path / "calibration.json"
    calibration.write_text(json.dumps({"checkpoint_sha256": "test", "deployment_confirmed": True}), encoding="utf-8")
    with pytest.raises(ValueError, match="smoke-test"):
        OnnxClassifier(checkpoint, calibration, require_confirmed=True)
