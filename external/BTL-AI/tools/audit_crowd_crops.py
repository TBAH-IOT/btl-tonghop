"""Offline one-factor crop audit of consented PNGs; never authorizes a person.

Baseline uses current configured context and other-face refusal. The candidate
searches smaller scales down to the unchanged configured minimum, still refusing
every context containing another detection. No saved pixels or config are changed.
Scores are exploratory, not accuracy, enrollment, or temporal/challenge evidence.
"""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from src.config import ROOT, load_config
from src.core.types import FaceDetection, PADResult
from src.vision.passive_pad import PassivePAD
from tools.capture_crowd_diagnostic import write_private


def context(face, detections, shape, scale, minimum):
    box = PassivePAD._context_box(SimpleNamespace(crop_scale=scale, min_crop_scale=minimum),
                                 face.bbox, shape[1], shape[0])
    if box is None:
        return None, 'INSUFFICIENT_CONTEXT'
    left, top, right, bottom = box
    overlaps = any(other is not face and min(right+1, other.bbox[2]) > max(left, other.bbox[0])
                   and min(bottom+1, other.bbox[3]) > max(top, other.bbox[1]) for other in detections)
    return box, 'PAD_CROP_OTHER_FACE' if overlaps else 'CLEAR'


def choose_scale(face, detections, shape, maximum, minimum):
    # Fixed exploratory grid; candidate does not mutate the deployment config.
    steps = int(round((maximum-minimum)*100))
    for offset in range(steps+1):
        scale = max(minimum, maximum-offset/100)
        box, reason = context(face, detections, shape, scale, minimum)
        if reason == 'CLEAR':
            return scale, box
    return None, None


def audit(directory, config_path, output):
    import cv2
    directory = Path(directory)
    manifest = json.loads((directory/'index.json').read_text())
    consent = json.loads((directory/'consent.json').read_text())
    if (manifest.get('kind') != 'CONSENTED_CROWD_DIAGNOSTIC_V1'
            or consent.get('all_visible_participants_consented') is not True):
        raise ValueError('Explicit diagnostic consent and manifest are required')
    cfg = load_config(config_path)
    if hashlib.sha256(Path(config_path).read_bytes()).hexdigest() != consent['config_sha256']:
        raise ValueError('Diagnostic config changed; do not mix baselines')
    pad = PassivePAD(cfg.pad)
    rows = []
    for item in manifest['images']:
        if item['file'] not in [f'frame_{i:02d}.png' for i in range(1, 11)]:
            raise ValueError('Unexpected diagnostic image path')
        path = directory/item['file']
        if hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('Diagnostic image changed')
        image = cv2.imread(str(path))
        if image is None:
            raise ValueError('Unreadable diagnostic image')
        faces = tuple(FaceDetection(**f) for f in item['detections'])
        for number, face in enumerate(faces):
            box, reason = context(face, faces, image.shape, cfg.pad.crop_scale, cfg.pad.min_crop_scale)
            candidate_scale, candidate_box = choose_scale(face, faces, image.shape,
                                                         cfg.pad.crop_scale, cfg.pad.min_crop_scale)
            baseline = PADResult(reason='LOW_QUALITY' if face.quality_status != 'GOOD' or face.quality_reasons else reason)
            if baseline.reason == 'CLEAR':
                baseline = pad.check(image, face)
            candidate = baseline
            if baseline.reason == 'PAD_CROP_OTHER_FACE' and candidate_scale is not None:
                try:
                    pad.crop_scale = candidate_scale
                    candidate = pad.check(image, face)
                finally:
                    pad.crop_scale = cfg.pad.crop_scale
            rows.append(dict(file=item['file'], detection_index=number, bbox=face.bbox,
                quality_status=face.quality_status, quality_reasons=face.quality_reasons,
                blur_score=face.blur_score, baseline_context=box, baseline=asdict(baseline),
                candidate_scale=candidate_scale, candidate_context=candidate_box, candidate=asdict(candidate),
                ground_truth='UNANNOTATED', authorization='NOT_EVALUATED'))
    result = dict(scope='EXPLORATORY_CROP_ABLATION_NOT_ACCURACY_NOT_DEPLOYED',
        images=len(manifest['images']), faces=len(rows), config_sha256=consent['config_sha256'],
        model_sha256=cfg.pad.model_sha256, thresholds_unchanged=True, minimum_scale=cfg.pad.min_crop_scale,
        source_manifest_sha256=hashlib.sha256((directory/'index.json').read_bytes()).hexdigest(), rows=rows)
    write_private(output, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--config', type=Path, default=ROOT/'config/crowd_huan_only.yaml')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.directory, args.config, args.output)
    print('Offline only:', result['images'], 'images,', result['faces'], 'detections; no deployment changes')


if __name__ == '__main__':
    main()
