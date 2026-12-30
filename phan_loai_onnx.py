import hashlib
import json
from pathlib import Path

import numpy as np

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1, 3, 1, 1)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1, 3, 1, 1)


def softmax(x):
    e = np.exp(x - x.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def logsumexp(x):
    m = x.max(axis=1, keepdims=True)
    return (m + np.log(np.exp(x - m).sum(axis=1, keepdims=True)))[:, 0]


def top2(p):
    idx = np.argsort(-p, axis=1, kind="stable")[:, :2]
    return np.take_along_axis(p, idx, axis=1), idx


def onnx_paths(checkpoint):
    ckpt = Path(checkpoint)
    paths = ckpt.with_suffix(".onnx"), ckpt.with_name(ckpt.stem + "_personal.npz")
    if all(p.is_file() for p in paths):
        return paths
    # The upstream repo is ignored by Git; ship the exported models here instead.
    bundled = Path(__file__).resolve().parent / "models" / "jetson" / ckpt.parent.name
    return bundled / paths[0].name, bundled / paths[1].name


class OnnxClassifier:
    def __init__(self, checkpoint, calibration, device="cpu", require_confirmed=False, threads=2, nho=False):
        import onnxruntime as ort
        onnx_file, npz_file = onnx_paths(checkpoint)
        self.size = 112 if nho else 224
        if nho:
            if require_confirmed:
                raise ValueError("Ban chu thu nho chua duoc nghiem thu, khong dung voi SPI that")
            onnx_file = onnx_file.with_name(onnx_file.stem + "_nho.onnx")
        with np.load(str(npz_file), allow_pickle=False) as archive:
            d = {key: archive[key] for key in archive.files}
        self.classes = [str(c) for c in d["classes"]]
        if self.classes != ["S", "G", "R", "T", "UNKNOWN"]:
            raise ValueError("Class order does not match this engine")
        from airwrite.images import RENDER_VERSION
        if str(d["render_version"]) != RENDER_VERSION:
            raise ValueError("Preprocessing does not match this engine")
        self.calibration = json.loads(Path(calibration).read_text(encoding="utf-8"))
        c = self.calibration
        if c["checkpoint_sha256"] != str(d["source_sha256"]):
            raise ValueError("Calibration belongs to a different classifier; chay lai xuat_onnx.py")
        if Path(checkpoint).exists() and hashlib.sha256(Path(checkpoint).read_bytes()).hexdigest() != str(d["source_sha256"]):
            raise ValueError("classifier.pt da doi; chay lai xuat_onnx.py")
        if require_confirmed and c.get("deployment_confirmed") is not True:
            raise ValueError("Evaluate/calibrate on real air-writing validation data before live SPI")
        if require_confirmed and bool(d["smoke_test"]):
            raise ValueError("A synthetic/smoke-test checkpoint cannot drive real SPI")
        if not (0 <= c["threshold"] <= 1 and 0 <= c["margin"] <= 1):
            raise ValueError("Invalid acceptance thresholds")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(onnx_file), opts, providers=["CPUExecutionProvider"])
        self.personal = bool(d["has_personal"])
        if self.personal:
            self.known = d["known"].astype(np.float32)
            self.unknown = d["unknown"].astype(np.float32)
            self.protos = d["personal"].astype(np.float32)
            self.labels = d["labels"].astype(np.int64)
            self.personal_labels = d["personal_labels"].astype(np.int64)
            self.radii = d["radii"].astype(np.float32)
            self.amplitudes = d["amplitudes"].astype(np.float32)
            self.max_distance = d["max_distance"].astype(np.float32)
            self.ratio = float(d["ratio"])
            self.aggregation = str(d["aggregation"])
            self.has_sg = bool(d["has_sg"])
            self.sg_threshold = float(d["sg_threshold"])
            self.known_by_label = [self.known[self.labels == k] for k in range(4)]

    def _prepare(self, image):
        from PIL import Image
        img = image.convert("RGB")
        if img.size != (224, 224):
            img = img.resize((224, 224), Image.BILINEAR)
        anh = np.asarray(img)
        if self.size != 224:
            import cv2
            anh = cv2.resize(anh, (self.size, self.size), interpolation=cv2.INTER_AREA)
        x = anh.astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        return ((x - MEAN) / STD).astype(np.float32)

    def _propose(self, logits, probs, blocked):
        values = probs.max(axis=1)
        labels = probs.argmax(axis=1)
        parent = logits.argmax(axis=1)
        allowed = (labels < 2) & (values >= self.sg_threshold) & ((parent == 0) | (parent == 1) | (parent == 4))
        allowed &= ~blocked
        proposed = logits.copy()
        for label in (0, 1):
            sel = allowed & (labels == label)
            if not sel.any():
                continue
            others = logits[sel].copy()
            others[:, label] = -np.inf
            p = np.clip(values[sel], 1e-6, 1 - 1e-6)
            evidence = logsumexp(others) + np.log(p / (1 - p))
            proposed[sel, label] = np.maximum(logits[sel, label], evidence)
        return proposed, allowed

    def _apply(self, logits, features, sg_prob):
        norm = np.maximum(np.linalg.norm(features, axis=1, keepdims=True), 1e-12)
        n = (features / norm).astype(np.float32)
        dist = np.maximum(1 - n @ self.protos.T, 0)
        hits = dist <= self.radii
        influence = np.exp(-0.5 * (dist / self.radii) ** 2) * hits
        adjusted = logits.copy()
        if self.aggregation == "max_per_class":
            for label in np.unique(self.personal_labels).tolist():
                cols = self.personal_labels == label
                adjusted[:, label] += (influence[:, cols] * self.amplitudes[cols]).max(axis=1)
        else:
            for j, label in enumerate(self.personal_labels.tolist()):
                adjusted[:, label] += influence[:, j] * self.amplitudes[j]
        sg_hit = np.zeros(len(features), dtype=bool)
        if self.has_sg:
            v, i = top2(softmax(adjusted))
            blocked = hits.any(axis=1) & (i[:, 0] < 2) & (v[:, 0] >= .95) & ((v[:, 0] - v[:, 1]) >= .9)
            proposal, sg_hit = self._propose(logits, sg_prob, blocked)
            adjusted[:, :2] = np.maximum(adjusted[:, :2], proposal[:, :2])
        known_distance = np.stack([np.maximum(1 - n @ k.T, 0).min(axis=1) for k in self.known_by_label], axis=1)
        unknown_distance = np.maximum(1 - n @ self.unknown.T, 0).min(axis=1)
        predicted = adjusted.argmax(axis=1)
        capped = np.minimum(predicted, 3)
        selected = known_distance[np.arange(len(predicted)), capped]
        limit = self.max_distance[capped]
        ud = np.maximum(unknown_distance, 1e-8)
        passed = (predicted != 4) & (selected <= limit) & (selected <= self.ratio * ud)
        return adjusted, {"passed": passed, "known_distance": selected, "unknown_distance": unknown_distance,
                          "distance_limit": limit, "ratio": selected / ud, "personal_hit": hits.any(axis=1),
                          "sg_specialist_hit": sg_hit}

    def predict(self, image, include_probabilities=False):
        features, logits, sg_prob = self.session.run(None, {"x": self._prepare(image)})
        novelty = None
        base_label = None
        base_score = None
        if self.personal:
            bp = softmax(logits)[0]
            bi = int(bp.argmax())
            base_label = self.classes[bi]
            base_score = float(bp[bi])
            logits, novelty = self._apply(logits, features, sg_prob)
        probabilities = softmax(logits)[0]
        values, indices = top2(probabilities[None])
        label = self.classes[int(indices[0, 0])]
        score = float(values[0, 0])
        margin = float(values[0, 0] - values[0, 1])
        accepted = (label != "UNKNOWN" and score >= self.calibration["threshold"]
                    and margin >= self.calibration["margin"])
        if novelty is not None:
            accepted = bool(accepted and novelty["passed"][0])
        result = {"label": label, "score": score, "margin": margin, "accepted": accepted,
                  "decision_label": label if accepted else "UNKNOWN"}
        if novelty is not None:
            result.update({"base_label": base_label, "base_score": base_score,
                           "personalization_hit": bool(novelty["personal_hit"][0]),
                           "novelty": {k: bool(v[0]) if k in ("passed", "personal_hit", "sg_specialist_hit") else float(v[0])
                                       for k, v in novelty.items()},
                           "rejection_reason": "novelty_rejected" if label != "UNKNOWN" and not novelty["passed"][0] else None})
        if include_probabilities:
            result["probabilities"] = dict(zip(self.classes, [float(p) for p in probabilities]))
        return result
