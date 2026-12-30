"""Conservative per-face TRUE/FALSE/SPOOF labels over existing evidence.

No inference, threshold tuning or state is owned here. TRUE means a currently
verified member, FALSE means a stable nonmatch to the enrolled gallery, and
SPOOF needs sustained temporal attack evidence. Ambiguity remains visible.
"""
from collections import Counter
import math

from src.core.types import TrackVerdict


LABELS = ('TRUE', 'FALSE', 'SPOOF', 'PENDING', 'UNKNOWN')


def classify_frame(frame, analysis, config, *, now_ms, isolate_confirmed_spoof=False, automatic=False):
    if type(automatic) is not bool:
        raise ValueError('automatic must be boolean')
    if type(isolate_confirmed_spoof) is not bool:
        raise ValueError('isolate_confirmed_spoof must be boolean')
    if analysis.stage != 4 or config.stage != 4:
        raise ValueError('Crowd verdicts require the per-track authorization stage')
    if type(now_ms) is not int or type(frame.timestamp_ms) is not int:
        raise ValueError('Crowd verdicts require an integer monotonic clock')
    fresh = 0 <= now_ms - frame.timestamp_ms <= config.authorization.max_frame_age_ms
    groups = (analysis.tracks, analysis.identities, analysis.liveness, analysis.authorizations)
    keys = [[(item.track_id, item.continuity_epoch) for item in group] for group in groups]
    duplicates = {key for group in keys for key, count in Counter(group).items() if count > 1}
    maps = [{key: item for key, item in zip(group_keys, group)} for group_keys, group in zip(keys, groups)]
    _, identities, lives, authorizations = maps
    isolated = frozenset()
    if isolate_confirmed_spoof:
        from src.auth.negative_evidence import current_spoof_keys
        isolated = current_spoof_keys(analysis, config, timestamp_ms=frame.timestamp_ms, now_ms=now_ms)
    matched = Counter(item.identity for item in analysis.identities
                      if item.identity in config.recognition.allowed_member_ids
                      and (item.track_id, item.continuity_epoch) not in isolated)
    boxes = Counter(track.bbox for track in analysis.tracks if track.tracking_status == 'ACTIVE')
    results = []

    def valid_deadline(value):
        return type(value) is int and now_ms < value

    def finite_score(value):
        return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1

    for track in analysis.tracks:
        key = (track.track_id, track.continuity_epoch)
        identity, live, auth = identities.get(key), lives.get(key), authorizations.get(key)
        name = identity.identity if identity and identity.identity in config.recognition.allowed_member_ids else 'UNKNOWN'
        label, reason = 'UNKNOWN', 'INSUFFICIENT_EVIDENCE'
        faces = [face for face in analysis.detections if face.bbox == track.bbox]
        if key in duplicates or boxes[track.bbox] > 1 or len(faces) != 1:
            reason = 'ASSOCIATION_UNCERTAIN'
        elif not fresh or track.last_seen_ms != frame.timestamp_ms or track.tracking_status != 'ACTIVE':
            reason = 'STALE_OR_MISSING_TRACK'
        elif (track.quality_status != 'GOOD' or track.quality_reasons
                or faces[0].quality_status != 'GOOD' or faces[0].quality_reasons):
            reason = 'LOW_QUALITY'
        elif live is None:
            reason = 'NO_PAD_EVIDENCE'
        elif (live.pad_temporal_status == 'SPOOF' and live.pad_spoof_veto is True
              and valid_deadline(live.pad_valid_until_ms) and finite_score(live.live_score)
              and ((live.passive_status == 'SPOOF' and live.live_score <= config.pad.spoof_threshold)
                   or (live.passive_status == 'UNCERTAIN' and config.pad.spoof_threshold < live.live_score < config.pad.live_threshold))):
            label, reason = 'SPOOF', 'SUSTAINED_TRACK_SPOOF'
        elif live.pad_spoof_veto:
            reason = 'PAD_SPOOF_VETO'
        elif (live.pad_temporal_status != 'LIVE' or not valid_deadline(live.pad_valid_until_ms)
                or live.passive_status != 'LIVE' or not finite_score(live.live_score)
                or live.live_score < config.pad.live_threshold):
            reason = live.reason
        elif identity is None:
            reason = 'NO_IDENTITY_EVIDENCE'
        elif name != 'UNKNOWN':
            if matched[name] > 1:
                reason = 'DUPLICATE_MEMBER_CLAIM'
            elif (identity.reason != 'MATCHED' or identity.stable_frames < config.recognition.stable_frames
                    or not finite_score(identity.score)
                    or identity.score < config.recognition.similarity_threshold + config.recognition.match_margin):
                label, reason = 'PENDING', 'IDENTITY_STABILIZING'
            elif automatic:
                # Automatic TRUE means member + current stable passive PAD only.
                # A separate session path must explicitly keep authority locked.
                if (auth is not None and auth.auth_status == 'LOCKED'
                        and auth.reason == 'DISPLAY_ONLY_NO_CONTROL' and auth.can_control is False
                        and auth.valid_until_ms is None and live.challenge_status == 'DISABLED'):
                    label, reason = 'TRUE', 'AUTOMATIC_MEMBER_PAD_LIVE_NO_CONTROL'
                else:
                    reason = 'AUTOMATIC_MODE_AUTH_GUARD'
            elif (live.status == 'LIVE' and live.challenge_status == 'PASSED'
                    and valid_deadline(live.valid_until_ms) and auth is not None and auth.identity == name
                    and auth.auth_status in ('VERIFIED', 'ARMED') and valid_deadline(auth.valid_until_ms)
                    and (auth.auth_status == 'VERIFIED' or auth.can_control is True)):
                label, reason = 'TRUE', 'CURRENT_VERIFIED_MEMBER'
            else:
                label, reason = 'PENDING', auth.reason if auth else 'CHALLENGE_REQUIRED'
        elif (identity.reason == 'BELOW_THRESHOLD' and finite_score(identity.score)
                and identity.score < config.recognition.similarity_threshold + config.recognition.match_margin
                and type(identity.nonmember_stable_frames) is int
                and identity.nonmember_stable_frames >= config.recognition.stable_frames):
            label, reason = 'FALSE', 'STABLE_NONMATCH_TO_ENROLLED_GALLERY'
        elif identity.reason in ('STABILIZING', 'BELOW_THRESHOLD'):
            label, reason = 'PENDING', 'IDENTITY_STABILIZING'
        else:
            reason = identity.reason
        results.append(TrackVerdict(*key, label=label, identity=name, reason=reason))
    return tuple(results)
