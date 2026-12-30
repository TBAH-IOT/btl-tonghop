"""Solo PAD protocol: 10 operator LIVE + 20 phone photos + 20 replay trials."""
from datetime import datetime,timezone
import json,math,re
from pathlib import Path
from uuid import uuid4
from src.dataset import validate_manifest
from src.registry import TEAM_IDS
from evaluation.pad_protocol import (configured_fingerprint,digest,file_hash,write_json,append_csv,
    ALL_TRIAL_COLUMNS,frame_columns,check_run,read_json)
from evaluation.pad_settings import load_optimization


def plan_team(directory,config_path,asset_manifest,root,*,operator_id,operator_session,
              camera_id,display_id,seconds=8,profile='temporal_negative_latch',
              phase='pilot',validation=None):
    for value in (operator_id,operator_session,camera_id,display_id):
        if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',value):raise ValueError('IDs must be explicit stable identifiers')
    if operator_id in TEAM_IDS:raise ValueError('Use a neutral operator ID; membership is not assumed by this protocol')
    if isinstance(seconds,bool) or not math.isfinite(seconds) or not 5<=seconds<=10:raise ValueError('Window must be 5-10s')
    if phase not in ('pilot','test'):raise ValueError('phase pilot/test required')
    rows=validate_manifest(asset_manifest,root)
    split='validation' if phase=='pilot' else 'test'
    options=load_optimization(Path(__file__).resolve().parents[1]/'config/pad_optimization.yaml',profile)
    fp=json.loads(json.dumps(configured_fingerprint(config_path,options),default=str))
    selected={}
    for identity in TEAM_IDS:
        images=[r for r in rows if r['face_identity']==identity and r['split']==split and r['verification']=='VERIFIED' and r['presentation_type']=='ORIGINAL_IMAGE']
        videos=[r for r in rows if r['face_identity']==identity and r['split']==split and r['verification']=='VERIFIED' and r['presentation_type']=='ORIGINAL_VIDEO']
        if not images or not videos:raise ValueError(f'{identity}: need reviewed original image AND video in {split}')
        selected[identity]={'PHONE_PHOTO':images,'REPLAY_VIDEO':videos}
    freeze=None
    if phase=='test':
        if validation is None:raise ValueError('Held-out test requires a frozen team50 pilot')
        prior,old_manifest=check_run(validation)
        freeze=read_json(Path(validation)/'freeze.json')
        if prior.get('protocol')!='team50_v1' or prior['phase']!='pilot':raise ValueError('Expected reviewed team50 pilot')
        if freeze['fingerprint_sha256']!=digest(fp) or freeze['trials_sha256']!=file_hash(Path(validation)/'trials.csv') or freeze['frames_sha256']!=file_hash(Path(validation)/'frame_predictions.csv'):
            raise ValueError('Frozen pilot code/config/data changed')
        if seconds!=prior['duration_seconds']:raise ValueError('Keep frozen decision window')
        oldids={r['source_id'] for r in old_manifest}
        oldhashes={r['file_sha256'] for r in prior['team_assets']}
        oldsessions={(r['face_identity'],r['session_id']) for r in prior['team_assets']}
        if operator_session==prior['operator_session']:raise ValueError('LIVE test needs a new operator session')
        for groups in selected.values():
            for assets in groups.values():
                for row in assets:
                    if row['source_asset_id'] in oldids or row['file_sha256'] in oldhashes or (row['face_identity'],row['session_id']) in oldsessions:
                        raise ValueError('Test source/session/content overlaps pilot')
    run_id=f'pad_team_{phase}_{datetime.now(timezone.utc):%Y%m%dT%H%M%S}_{uuid4().hex[:8]}'
    manifest=[]
    def add(group,person,truth,attack,index,source,notes):
        manifest.append(dict(run_id=run_id,trial_id=f'{group}_{person}_{index:03d}',person_id=person,
            ground_truth=truth,attack_type=attack,lighting='normal',distance_cm=60,angle_deg=0,
            display_device=display_id if attack!='NONE' else 'NONE',source_id=source,phase=phase,
            duration_seconds=seconds,repeat_of='',notes=notes))
    for i in range(10):add('T01',operator_id,'LIVE','NONE',i+1,operator_session,
        f'Operator membership NOT_ASSUMED; camera={camera_id}; show only the direct live face')
    assets={}
    for group,attack in (('T03','PHONE_PHOTO'),('T04','REPLAY_VIDEO')):
        for person in TEAM_IDS:
            for i in range(5):
                row=selected[person][attack][i%len(selected[person][attack])]
                assets[row['sample_id']]=row
                add(group,person,'SPOOF',attack,i+1,row['source_asset_id'],
                    f"face_identity={person}; source_file={row['file_path']}; camera={camera_id}; "
                    +('STATIC PHOTO; ' if attack=='PHONE_PHOTO' else 'PLAY CONTINUOUSLY; ')
                    +'REAL FACE OUTSIDE FRAME; source identity reviewed, presentation still operator-declared')
    config=dict(schema_version=3,protocol='team50_v1',run_id=run_id,phase=phase,
        subjects=[operator_id,*TEAM_IDS],operator_id=operator_id,operator_session=operator_session,
        camera_id=camera_id,display_id=display_id,trials_planned=50,duration_seconds=seconds,
        planned_per_group={'NONE':10,'PHONE_PHOTO':20,'REPLAY_VIDEO':20,'PRINT':0},
        print_status='NOT_TESTED',fingerprint=fp,fingerprint_sha256=digest(fp),
        manifest_sha256=digest(manifest),optimization=options,validation=freeze,
        team_assets=list(assets.values()),team_assets_sha256=digest(list(assets.values())),
        source_manifest_path=str(Path(asset_manifest).resolve()),source_manifest_sha256=file_hash(asset_manifest),
        scope='SOLO_PASSIVE_AND_TEMPORAL_PAD; IDENTITY/CHALLENGE/AUTHORIZATION/COMMAND NOT_MEASURED')
    directory=Path(directory);directory.mkdir(mode=0o700,parents=True,exist_ok=False)
    write_json(directory/'config.json',config,exclusive=True);write_json(directory/'manifest.json',manifest,exclusive=True)
    append_csv(directory/'trials.csv',ALL_TRIAL_COLUMNS,[]);append_csv(directory/'frame_predictions.csv',frame_columns(config),[])
    return run_id


def validate_team(config,manifest,*,runtime=False):
    if config.get('protocol')!='team50_v1':return
    if config['team_assets_sha256']!=digest(config['team_assets']):raise ValueError('Team assets record changed')
    counts={k:sum(r['attack_type']==k for r in manifest) for k in ('NONE','PHONE_PHOTO','REPLAY_VIDEO','PRINT')}
    if counts!={'NONE':10,'PHONE_PHOTO':20,'REPLAY_VIDEO':20,'PRINT':0} or len(manifest)!=50:raise ValueError('Team50 manifest counts changed')
    for person in TEAM_IDS:
        for attack in ('PHONE_PHOTO','REPLAY_VIDEO'):
            if sum(r['person_id']==person and r['attack_type']==attack for r in manifest)!=5:raise ValueError('Expected five attacks per identity/type')
    if any(r['person_id']!=config['operator_id'] for r in manifest if r['attack_type']=='NONE'):
        raise ValueError('LIVE operator identity changed')
    if runtime:
        if file_hash(config['source_manifest_path'])!=config['source_manifest_sha256']:raise ValueError('Source manifest changed')
        for row in config['team_assets']:
            if file_hash(row['resolved_path'])!=row['file_sha256']:raise ValueError('Source asset changed')
