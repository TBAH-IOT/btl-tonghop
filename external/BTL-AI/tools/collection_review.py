"""Private E/V source diagnostics; unverified candidates cannot be published.

This tool never decodes test assets, grants authorization, changes source labels,
or writes an operational gallery. Source identity is the participant's claim.
"""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import time

import cv2
import numpy as np

from src.config import load_config
from src.dataset import sha256, validate_manifest
from src.registry import TEAM_IDS
from src.vision.enrollment import EnrollmentCollector
from src.vision.face_detector import FaceDetector, VisionError
from src.vision.face_recognizer import SFaceEncoder, match_embedding
from tools.member_files import images, private_json


def select_candidates(items, config, limit=40):
    """Round-robin session/pose groups; keep existing subject/duplicate gates."""
    groups = defaultdict(deque)
    for item in sorted(items, key=lambda x: (x['session_id'], x['sample_id'], x['timestamp_ms'])):
        groups[(item['session_id'], item['pose'])].append(item)
    selected, counts = [], Counter()
    # Anchor is explicit and retained in provenance; it is not identity proof.
    while groups and len(selected) < limit:
        for key in sorted(list(groups)):
            item = groups[key].popleft()
            if not groups[key]:
                del groups[key]
            vector = item['vector']
            if selected and EnrollmentCollector._cosine(selected[0]['vector'], vector) < config.min_subject_similarity:
                counts['SUBJECT_MISMATCH'] += 1
            elif any(EnrollmentCollector._cosine(s['vector'], vector) >= config.duplicate_cosine_threshold for s in selected):
                counts['DUPLICATE'] += 1
            else:
                selected.append(item)
                counts['SELECTED'] += 1
            if len(selected) == limit:
                break
    counts['NOT_SELECTED_LIMIT'] = sum(len(q) for q in groups.values())
    return selected, dict(counts)


def scan_asset(row, config, detector, encoder):
    records, usable = [], []
    error = None
    pose_helper = EnrollmentCollector(config.enrollment, encoder)
    try:
        for timestamp, image in images(row, config.enrollment.sample_interval_ms):
            record = dict(sample_id=row['sample_id'], timestamp_ms=timestamp,
                          image_size=list(image.shape[1::-1]), status='ERROR')
            try:
                faces = detector.detect(image)
                record['face_count'] = len(faces)
                if len(faces) != 1:
                    record['status'] = 'NO_FACE' if not faces else 'MULTI_FACE'
                else:
                    face = faces[0]
                    record.update(bbox=list(face.bbox), confidence=face.confidence,
                                  blur=face.blur_score, quality_reasons=list(face.quality_reasons))
                    if face.quality_status != 'GOOD' or face.quality_reasons:
                        record['status'] = 'LOW_QUALITY'
                    else:
                        pose = pose_helper._pose(face)
                        record['pose'] = pose
                        if pose is None:
                            record['status'] = 'INVALID_LANDMARKS'
                        else:
                            points = face.landmarks
                            offset = abs((points[2][0] - (points[0][0] + points[1][0]) / 2)
                                         / (points[1][0] - points[0][0]))
                            record['nose_offset'] = offset
                            if offset > 3 * config.enrollment.yaw_threshold:
                                record['status'] = 'EXTREME_POSE'
                            else:
                                vector = EnrollmentCollector._vector(encoder.encode(image, face))
                                record['status'] = 'USABLE'
                                usable.append(dict(record, vector=vector, session_id=row['session_id'],
                                                   file_sha256=row['file_sha256'],
                                                   source_asset_id=row['source_asset_id']))
            except (VisionError, ValueError, cv2.error) as exc:
                record.update(status='ERROR', error=f'{type(exc).__name__}: {exc}')
            records.append(record)
    except (ValueError, cv2.error) as exc:
        error = f'{type(exc).__name__}: {exc}'
    if not records and error is None:
        error = 'EMPTY_DECODE: no frame could be read'
    return records, usable, error


