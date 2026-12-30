"""Copy existing reviewed members into a new private test gallery, no inference.

Example: python -m tools.subset_member_gallery --member xuan_huan
  --output data/processed/gallery_huan_only_v1
Never alters the source gallery or assigns real-world group membership.
"""
import argparse
import hashlib
from pathlib import Path

import numpy as np

from src.config import ROOT, load_config
from src.vision.face_recognizer import load_gallery, save_gallery
from tools.member_files import private_json


def subset(source_config, members, output):
    members = tuple(members)
    if not members or len(set(members)) != len(members):
        raise ValueError('Choose distinct existing member IDs')
    cfg = load_config(Path(source_config))
    source = cfg.recognition.database_path
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    original = load_gallery(source, cfg.recognition.model_sha256, cfg.recognition.allowed_member_ids,
                            cfg.recognition.max_templates_per_member)
    if not set(members) <= set(original):
        raise ValueError('Subset cannot add a new identity or use unreviewed enrollment')
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    target = output/'members.npz'
    save_gallery(target, {m: original[m] for m in members}, cfg.recognition.model_sha256,
                 members, cfg.recognition.max_templates_per_member)
    copied = load_gallery(target, cfg.recognition.model_sha256, members, cfg.recognition.max_templates_per_member)
    if any(not np.allclose(copied[m], original[m], rtol=0, atol=1e-7) for m in members):
        raise ValueError('Copied templates differ from source')
    if hashlib.sha256(source.read_bytes()).hexdigest() != before:
        raise ValueError('Source changed while creating subset')
    result = dict(schema_version=1, scope='DERIVED_TEST_GALLERY_NOT_REAL_GROUP_MEMBERSHIP',
                  source_gallery=str(source), source_gallery_sha256=before,
                  output_gallery_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                  allowed_member_ids=list(members), templates={m: len(copied[m]) for m in members},
                  model_sha256=cfg.recognition.model_sha256, source_gallery_unchanged=True,
                  max_abs_vector_delta=max(float(np.max(np.abs(copied[m]-original[m]))) for m in members))
    private_json(output/'provenance.json', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-config', type=Path, default=ROOT/'config/crowd_auth.yaml')
    parser.add_argument('--member', action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    result = subset(args.source_config, args.member, args.output)
    print('Created private subset:', result['templates'], '; source unchanged; no image/video inference')


if __name__ == '__main__':
    main()
