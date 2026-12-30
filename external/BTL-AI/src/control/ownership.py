"""Require explicit face/person/pose/wrist links; never infer nearest-face owner."""
from dataclasses import dataclass
import math
from src.core.types import TrackAuthorization

@dataclass(frozen=True)
class HandLink:
    hand_id: str
    frame_id: int
    timestamp_ms: int
    face_key: tuple[int,int]
    person_id: str
    skeleton_id: str
    wrist_id: str
    association_confidence: float
    continuity_confirmed: bool

@dataclass(frozen=True)
class OwnerDecision:
    owner_key: tuple[int,int] | None
    reason: str


def resolve_owner(links,*,hand_id,frame_id,now_ms,min_confidence=.9,max_age_ms=500):
    if type(now_ms) is not int or type(frame_id) is not int or now_ms<0 or frame_id<0:raise ValueError('Valid frame/clock required')
    if not 0<min_confidence<=1 or type(max_age_ms) is not int or max_age_ms<1:raise ValueError('Invalid ownership policy')
    candidates=[]
    for link in links:
        if not isinstance(link,HandLink):raise ValueError('HandLink required')
        if link.hand_id!=hand_id:continue
        if (type(link.timestamp_ms) is not int or type(link.frame_id) is not int or link.frame_id!=frame_id or not 0<=now_ms-link.timestamp_ms<=max_age_ms
                or type(link.association_confidence) not in (int,float) or not math.isfinite(link.association_confidence) or not min_confidence<=link.association_confidence<=1
                or link.continuity_confirmed is not True or not link.person_id or not link.skeleton_id or not link.wrist_id
                or not isinstance(link.face_key,tuple) or len(link.face_key)!=2 or any(type(v) is not int or v<0 for v in link.face_key)):
            return OwnerDecision(None,'AMBIGUOUS_OWNER')
        candidates.append(link)
    if len(candidates)!=1:return OwnerDecision(None,'AMBIGUOUS_OWNER')
    return OwnerDecision(candidates[0].face_key,'EXPLICIT_POSE_WRIST_FACE_LINK')


class ActiveController:
    def __init__(self):self.token=None
    def select(self,authorizations,*,now_ms,requested_key=None):
        if type(now_ms) is not int or now_ms<0:raise ValueError('Valid now_ms required')
        if any(not isinstance(a,TrackAuthorization) for a in authorizations):raise ValueError('Typed authorization required')
        current=[a for a in authorizations if a.auth_status=='ARMED' and a.can_control is True
                 and a.identity!='UNKNOWN' and type(a.valid_until_ms) is int and now_ms<a.valid_until_ms]
        tokens={(a.track_id,a.continuity_epoch,a.identity,a.valid_until_ms):a for a in current}
        if (len({(a.track_id,a.continuity_epoch) for a in current})!=len(current)
                or len({a.identity for a in current})!=len(current)):
            self.token=None;return None
        if requested_key is not None:
            choices=[t for t in tokens if t[:2]==requested_key]
            self.token=choices[0] if len(choices)==1 else None
        elif self.token not in tokens:
            self.token=next(iter(tokens)) if len(tokens)==1 else None
        return self.token

    def accepts(self,owner,authorizations,*,now_ms):
        token=self.select(authorizations,now_ms=now_ms)
        return isinstance(owner,OwnerDecision) and token is not None and owner.owner_key==token[:2]
