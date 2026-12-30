"""Explicit realtime temporal candidate; isolated state for every observed face.

Uses the existing PassivePAD, TemporalDecision and ActiveChallenge. A gray raw
score can preserve challenge progress on a current quality-gated face, but only
current temporal LIVE plus a valid challenge and member can publish LIVE.
"""
from dataclasses import asdict
import time
from types import SimpleNamespace
from src.core.types import TrackLiveness,PADResult
from src.vision.passive_pad import PassivePAD
from src.vision.active_challenge import ActiveChallenge,ChallengeResult
from src.vision.temporal_decision import TemporalDecision,TemporalConfig
from src.vision.face_detector import VisionError


def crop_has_other_face(face,detections,image,pad_config):
    h,w=image.shape[:2]
    box=PassivePAD._context_box(SimpleNamespace(crop_scale=pad_config.crop_scale,
        min_crop_scale=pad_config.min_crop_scale),face.bbox,w,h)
    if box is None:return False
    x1,y1,x2,y2=box;x2+=1;y2+=1
    return any(other is not face and min(x2,other.bbox[2])>max(x1,other.bbox[0])
        and min(y2,other.bbox[3])>max(y1,other.bbox[1]) for other in detections)


class TrackLivenessChecker:
    def __init__(self,config,optimization,*,pad=None,challenge_factory=None,clock_ms=None,active_challenge=True):
        if type(active_challenge) is not bool:raise ValueError('active_challenge must be boolean')
        self.active_challenge_enabled=active_challenge
        if optimization['settings']['decision_policy']!='temporal_v2':raise ValueError('Select a temporal profile')
        if optimization['settings']['quality']['multiscale_retry']:raise ValueError('Do not combine detector retry with realtime temporal ablation')
        self.config=config;self.optimization=optimization
        self.pad=pad or PassivePAD(config.pad);self.factory=challenge_factory or ActiveChallenge
        self.clock_ms=clock_ms or (lambda:time.monotonic_ns()//1_000_000)
        self.parameters=TemporalConfig(**optimization['settings']['temporal'])
        self._states={};self._cooldowns={};self._last=None;self._diagnostics={}
    def reset(self):self._states={}
    def diagnostics(self):
        from copy import deepcopy
        return deepcopy(self._diagnostics)
    def evaluate(self,frame,detections,tracks,identities):
        try:return self._evaluate(frame,detections,tracks,identities)
        except BaseException:
            self.reset();raise
    def _evaluate(self,frame,detections,tracks,identities):
        if type(frame.timestamp_ms) is not int or (self._last is not None and frame.timestamp_ms<=self._last):
            raise VisionError('Liveness timestamps must increase')
        gap=self._last is not None and frame.timestamp_ms-self._last>=self.parameters.max_gap_ms
        self._last=frame.timestamp_ms
        ids={(i.track_id,i.continuity_epoch):i for i in identities}
        previous=self._states;self._states={};results=[];diags=[]
        self._cooldowns={k:v for k,v in self._cooldowns.items() if frame.timestamp_ms<v}
        for track in tracks:
            key=(track.track_id,track.continuity_epoch);identity=ids.get(key)
            state=previous.get(key)
            if state is None:
                state=dict(temporal=TemporalDecision(self.parameters,live_threshold=self.config.pad.live_threshold,
                    spoof_threshold=self.config.pad.spoof_threshold),challenge=None,member=None)
            temporal=state['temporal'];self._states[key]=state
            now=self.clock_ms();age=now-frame.timestamp_ms
            if type(now) is not int or age<0:raise VisionError('Invalid decision clock')
            face_candidates=[f for f in detections if f.bbox==track.bbox]
            face=face_candidates[0] if len(face_candidates)==1 else None
            reason=None
            if track.tracking_status!='ACTIVE' or track.last_seen_ms!=frame.timestamp_ms:reason='TRACK_'+track.tracking_status
            elif face is None:reason='ASSOCIATION_UNCERTAIN'
            elif gap:reason='OBSERVATION_GAP'
            elif age>self.parameters.max_gap_ms:reason='STALE_FRAME'
            elif track.quality_status!='GOOD' or face.quality_status!='GOOD':reason='LOW_QUALITY'
            elif crop_has_other_face(face,detections,frame.image,self.config.pad):reason='PAD_CROP_OTHER_FACE'
            passive=PADResult(reason=reason or 'NOT_EVALUATED')
            if reason is None:passive=self.pad.check(frame.image,face)
            now=self.clock_ms();age=now-frame.timestamp_ms
            if type(now) is not int or age<0:raise VisionError('Invalid decision clock after PAD')
            if age>self.parameters.max_gap_ms:reason='STALE_FRAME'
            if reason:
                temporal.update(now,'UNKNOWN',face_count=1,track_key=key,quality_good=False,reason=reason)
                current=temporal.invalidate_current(reason,spoof_evidence=passive.status=='SPOOF')
                state['challenge']=None
            else:
                label='UNKNOWN' if passive.status=='UNCERTAIN' else passive.status
                current=temporal.update(now,label,score=passive.live_score,face_count=1,track_key=key,
                    quality_good=passive.live_score is not None,reason=passive.reason)
            confirmed=identity is not None and identity.identity in self.config.recognition.allowed_member_ids
            member=identity.identity if confirmed else None
            if state['member']!=member:state['challenge']=None;state['member']=member
            blocked=bool(reason or passive.live_score is None or current.spoof_veto or passive.status=='SPOOF')
            challenge=None
            if blocked or not confirmed or not self.active_challenge_enabled:
                state['challenge']=None
            elif frame.timestamp_ms>=self._cooldowns.get(key,0):
                if state['challenge'] is None and passive.status=='LIVE':state['challenge']=self.factory(self.config.challenge)
                if state['challenge'] is not None:
                    # Challenge TTL is anchored to this observation's host
                    # arrival, matching AuthorizationPolicy's source deadline.
                    # Inference time is still checked separately by age/now.
                    challenge=state['challenge'].observe(face,frame.timestamp_ms)
                    if challenge.status in ('FAILED','EXPIRED'):
                        self._cooldowns[key]=now+self.config.challenge.retry_cooldown_ms;state['challenge']=None
            if challenge is not None and challenge.status=='PASSED':
                if type(challenge.valid_until_ms) is not int:
                    raise VisionError('Challenge passed without current validity')
                if now>=challenge.valid_until_ms:
                    # A valid source observation can expire during inference.
                    # Publish expiry and revoke; never refresh its deadline.
                    challenge=ChallengeResult('EXPIRED','','VALIDITY_EXPIRED',
                        challenge.step_index,challenge.total_steps,None)
                    self._cooldowns[key]=now+self.config.challenge.retry_cooldown_ms
                    state['challenge']=None
            passed=challenge is not None and challenge.status=='PASSED' and current.current_live_allowed and confirmed and not blocked
            why=(reason or ('IDENTITY_NOT_CONFIRMED' if not confirmed else
                'PAD_AND_CHALLENGE_PASSED' if passed else current.reason if not current.current_live_allowed else
                'PASSIVE_LIVE_NO_CHALLENGE' if not self.active_challenge_enabled and passive.status=='LIVE' else
                challenge.reason if challenge else 'CHALLENGE_REQUIRED'))
            results.append(TrackLiveness(track.track_id,track.continuity_epoch,
                status='LIVE' if passed else 'SPOOF' if current.status=='SPOOF' else 'UNCERTAIN',
                passive_status=passive.status,live_score=passive.live_score,
                challenge_status=challenge.status if challenge else 'CANCELLED' if blocked else 'DISABLED' if not self.active_challenge_enabled else 'COOLDOWN' if now<self._cooldowns.get(key,0) else 'NOT_STARTED',
                prompt=challenge.prompt if challenge else '',reason=why,
                step_index=challenge.step_index if challenge else 0,total_steps=challenge.total_steps if challenge else 0,
                valid_until_ms=challenge.valid_until_ms if passed else None,
                pad_temporal_status=current.status,pad_spoof_veto=current.spoof_veto,
                pad_valid_until_ms=current.valid_until_ms))
            diags.append(dict(track_id=track.track_id,continuity_epoch=track.continuity_epoch,identity=member,
                raw_pad=asdict(passive),temporal=asdict(current),challenge_reset_reason=why if blocked else None,
                decision_timestamp_ms=now,evidence_age_ms=age,
                challenge_observation_timestamp_ms=frame.timestamp_ms if self.active_challenge_enabled else None,
                authorization='NOT_MEASURED_IN_THIS_MODULE'))
        self._diagnostics=dict(profile=self.optimization,active_challenge_enabled=self.active_challenge_enabled,tracks=diags)
        return tuple(results)
