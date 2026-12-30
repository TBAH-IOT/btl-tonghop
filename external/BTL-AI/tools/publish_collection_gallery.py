"""Publish reviewed E-only templates; keep original labels and galleries intact."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

import numpy as np

from src.config import load_config
from src.dataset import FIELDS, sha256, validate_manifest
from src.vision.face_recognizer import save_gallery
from tools.member_files import private_json


def config_digest(config):
    return hashlib.sha256(json.dumps(asdict(config), sort_keys=True, default=str).encode()).hexdigest()


def publish_selected(config, selection_dir, review_dir, root, confirmation_path, output):
    """No inference/training or test decoding. Require a source-bound human review."""
    selection_dir, review_dir, output = map(Path, (selection_dir, review_dir, output))
    confirmation_path = Path(confirmation_path)
    selection_path = selection_dir / 'selection.json'
    sources_path = selection_dir / 'sources.json'
    selected_archive = selection_dir / 'candidate_vectors.npz'
    original_archive = review_dir / 'candidate_vectors.npz'
    selection = json.loads(selection_path.read_text())
    report = json.loads((review_dir / 'review.json').read_text())
    confirmation = json.loads(confirmation_path.read_text())
    members = selection['included_members']
    if (not members or len(set(members)) != len(members)
            or not set(members) <= set(config.recognition.allowed_member_ids)):
        raise ValueError('Selected members must be distinct allowed IDs')
    if (confirmation.get('schema_version') != 1
            or confirmation.get('selection_sha256') != sha256(selection_path)
            or confirmation.get('source_manifest_sha256') != sha256(sources_path)
            or not confirmation.get('confirmed_at_utc')
            or not confirmation.get('confirmation_source')
            or set(confirmation.get('members', {})) != set(members)):
        raise ValueError('Human confirmation must cover these selected sources and members')
    for member in members:
        review = confirmation['members'][member]
        if (review.get('identity_confirmed') is not True
                or review.get('consent_to_local_project_use') is not True):
            raise ValueError('Identity and consent must be explicitly confirmed for every member')
    if (selection['source_manifest_sha256'] != sha256(sources_path)
            or selection['candidate_sha256'] != sha256(selected_archive)
            or report['candidate_sha256'] != sha256(original_archive)
            or report['model_sha256'] != config.recognition.model_sha256
            or report['detector_sha256'] != config.face_detector.model_sha256
            or report['config_sha256'] != config_digest(config)):
        raise ValueError('Stale source selection, candidate, checkpoint or configuration')
    for settings in (config.recognition, config.face_detector):
        if sha256(settings.model_path) != settings.model_sha256:
            raise ValueError('Model file differs from its pinned checkpoint')
    rows = validate_manifest(sources_path, root)
    if any(row['split'] not in ('enroll', 'validation') or row['face_identity'] not in members
           or row['presentation_type'] not in ('ORIGINAL_IMAGE', 'ORIGINAL_VIDEO') for row in rows):
        raise ValueError('Only selected original E/V sources may enter publication; no test assets')
    by_id = {row['sample_id']: row for row in rows}
    assets = {asset['sample_id']: asset for asset in report['assets']}
    protocol = selection['quality_protocol']
    for row in rows:
        asset = assets[row['sample_id']]
        if (asset['file_sha256'] != row['file_sha256'] or asset['split'] != row['split']
                or asset['error'] or asset['outcomes'].get('MULTI_FACE', 0)
                or not asset['sampled_frames']
                or asset['outcomes'].get('USABLE', 0) / asset['sampled_frames'] < protocol['minimum_usable_fraction']):
            raise ValueError('Selected source changed or failed the recorded quality protocol')
    vectors, enrolled = {}, []
    with np.load(selected_archive, allow_pickle=False) as selected, np.load(original_archive, allow_pickle=False) as original:
        expected = {'review_only_schema', *(f'candidate_{member}' for member in members)}
        if set(selected.files) != expected or selected['review_only_schema'].tolist() != [1]:
            raise ValueError('Invalid selected candidate schema')
        for member in members:
            record = selection['members'][member]
            provenance = record['provenance']
            matrix = selected[f'candidate_{member}']
            if (record['included'] is not True or len(provenance) != record['retained_templates']
                    or matrix.shape != (len(provenance), 128) or not np.isfinite(matrix).all()
                    or not protocol['minimum_templates'] <= len(provenance) <= config.recognition.max_templates_per_member):
                raise ValueError('Insufficient or malformed selected templates')
            sessions, seen = set(), set()
            originals = report['members'][member]['provenance']
            for index, item in enumerate(provenance):
                row = by_id[item['sample_id']]
                sample_key = (item['sample_id'], item['timestamp_ms'])
                if (row['split'] != 'enroll' or row['face_identity'] != member
                        or item['file_sha256'] != row['file_sha256']
                        or item['source_asset_id'] != row['source_asset_id']
                        or item['session_id'] != row['session_id']
                        or item['status'] != 'USABLE' or item['face_count'] != 1
                        or item['quality_reasons'] or sample_key in seen):
                    raise ValueError('Template must come from a unique usable enrollment observation')
                positions = [i for i, old in enumerate(originals) if old == item]
                if len(positions) != 1 or not np.array_equal(matrix[index], original[f'candidate_{member}'][positions[0]]):
                    raise ValueError('Selected vector/provenance differs from the original audit')
                seen.add(sample_key)
                sessions.add(item['session_id'])
                enrolled.append(dict(item, face_identity=member, file_path=row['resolved_path'],
                                     video_timestamp_ms=item['timestamp_ms']))
            if sessions != set(record['sessions']) or len(sessions) < protocol['minimum_enrollment_sessions']:
                raise ValueError('Enrollment requires the recorded independent sessions')
            vectors[member] = matrix.copy()
    # All validation finishes before creating any output. No prior gallery is merged.
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        save_gallery(output / 'members.npz', vectors, config.recognition.model_sha256,
                     config.recognition.allowed_member_ids, config.recognition.max_templates_per_member)
        verified = [dict({key: row[key] for key in FIELDS}, verification='VERIFIED') for row in rows]
        private_json(output / 'verified_sources.json', dict(schema_version=1, samples=verified))
        private_json(output / 'identity_confirmation.json', confirmation)
        provenance = dict(schema_version=1, scope='REVIEWED_ENROLLMENT_ONLY_NOT_PAD_OR_CROWD_ACCURACY',
            gallery_sha256=sha256(output / 'members.npz'), model_sha256=config.recognition.model_sha256,
            member_template_counts={key: len(value) for key, value in vectors.items()},
            enrolled_sources=enrolled, legacy_base_without_provenance=False,
            inputs_sha256={'selection': sha256(selection_path), 'sources': sha256(sources_path),
                          'selected_vectors': sha256(selected_archive), 'review': sha256(review_dir / 'review.json'),
                          'confirmation': sha256(confirmation_path)},
            source_labels_changed=False, previous_gallery_changed=False, test_decoded=0,
            confirmation_scope='Human-confirmed identity/consent; original media are not PAD ground truth')
        private_json(output / 'provenance.json', provenance)
    except BaseException:
        for path in output.iterdir():
            path.unlink()
        output.rmdir()
        raise
    return output / 'members.npz'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=Path('config/team_members.yaml'))
    for name in ('selection', 'review', 'root', 'confirmation', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        print(publish_selected(load_config(args.config), args.selection, args.review,
                               args.root, args.confirmation, args.output))
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        parser.exit(2, f'Cannot publish reviewed gallery: {exc}\n')


if __name__ == '__main__':
    main()