def review(config, rows, output, *, detector=None, encoder=None, limit=40, progress=None):
    if not 1 <= limit <= config.recognition.max_templates_per_member:
        raise ValueError('Invalid candidate limit')
    selected_rows = [r for r in rows if r['split'] in ('enroll', 'validation')]
    if not selected_rows:
        raise ValueError('No E/V sources; test assets remain held out')
    for row in selected_rows:
        if row['face_identity'] not in TEAM_IDS or row['presentation_type'] not in ('ORIGINAL_IMAGE', 'ORIGINAL_VIDEO'):
            raise ValueError('Review requires labelled team original sources')
    # Defense for callers bypassing validate_manifest: E/V content/source/session cannot overlap.
    for e in (r for r in selected_rows if r['split'] == 'enroll'):
        for v in (r for r in selected_rows if r['split'] == 'validation'):
            if (e['file_sha256'] == v['file_sha256'] or e['source_asset_id'] == v['source_asset_id']
                    or (e['face_identity'], e['session_id']) == (v['face_identity'], v['session_id'])):
                raise ValueError('Enrollment/validation source overlap')
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    detector = detector or FaceDetector(config.face_detector)
    encoder = encoder or SFaceEncoder(config.recognition)
    start = time.perf_counter()
    assets, observations = [], []
    enroll, validation = defaultdict(list), defaultdict(list)
    for i, row in enumerate(sorted(selected_rows, key=lambda r: (r['split'], r['face_identity'], r['session_id'], r['sample_id']))):
        before = time.perf_counter()
        records, usable, error = scan_asset(row, config, detector, encoder)
        observations.extend(records)
        target = enroll if row['split'] == 'enroll' else validation
        target[row['face_identity']].extend(usable)
        asset = {k: row[k] for k in ('sample_id', 'face_identity', 'session_id', 'split', 'file_path', 'file_sha256', 'verification')}
        asset.update(sampled_frames=len(records), outcomes=dict(Counter(r['status'] for r in records)),
                     quality_reasons=dict(Counter(reason for r in records for reason in r.get('quality_reasons', []))),
                     error=error, processing_seconds=time.perf_counter() - before)
        assets.append(asset)
        if progress:
            progress(dict(completed=i+1, total=len(selected_rows), member=row['face_identity'],
                          split=row['split'], frames=len(records), outcomes=asset['outcomes'], error=error))
    gallery, members, arrays = {}, {}, {}
    for member in TEAM_IDS:
        picked, selection = select_candidates(enroll[member], config.enrollment, limit)
        if picked:
            gallery[member] = np.stack([p['vector'] for p in picked])
            arrays[f'candidate_{member}'] = gallery[member]
        members[member] = dict(candidate_count=len(picked), minimum_reference=20,
            enough_for_review=len(picked) >= 20, selection=selection,
            poses=dict(Counter(p['pose'] for p in picked)),
            sessions=dict(Counter(p['session_id'] for p in picked)),
            provenance=[{k:v for k,v in p.items() if k != 'vector'} for p in picked])
    # Deliberately not save_gallery: schema and keys cannot be loaded by runtime.
    with os.fdopen(os.open(output/'candidate_vectors.npz', os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600), 'wb') as stream:
        np.savez_compressed(stream, review_only_schema=np.array([1]), **arrays)
    for member in TEAM_IDS:
        outcomes, reasons = Counter(), Counter()
        by_asset = defaultdict(Counter)
        for item in validation[member]:
            match = match_embedding(item['vector'], gallery, config.recognition.similarity_threshold, config.recognition.match_margin)
            outcomes[match.identity] += 1
            reasons[match.reason] += 1
            by_asset[item['sample_id']][match.identity] += 1
            item['match'] = dict(identity=match.identity, score=match.score, reason=match.reason)
        # Include NO_FACE/quality/errors, not just frames with embeddings.
        invalid = Counter()
        for asset in assets:
            if asset['face_identity'] == member and asset['split'] == 'validation':
                invalid.update({k:v for k,v in asset['outcomes'].items() if k != 'USABLE'})
                if asset['error']:
                    invalid['ASSET_ERROR'] += 1
                asset['identity_outcomes'] = dict(by_asset[asset['sample_id']])
        members[member]['validation'] = dict(usable_frames=len(validation[member]), identity_outcomes=dict(outcomes),
                                            match_reasons=dict(reasons), other_outcomes=dict(invalid))
    private_json(output/'observations.json', observations)
    private_json(output/'validation_matches.json', {
        member: [{k:v for k,v in item.items() if k != 'vector'} for item in validation[member]] for member in TEAM_IDS})
    summary = dict(schema_version=1, created_at_utc=datetime.now(timezone.utc).isoformat(),
        status='CANDIDATE_UNVERIFIED_NOT_FOR_RUNTIME',
        scope='E/V quality and self-reported identity agreement; no PAD or accuracy evaluation',
        source_verification=dict(Counter(r['verification'] for r in selected_rows)),
        held_out_test_assets=sum(r['split'] == 'test' for r in rows), test_decoded=0,
        model_sha256=config.recognition.model_sha256, detector_sha256=config.face_detector.model_sha256,
        config_sha256=hashlib.sha256(json.dumps(asdict(config), sort_keys=True, default=str).encode()).hexdigest(),
        selection_policy='session_pose_round_robin_v1; existing subject and duplicate gates',
        sample_interval_ms=config.enrollment.sample_interval_ms,
        timestamp_semantics='Sequential decode; CAP_PROP_POS_MSEC presentation timestamps (not exposure timestamps)',
        candidate_sha256=sha256(output/'candidate_vectors.npz'),
        total_processing_seconds=time.perf_counter()-start, assets=assets, members=members,
        limits=['Participant labels require group review; no identity confirmation performed',
                'Correlated samples are not independent trials; no outsider false accept estimate',
                'Original sources do not measure presentation attack detection',
                'No operational gallery or config changed; no test decoding or tuning'])
    private_json(output/'review.json', summary)
    return summary


