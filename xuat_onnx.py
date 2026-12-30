import argparse
import hashlib
import sys
from pathlib import Path

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--airwrite", default="external/airwrite-ai-spi")
    ap.add_argument("--checkpoint", default="models/experiments/personalized_v5/classifier.pt")
    ap.add_argument("--calibration", default="models/experiments/personalized_v5/calibration.json")
    args = ap.parse_args()
    root = Path(args.airwrite).resolve()
    sys.path.insert(0, str(root))
    import torch
    import torch.nn.functional as F
    from airwrite.model import Classifier

    ckpt = root / args.checkpoint
    cal = root / args.calibration
    clf = Classifier(str(ckpt), str(cal), "cpu")
    state = torch.load(str(ckpt), map_location="cpu", weights_only=True)
    model = clf.model
    sg = clf.personal_layer.sg.model if clf.personal_layer is not None and clf.personal_layer.sg is not None else None

    class Khoi(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.m = model
            self.sg = sg

        def forward(self, x):
            f = self.m.avgpool(self.m.features(x)).flatten(1)
            logits = self.m.classifier(f)
            if self.sg is None:
                return f, logits, torch.zeros(1, 3)
            return f, logits, self.sg(f).softmax(1)

    khoi = Khoi().eval()
    out = ckpt.with_suffix(".onnx")
    x = torch.zeros(1, 3, 224, 224)
    kw = dict(input_names=["x"], output_names=["features", "logits", "sg_prob"], opset_version=13)
    try:
        torch.onnx.export(khoi, x, str(out), dynamo=False, **kw)
    except TypeError:
        torch.onnx.export(khoi, x, str(out), **kw)

    meta = {
        "classes": np.array(state["classes"]),
        "render_version": np.array(state["render_version"]),
        "smoke_test": np.array(bool(state.get("smoke_test", False))),
        "source_sha256": np.array(hashlib.sha256(ckpt.read_bytes()).hexdigest()),
        "has_personal": np.array(clf.personal_layer is not None),
    }
    p = clf.personal_layer
    if p is not None:
        meta.update({
            "known": p.known.numpy(), "unknown": p.unknown.numpy(), "personal": p.personal.numpy(),
            "labels": p.labels.numpy(), "personal_labels": p.personal_labels.numpy(),
            "radii": p.radii.numpy(), "amplitudes": p.amplitudes.numpy(),
            "max_distance": p.max_distance.numpy(), "ratio": np.array(p.ratio),
            "aggregation": np.array(p.aggregation), "has_sg": np.array(p.sg is not None),
            "sg_threshold": np.array(p.sg.threshold if p.sg is not None else 1.0),
        })
    np.savez(str(ckpt.with_name(ckpt.stem + "_personal.npz")), **meta)
    print("Da xuat:", out, "va", ckpt.with_name(ckpt.stem + "_personal.npz"))


if __name__ == "__main__":
    main()
