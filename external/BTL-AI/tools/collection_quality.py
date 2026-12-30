"""Select private high-quality E/V sources without relabelling or training PAD."""
import argparse
import json
import os
from pathlib import Path

import numpy as np

from src.dataset import FIELDS, sha256, validate_manifest
from tools.member_files import private_json


def select_sources(report, rows, bundle, output, *, minimum_fraction=.8, minimum_templates=20):
    """80% is a source-selection protocol, not a new classifier threshold."""
    if not 0 < minimum_fraction <= 1 or minimum_templates < 1:
        raise ValueError('Invalid source-selection bounds')
    bundle, output = Path(bundle), Path(output)
    if sha256(bundle/'candidate_vectors.npz') != report['candidate_sha256']:
        raise ValueError('Candidate archive changed')
    source_rows = {r['sample_id']:r for r in rows if r['split'] in ('enroll', 'validation')}
    quality, excluded = set(), {}
    for asset in report['assets']:
        row = source_rows.get(asset['sample_id'])
        if row is None or row['file_sha256'] != asset['file_sha256'] or row['split'] != asset['split']:
            raise ValueError('Source snapshot changed or test data entered review')
        count = asset['sampled_frames']
        fraction = asset['outcomes'].get('USABLE', 0)/count if count else 0
        why = []
        if asset['error']:
            why.append('ASSET_ERROR')
        if asset['outcomes'].get('MULTI_FACE', 0):
            why.append('MULTI_FACE')
        if fraction < minimum_fraction:
            why.append('LOW_USABLE_FRACTION')
        if why:
            excluded[asset['sample_id']] = why
        else:
            quality.add(asset['sample_id'])
    arrays, members = {}, {}
    with np.load(bundle/'candidate_vectors.npz', allow_pickle=False) as archive:
        for member, item in report['members'].items():
            provenance = item['provenance']
            indices = [i for i,p in enumerate(provenance) if p['sample_id'] in quality]
            sessions = {provenance[i]['session_id'] for i in indices}
            eligible = len(indices) >= minimum_templates and len(sessions) >= 2
            members[member] = dict(included=eligible, retained_templates=len(indices),
                sessions=sorted(sessions),
                reason='REVIEW_ONLY_HIGH_QUALITY_SOURCES' if eligible else 'INSUFFICIENT_HIGH_QUALITY_ENROLLMENT',
                provenance=[provenance[i] for i in indices] if eligible else [])
            if eligible:
                vectors = archive[f'candidate_{member}']
                if len(vectors) != len(provenance):
                    raise ValueError('Candidate provenance count mismatch')
                arrays[f'candidate_{member}'] = vectors[indices]
    included = {m for m,info in members.items() if info['included']}
    selected = [r for r in source_rows.values() if r['sample_id'] in quality and r['face_identity'] in included]
    if not selected:
        raise ValueError('No person has sufficient high-quality enrollment; retain audit and collect again')
    for row in source_rows.values():
        if row['face_identity'] not in included:
            excluded.setdefault(row['sample_id'], []).append('PERSON_TEMPORARILY_EXCLUDED')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = dict(schema_version=1, samples=[{k:r[k] for k in FIELDS} for r in selected])
    private_json(output/'sources.json', manifest)
    with os.fdopen(os.open(output/'candidate_vectors.npz', os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600), 'wb') as stream:
        np.savez_compressed(stream, review_only_schema=np.array([1]), **arrays)
    summary = dict(schema_version=1, status='SOURCE_SELECTION_ONLY_PENDING_IDENTITY_REVIEW',
        quality_protocol=dict(minimum_usable_fraction=minimum_fraction, no_multi_face=True,
                              minimum_templates=minimum_templates, minimum_enrollment_sessions=2),
        threshold_scope='Source inclusion only; detector, SFace and MiniFASNetV2 settings unchanged',
        included_members=sorted(included), members=members, source_assets=len(selected),
        excluded_assets=excluded, source_manifest_sha256=sha256(output/'sources.json'),
        candidate_sha256=sha256(output/'candidate_vectors.npz'),
        supervised_pad_training=dict(status='NOT_READY', verified_live_trials=0, verified_attack_trials=0,
            reason='Original media are source assets; target-camera LIVE/PRINT/PHOTO/REPLAY trials required'),
        test_decoded=0, runtime_gallery_changed=False, raw_files_deleted=False,
        validation_scope='Full audit used four unverified candidates; no new three-person metric inferred')
    private_json(output/'selection.json', summary)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    rows = validate_manifest(args.manifest, args.root)
    report = json.loads((args.bundle/'review.json').read_text())
    result = select_sources(report, rows, args.bundle, args.output)
    print(json.dumps(dict(included_members=result['included_members'], source_assets=result['source_assets'],
                          pad_training=result['supervised_pad_training']['status']), ensure_ascii=False))


if __name__ == '__main__':
    main()