def contact_sheets(report, rows, output):
    """Small private source previews for human review; never model input."""
    output = Path(output)
    sources = {r['sample_id']:r for r in rows if r['split'] == 'enroll'}
    pages = ['<!doctype html><meta charset="utf-8"><title>Kiểm tra nguồn E/V</title>',
             '<h1>Bộ mẫu ứng viên — chờ nhóm xác minh</h1>',
             '<p>Ảnh xem trước để kiểm tra nguồn. Chưa đăng ký gallery, chưa đánh giá PAD.</p>']
    index = {}
    for member, info in report['members'].items():
        previews, seen = [], set()
        for item in info['provenance']:
            key = (item['session_id'], item['pose'])
            if key not in seen and len(previews) < 12:
                previews.append(item)
                seen.add(key)
        tiles, grouped = {}, defaultdict(list)
        for i, item in enumerate(previews):
            if item['sample_id'] not in sources:
                raise ValueError('Contact sheet source must be enrollment only')
            grouped[item['sample_id']].append((i, item))
        for sample_id, entries in grouped.items():
            wanted = {item['timestamp_ms']:(i, item) for i, item in entries}
            for timestamp, image in images(sources[sample_id], report['sample_interval_ms']):
                if timestamp not in wanted:
                    continue
                i, item = wanted.pop(timestamp)
                h, w = image.shape[:2]
                scale = min(320/w, 190/h)
                view = cv2.resize(image, (round(w*scale), round(h*scale)))
                tile = np.full((230, 320, 3), 245, np.uint8)
                tile[:view.shape[0], :view.shape[1]] = view
                x1, y1, x2, y2 = (round(x*scale) for x in item['bbox'])
                cv2.rectangle(tile, (x1, y1), (x2, y2), (0, 160, 0), 1)
                cv2.putText(tile, f'{i+1}: {item["pose"]} {timestamp} ms', (5, 212),
                            cv2.FONT_HERSHEY_SIMPLEX, .45, (0, 0, 0), 1)
                tiles[i] = tile
                if not wanted:
                    break
            if wanted:
                raise ValueError('Source changed or preview timestamps cannot be recovered')
        pages.append(f'<h2>{html.escape(member)}: {info["candidate_count"]} ứng viên</h2>')
        if tiles:
            sheet = np.full((((len(previews)+2)//3)*230, 960, 3), 255, np.uint8)
            for i, tile in tiles.items():
                sheet[(i//3)*230:(i//3+1)*230, (i%3)*320:(i%3+1)*320] = tile
            ok, encoded = cv2.imencode('.jpg', sheet)
            if not ok:
                raise ValueError('Cannot encode private contact sheet')
            name = member+'_review.jpg'
            with os.fdopen(os.open(output/name, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600), 'wb') as stream:
                stream.write(encoded.tobytes())
            pages.append(f'<img style="max-width:100%" src="{name}">')
        index[member] = previews
        pages.append('<p>Đối chiếu số ảnh với nguồn/phiên/thời gian trong contact_index.json. '
                     'Các ảnh này không tự xác nhận danh tính.</p>')
    with os.fdopen(os.open(output/'review.html', os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600), 'w') as stream:
        stream.write('\n'.join(pages))
    private_json(output/'contact_index.json', index)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--config', type=Path, default=Path('config/team_members.yaml'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    rows = validate_manifest(args.manifest, args.root)
    report = review(config, rows, args.output, progress=lambda p: print(json.dumps(p), flush=True))
    private_json(args.output/'input.json', dict(manifest=str(args.manifest.resolve()), manifest_sha256=sha256(args.manifest)))
    contact_sheets(report, rows, args.output)
    print(json.dumps(dict(output=str(args.output), members={m:r['candidate_count'] for m,r in report['members'].items()})))


if __name__ == '__main__':
    main()
