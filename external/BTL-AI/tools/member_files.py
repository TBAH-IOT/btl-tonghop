"""Local file import/review/publish and identity evaluation; no camera access."""
import argparse,json,math,os
from collections import Counter
from dataclasses import replace,asdict
import hashlib
from pathlib import Path
import cv2
import numpy as np
from src.config import load_config
from src.dataset import validate_manifest,sha256
from src.registry import ALLOWED_IDS
from src.vision.face_detector import FaceDetector
from src.vision.face_recognizer import SFaceEncoder,load_gallery,save_gallery,match_embedding
from src.vision.enrollment import EnrollmentCollector


def private_json(path,value):
    path=Path(path);path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')


def images(row,interval_ms,max_frames=400):
    path=row['resolved_path']
    if Path(path).suffix.lower() in ('.png','.jpg','.jpeg','.bmp','.webp'):
        image=cv2.imread(path)
        if image is None:raise ValueError('Unreadable image')
        yield 0,image
    else:
        cap=cv2.VideoCapture(path)
        try:
            if not cap.isOpened():raise ValueError('Unreadable video')
            # Browser WebM can report FPS=1000 and an invalid frame count. Decode
            # sequentially and sample presentation timestamps, never nominal FPS.
            previous=None; next_sample=0; saved=0; decoded=0; advanced=False
            while saved<max_frames:
                ok,image=cap.read()
                if not ok:break
                timestamp=cap.get(cv2.CAP_PROP_POS_MSEC)
                if (not math.isfinite(timestamp) or timestamp<0
                        or (previous is not None and timestamp<previous)):
                    raise ValueError('Video presentation timestamps invalid; no FPS guessing')
                if previous is not None and timestamp>previous:advanced=True
                previous=timestamp;decoded+=1
                if timestamp>=next_sample:
                    yield round(timestamp),image;saved+=1
                    next_sample=timestamp+interval_ms
            if decoded>1 and not advanced:
                raise ValueError('Video presentation timestamps did not advance')
        finally:cap.release()


def prepare(config,rows,member,output,*,minimum=20,limit=40,encoder=None,detector=None):
    if member not in config.recognition.allowed_member_ids:raise ValueError('Member outside allowlist')
    if not 1<=minimum<=limit<=config.recognition.max_templates_per_member:raise ValueError('Invalid template bounds')
    selected=[r for r in rows if r['face_identity']==member]
    if not selected:raise ValueError('No labelled samples for this identity')
    # Every requested asset must be enroll/original/verified; never silently import test data.
    if any(r['split']!='enroll' or r['verification']!='VERIFIED' or r['presentation_type'] not in ('ORIGINAL_IMAGE','ORIGINAL_VIDEO') for r in selected):
        raise ValueError('Import requires VERIFIED original enrollment assets only')
    detector=detector or FaceDetector(config.face_detector);encoder=encoder or SFaceEncoder(config.recognition)
    vectors=[]; provenance=[]; counts=Counter();pose_counts=Counter();anchor=None
    pose=EnrollmentCollector(config.enrollment,encoder)
    for row in selected:
        for timestamp,image in images(row,config.enrollment.sample_interval_ms):
            if len(vectors)>=limit:break
            faces=detector.detect(image)
            if len(faces)!=1:
                counts['NO_FACE' if not faces else 'MULTI_FACE_REVIEW_REQUIRED']+=1;continue
            face=faces[0]
            if face.quality_status!='GOOD':
                counts.update(face.quality_reasons);continue
            direction=pose._pose(face)
            if direction is None:counts['INVALID_LANDMARKS']+=1;continue
            points=face.landmarks
            offset=abs((points[2][0]-(points[0][0]+points[1][0])/2)/(points[1][0]-points[0][0]))
            if offset>3*config.enrollment.yaw_threshold:
                counts['EXTREME_POSE']+=1;continue
            # Keep enrollment's existing broad left/center/right convention.
            vector=EnrollmentCollector._vector(encoder.encode(image,face))
            if anchor is not None and EnrollmentCollector._cosine(anchor,vector)<config.enrollment.min_subject_similarity:
                counts['SUBJECT_MISMATCH']+=1;continue
            if any(EnrollmentCollector._cosine(v,vector)>=config.enrollment.duplicate_cosine_threshold for v in vectors):
                counts['DUPLICATE']+=1;continue
            if anchor is None:anchor=vector
            vectors.append(vector);pose_counts[direction]+=1
            provenance.append(dict(sample_id=row['sample_id'],face_identity=row['face_identity'],source_asset_id=row['source_asset_id'],
                file_path=row['resolved_path'],file_sha256=row['file_sha256'],session_id=row['session_id'],
                video_timestamp_ms=timestamp,pose=direction))
            counts['ACCEPTED']+=1
    report=dict(schema_version=1,member_id=member,scope='FILE_ENROLLMENT_NOT_CAMERA_AUTHENTICATION',
        model_sha256=config.recognition.model_sha256,
        config_sha256=hashlib.sha256(json.dumps(asdict(config),sort_keys=True,default=str).encode()).hexdigest(),
        accepted=len(vectors),minimum=minimum,limit=limit,counts=dict(counts),pose_counts=dict(pose_counts),
        eligible=len(vectors)>=minimum,identity_review='REQUIRED_BEFORE_PUBLISH',provenance=provenance,
        existing_gallery_sha256=sha256(config.recognition.database_path) if config.recognition.database_path.exists() else None,
        allowed_member_ids=list(config.recognition.allowed_member_ids))
    output=Path(output);output.mkdir(mode=0o700,parents=True,exist_ok=False)
    if vectors:
        save_gallery(output/'candidate.npz',{member:np.stack(vectors)},config.recognition.model_sha256,
                     config.recognition.allowed_member_ids,config.recognition.max_templates_per_member)
        report['candidate_sha256']=sha256(output/'candidate.npz')
    private_json(output/'review.json',report)
    return report


