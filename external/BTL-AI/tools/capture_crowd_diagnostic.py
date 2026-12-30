"""Explicitly consented local diagnostic: at most 10 original PNGs in 20 seconds.

No upload, recognition, PAD decision, audio or video recording. Default selection
is uniform in host time. Explicit --capture-new-tracks prioritizes new IDs/epochs
and saves a numeric trace; this diagnostic selection is not a test set.
Delete saved images with: python -m tools.capture_crowd_diagnostic delete DIRECTORY
"""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time

from src.camera.webcam import WebcamSource
from src.config import ROOT, load_config
from src.core.types import FaceAnalysis
from src.ui.overlay import OverlayUI
from src.vision.face_detector import FaceDetector
from src.vision.tracker import FaceTracker


def write_private(path, value):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as out:
        json.dump(value, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write('\n')


def capture(config_path, consent, consent_statement='All visible participants explicitly consented', *, capture_new_tracks=False):
    if not consent:
        raise ValueError('All visible participants must explicitly consent before capture')
    if type(capture_new_tracks) is not bool:
        raise ValueError('capture_new_tracks must be an explicit boolean')
    import cv2
    cfg = load_config(config_path)
    directory = ROOT/'logs/private'/('crowd_diagnostic_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    write_private(directory/'consent.json', dict(
        kind='CONSENTED_CROWD_DIAGNOSTIC_V1', all_visible_participants_consented=True,
        operator_statement=consent_statement,
        selection='UNIFORM_PLUS_NEW_TRACK_EPOCH_DIAGNOSTIC' if capture_new_tracks else 'UNIFORM_HOST_TIME',
        maximum_images=10, maximum_seconds=20, local_only=True, upload_allowed=False,
        purpose='Inspect track changes and multi-face PAD context; not accuracy or enrollment data',
        config_sha256=hashlib.sha256(Path(config_path).read_bytes()).hexdigest()))
    source = WebcamSource(**asdict(cfg.camera))
    ui = None
    records = []
    count = 0
    status = 'COMPLETED'
    error = None
    trace = None
    seen_keys = set()
    last_saved_at = float('-inf')
    print('Diagnostic directory:', directory, flush=True)
    started = time.monotonic()
    try:
        if capture_new_tracks:
            trace = os.fdopen(os.open(directory/'tracking_trace.jsonl', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w')
        detector, tracker = FaceDetector(cfg.face_detector), FaceTracker(cfg.tracker)
        ui = OverlayUI('LOCAL DIAGNOSTIC - MAX 10 PHOTOS - NO AUTHORIZATION', cfg.mirror)
        source.open()
        started = time.monotonic()
        next_sample = started + 1
        while time.monotonic() - started < 20:
            frame = source.read()
            now = time.monotonic()
            if now - started >= 20:
                break
            detections = tuple(detector.detect(frame.image))
            tracks = tuple(tracker.update(list(detections), frame.timestamp_ms))
            keys = {(t.track_id, t.continuity_epoch) for t in tracks if t.tracking_status != 'OCCLUDED'}
            new_keys = keys - seen_keys
            seen_keys.update(keys)
            count += 1
            if trace is not None:
                trace.write(json.dumps(dict(frame_id=frame.frame_id, timestamp_ms=frame.timestamp_ms,
                    elapsed_seconds=now-started, detections=[asdict(d) for d in detections],
                    tracks=[asdict(t) for t in tracks], new_track_keys=sorted(new_keys)))+'\n')
            event_sample = capture_new_tracks and new_keys and now-started >= 1 and now-last_saved_at >= .25
            if len(records) < 10 and (now >= next_sample or event_sample):
                name = f'frame_{len(records)+1:02d}.png'
                ok, encoded = cv2.imencode('.png', frame.image)
                if not ok:
                    raise RuntimeError('PNG encoding failed')
                payload = encoded.tobytes()
                with os.fdopen(os.open(directory/name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as out:
                    out.write(payload)
                records.append(dict(file=name, sha256=hashlib.sha256(payload).hexdigest(),
                                    frame_id=frame.frame_id, timestamp_ms=frame.timestamp_ms,
                                    elapsed_seconds=now-started, detections=[asdict(d) for d in detections],
                                    trigger='NEW_TRACK_EPOCH' if event_sample else 'UNIFORM_HOST_TIME',
                                    tracks=[asdict(t) for t in tracks]))
                next_sample = started + 1 + len(records) * 2
                last_saved_at = now
                print('Saved diagnostic image', len(records), '| detected faces:', len(detections), flush=True)
            analysis = FaceAnalysis(detections=detections, tracks=tracks, stage=1,
                                    enrollment_message=f'LOCAL DIAGNOSTIC: {len(records)}/10 PHOTOS; NO AUTHORIZATION')
            if not ui.show(frame, count/max(now-started, .001), analysis):
                status = 'OPERATOR_STOP'
                break
    except BaseException as exc:
        status, error = 'ERROR', type(exc).__name__ + ': ' + str(exc)
        raise
    finally:
        if trace is not None:
            trace.close()
        source.close()
        if ui is not None:
            ui.close()
        write_private(directory/'index.json', dict(kind='CONSENTED_CROWD_DIAGNOSTIC_V1',
                      status=status, error=error, images=records, frames_read=count,
                      elapsed_seconds=time.monotonic()-started, camera_after_close=source.info()))
    return directory


def delete_images(directory):
    directory = Path(directory).resolve(strict=True)
    if directory.parent != (ROOT/'logs/private').resolve() or not directory.name.startswith('crowd_diagnostic_'):
        raise ValueError('Only dedicated local diagnostic directories can be deleted')
    manifest = json.loads((directory/'index.json').read_text())
    if manifest.get('kind') != 'CONSENTED_CROWD_DIAGNOSTIC_V1':
        raise ValueError('Not a diagnostic manifest')
    deleted = []
    for number in range(1, 11):
        path = directory/f'frame_{number:02d}.png'
        if path.exists() or path.is_symlink():
            path.unlink()
            deleted.append(path.name)
    write_private(directory/('deleted_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json'),
                  dict(deleted_images=deleted, retained_numeric_metadata=True))
    print('Deleted local diagnostic PNGs:', len(deleted))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    cap = commands.add_parser('capture')
    cap.add_argument('--config', type=Path, default=ROOT/'config/crowd_huan_only.yaml')
    cap.add_argument('--all-participants-consented', action='store_true')
    cap.add_argument('--consent-statement', default='All visible participants explicitly consented')
    cap.add_argument('--capture-new-tracks', action='store_true', help='Diagnostic only: prioritize new IDs/epochs; retain numeric trace')
    remove = commands.add_parser('delete')
    remove.add_argument('directory', type=Path)
    args = parser.parse_args()
    if args.command == 'capture':
        capture(args.config, args.all_participants_consented, args.consent_statement, capture_new_tracks=args.capture_new_tracks)
    else:
        delete_images(args.directory)


if __name__ == '__main__':
    main()
