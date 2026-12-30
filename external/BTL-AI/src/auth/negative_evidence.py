"""Current negative evidence may isolate a claim; it never grants permission."""
from collections import Counter
import math


def _score(value, minimum=0., maximum=1.):
    return (type(value) in (int, float) and math.isfinite(value)
            and minimum <= value <= maximum)


def current_spoof_keys(analysis, config, *, timestamp_ms, now_ms):
    """Strict subset of display SPOOF: current raw negative, no gray/quality hold.

    Temporal SPOOF is produced upstream from sustained, quality-gated PAD on
    the same ID/epoch. Only that current evidence can remove an identity claim
    from the candidate collision counter. Missing, ambiguous, malformed,
    conflicting or expired evidence removes no claims. No state is retained.
    """
    if (type(timestamp_ms) is not int or type(now_ms) is not int
            or not 0 <= now_ms - timestamp_ms <= config.authorization.max_frame_age_ms):
        return frozenset()
    groups = (analysis.tracks, analysis.identities, analysis.liveness)
    keys = [[(v.track_id, v.continuity_epoch) for v in group] for group in groups]
    if any(len(k) != len(set(k)) for k in keys):
        return frozenset()
    if len({t.track_id for t in analysis.tracks}) != len(analysis.tracks):
        return frozenset()
    lives = dict(zip(keys[2], analysis.liveness))
    boxes = Counter(tuple(f.bbox) for f in analysis.detections)
    claimed = Counter(tuple(t.bbox) for t in analysis.tracks)
    excluded = set()
    minimum = config.face_detector.min_quality_score
    for track in analysis.tracks:
        key = (track.track_id, track.continuity_epoch)
        live = lives.get(key)
        if (track.tracking_status != 'ACTIVE' or track.last_seen_ms != timestamp_ms
                or track.quality_status != 'GOOD' or track.quality_reasons
                or not _score(track.confidence, minimum)
                or boxes[tuple(track.bbox)] != 1 or claimed[tuple(track.bbox)] != 1):
            continue
        face = next(f for f in analysis.detections if tuple(f.bbox) == tuple(track.bbox))
        if (face.quality_status != 'GOOD' or face.quality_reasons
                or not _score(face.confidence, minimum) or live is None):
            continue
        deadline = live.pad_valid_until_ms
        if (live.status == 'SPOOF' and live.passive_status == 'SPOOF'
                and live.pad_temporal_status == 'SPOOF' and live.pad_spoof_veto is True
                and live.reason == 'SUSTAINED_SPOOF'
                and _score(live.live_score, 0., config.pad.spoof_threshold)
                and type(deadline) is int
                and now_ms < deadline <= now_ms + config.authorization.max_observation_gap_ms
                and live.challenge_status == 'CANCELLED' and live.valid_until_ms is None
                and not live.prompt and live.step_index == 0 and live.total_steps == 0):
            excluded.add(key)
    return frozenset(excluded)
