"""Numeric observations from current source pixels; never inference evidence."""

from src.vision.passive_pad import PassivePAD
from types import SimpleNamespace
from src.core.types import FaceCropContext


def describe_crop_contexts(observation, tracks, pad_config):
    """Expose existing crop geometry to UI without altering any quality gate."""
    if pad_config is None:
        return ()
    faces = observation['faces']
    contexts = []
    for track in tracks:
        if track.tracking_status != 'ACTIVE':
            continue
        matching = [face for face in faces if tuple(face['bbox']) == tuple(track.bbox)]
        if len(matching) != 1:
            continue
        face = matching[0]
        crop = face['effective_crop_xyxy']
        blockers = set()
        if crop is not None:
            for other in faces:
                box = other['bbox']
                if other is face or not (min(crop[2], box[2]) > max(crop[0], box[0])
                                         and min(crop[3], box[3]) > max(crop[1], box[1])):
                    continue
                blockers.update(t.track_id for t in tracks if t.tracking_status == 'ACTIVE'
                                and tuple(t.bbox) == tuple(box))
        contexts.append(FaceCropContext(track.track_id, track.continuity_epoch,
                                       None if crop is None else tuple(crop), tuple(sorted(blockers)),
                                       pad_config.min_crop_scale))
    return tuple(contexts)


def describe_frame(frame, detections, pad_config=None):
    height, width = frame.image.shape[:2]
    faces = []
    for face in detections:
        x1, y1, x2, y2 = face.bbox
        crop = None
        if pad_config is not None:
            cropper = SimpleNamespace(crop_scale=pad_config.crop_scale, min_crop_scale=pad_config.min_crop_scale)
            crop = PassivePAD._context_box(cropper, face.bbox, width, height)
        faces.append(dict(bbox=list(face.bbox), landmarks=[list(p) for p in face.landmarks],
            detector_score=face.confidence, face_size=[x2-x1, y2-y1],
            quality_status=face.quality_status, quality_reasons=list(face.quality_reasons),
            blur=face.blur_score,
            effective_crop_xyxy=None if crop is None else [crop[0],crop[1],crop[2]+1,crop[3]+1],
            effective_scale=None if crop is None else [(crop[2]-crop[0]+1)/(x2-x1),(crop[3]-crop[1]+1)/(y2-y1)]))
    return dict(frame_id=frame.frame_id, timestamp_ms=frame.timestamp_ms,
                actual_image_size=[width,height], detector_ran=True, faces=faces,
                coordinate_space='CURRENT_ORIGINAL_BGR; mirror only in UI')