def publish(config,bundle,output,confirmed_identity,base_gallery=None):
    bundle=Path(bundle);r=json.loads((bundle/'review.json').read_text())
    if confirmed_identity!=r['member_id'] or confirmed_identity not in config.recognition.allowed_member_ids:
        raise ValueError('Operator must confirm the candidate identity')
    if (not r['eligible'] or r['model_sha256']!=config.recognition.model_sha256
            or r['config_sha256']!=hashlib.sha256(json.dumps(asdict(config),sort_keys=True,default=str).encode()).hexdigest()
            or r['allowed_member_ids']!=list(config.recognition.allowed_member_ids)
            or sha256(bundle/'candidate.npz')!=r['candidate_sha256']):raise ValueError('Stale/ineligible candidate')
    for item in r['provenance']:
        if sha256(item['file_path'])!=item['file_sha256']:raise ValueError('Source changed since review')
    current=sha256(config.recognition.database_path) if config.recognition.database_path.exists() else None
    if current!=r['existing_gallery_sha256']:raise ValueError('Configured gallery changed since review')
    base=Path(base_gallery) if base_gallery else config.recognition.database_path
    gallery=load_gallery(base,config.recognition.model_sha256,config.recognition.allowed_member_ids,config.recognition.max_templates_per_member)
    if confirmed_identity in gallery:raise ValueError('Member already enrolled; publish a reviewed replacement separately')
    candidate=load_gallery(bundle/'candidate.npz',config.recognition.model_sha256,config.recognition.allowed_member_ids,config.recognition.max_templates_per_member)
    if set(candidate)!={confirmed_identity} or len(candidate[confirmed_identity])!=r['accepted'] or r['accepted']<r['minimum']:
        raise ValueError('Candidate count/identity differs from review')
    gallery.update(candidate)
    output=Path(output)
    # A new directory is a transaction containing both gallery and provenance.
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    try:
        inherited=[]
        base_provenance=base.parent/'provenance.json'
        if base_provenance.is_file():
            old=json.loads(base_provenance.read_text())
            if old.get('gallery_sha256')!=sha256(base):raise ValueError('Base gallery provenance mismatch')
            inherited=old['enrolled_sources']
        private_json(output/'provenance.json',dict(review=r,confirmed_identity=confirmed_identity,
            base_gallery_sha256=sha256(base) if base.exists() else None,
            enrolled_sources=inherited+r['provenance'],legacy_base_without_provenance=base.exists() and not base_provenance.exists()))
        save_gallery(output/'members.npz',gallery,config.recognition.model_sha256,
                     config.recognition.allowed_member_ids,config.recognition.max_templates_per_member)
        provenance=json.loads((output/'provenance.json').read_text())
        provenance['gallery_sha256']=sha256(output/'members.npz')
        # This directory is new and unpublished; gallery/provenance are committed together.
        (output/'provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2)+'\n')
    except BaseException:
        for name in ('members.npz','provenance.json'):
            p=output/name
            if p.exists():p.unlink()
        output.rmdir();raise
    return output/'members.npz'


def evaluate(config,rows,output,*,encoder=None,detector=None):
    selected=[r for r in rows if r['split'] in ('validation','test') and r['verification']=='VERIFIED']
    if not selected:raise ValueError('No verified validation/test assets')
    detector=detector or FaceDetector(config.face_detector);encoder=encoder or SFaceEncoder(config.recognition)
    gallery=load_gallery(config.recognition.database_path,config.recognition.model_sha256,
                         config.recognition.allowed_member_ids,config.recognition.max_templates_per_member)
    if not gallery:raise ValueError('Gallery is empty')
    source_record=config.recognition.database_path.parent/'provenance.json'
    if not source_record.is_file():raise ValueError('Evaluation requires import provenance alongside gallery')
    source=json.loads(source_record.read_text())
    if source.get('gallery_sha256')!=sha256(config.recognition.database_path):raise ValueError('Gallery provenance mismatch')
    enrolled=source['enrolled_sources']
    for row in selected:
        if any(row['file_sha256']==s['file_sha256'] or row['source_asset_id']==s['source_asset_id']
               or (row['face_identity'],row['session_id'])==(s['face_identity'],s['session_id'])
               for s in enrolled):raise ValueError('Evaluation asset overlaps enrollment source/session')
    result=[]
    for row in selected:
        outcomes=Counter()
        for timestamp,image in images(row,config.enrollment.sample_interval_ms):
            faces=detector.detect(image)
            if len(faces)!=1:outcomes['NO_FACE' if not faces else 'MULTI_FACE']+=1;continue
            if faces[0].quality_status!='GOOD':outcomes['LOW_QUALITY']+=1;continue
            match=match_embedding(encoder.encode(image,faces[0]),gallery,config.recognition.similarity_threshold,config.recognition.match_margin)
            outcomes[match.identity]+=1
        result.append(dict(sample_id=row['sample_id'],expected_identity=row['face_identity'],split=row['split'],
            file_sha256=row['file_sha256'],sampled_frame_outcomes=dict(outcomes)))
    doc=dict(scope='FILE_IDENTITY_DIAGNOSTICS; no PAD or direct-camera authentication',
        model_sha256=config.recognition.model_sha256,gallery_sha256=sha256(config.recognition.database_path),
        assets=len(result),results=result,limits='Video frames are correlated; no recognition accuracy or authorization measured')
    private_json(output,doc);return doc


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    validate=sub.add_parser('validate');validate.add_argument('--manifest',type=Path,required=True);validate.add_argument('--root',type=Path,required=True)
    for name in ('prepare','evaluate'):
        s=sub.add_parser(name);s.add_argument('--manifest',type=Path,required=True);s.add_argument('--root',type=Path,required=True)
        s.add_argument('--config',type=Path,default=Path('config/team_members.yaml'));s.add_argument('--gallery',type=Path);s.add_argument('--output',type=Path,required=True)
        if name=='prepare':
            s.add_argument('--member',choices=ALLOWED_IDS,required=True);s.add_argument('--minimum',type=int,default=20);s.add_argument('--limit',type=int,default=40)
    s=sub.add_parser('publish');s.add_argument('--config',type=Path,default=Path('config/team_members.yaml'));s.add_argument('--bundle',type=Path,required=True)
    s.add_argument('--confirm-identity',choices=ALLOWED_IDS,required=True);s.add_argument('--output',type=Path,required=True);s.add_argument('--base-gallery',type=Path)
    a=p.parse_args(argv)
    try:
        if a.command=='validate':
            rows=validate_manifest(a.manifest,a.root);print(json.dumps({'assets':len(rows),'splits':dict(Counter(r['split'] for r in rows))}));return 0
        c=load_config(a.config)
        if getattr(a,'gallery',None):c=replace(c,recognition=replace(c.recognition,database_path=a.gallery.resolve()))
        if a.command=='publish':print(publish(c,a.bundle,a.output,a.confirm_identity,a.base_gallery));return 0
        rows=validate_manifest(a.manifest,a.root)
        r=prepare(c,rows,a.member,a.output,minimum=a.minimum,limit=a.limit) if a.command=='prepare' else evaluate(c,rows,a.output)
        print(json.dumps({k:v for k,v in r.items() if k not in ('provenance','results')},ensure_ascii=False,indent=2));return 0
    except (ValueError,RuntimeError,OSError,KeyError) as exc:
        print(f'Không thể xử lý file: {exc}');return 2
if __name__=='__main__':raise SystemExit(main())
