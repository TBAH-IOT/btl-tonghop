"""Local face asset provenance and split validation, independent of predictions."""
import hashlib,json
from pathlib import Path

FIELDS = {'sample_id','face_identity','presenter_id','session_id','capture_camera',
          'presentation_type','source_asset_id','display_device','split','file_path','notes','verification'}
PRESENTATIONS = {'ORIGINAL_IMAGE','ORIGINAL_VIDEO','LIVE','PHONE_PHOTO','REPLAY_VIDEO','PRINT','UNVERIFIED'}

def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def validate_manifest(path,root):
    root=Path(root).resolve(); payload=json.loads(Path(path).read_text())
    if not isinstance(payload,dict) or set(payload)!={'schema_version','samples'} or payload['schema_version']!=1:
        raise ValueError('Dataset needs schema_version1 and samples')
    if not isinstance(payload['samples'],list) or not payload['samples']:
        raise ValueError('Manifest samples cannot be empty')
    seen=set(); sessions={}; assets={}; file_splits={}; rows=[]
    for original in payload['samples']:
        if not isinstance(original,dict) or set(original)!=FIELDS:
            raise ValueError('Manifest sample fields mismatch')
        row=dict(original)
        if any(not isinstance(row[k],str) for k in FIELDS):raise ValueError('Manifest fields must be strings')
        for k in FIELDS-{'notes','presenter_id'}:
            if not row[k].strip():raise ValueError(f'Missing {k}')
        if row['sample_id'] in seen:raise ValueError('Duplicate sample_id')
        seen.add(row['sample_id'])
        if row['split'] not in ('enroll','validation','test'):raise ValueError('Invalid split')
        if row['verification'] not in ('VERIFIED','UNVERIFIED'):raise ValueError('Invalid verification')
        if row['presentation_type'] not in PRESENTATIONS:raise ValueError('Invalid presentation type')
        if row['presentation_type'] in ('PHONE_PHOTO','REPLAY_VIDEO') and row['display_device'] in ('NONE','UNKNOWN'):
            raise ValueError('Screen presentation needs a display device')
        if row['presentation_type']=='PRINT' and row['display_device']!='NONE':
            raise ValueError('PRINT is a physical paper, not an image on a screen')
        suffix=Path(row['file_path']).suffix.lower()
        if row['presentation_type']=='ORIGINAL_VIDEO' and suffix not in ('.mp4','.avi','.mov','.mkv','.webm'):
            raise ValueError('Original video must have a video extension')
        if row['presentation_type'] in ('LIVE','PHONE_PHOTO','PRINT','REPLAY_VIDEO') and row['capture_camera'] in ('NONE','UNKNOWN') and row['verification']=='VERIFIED':
            raise ValueError('Verified presentation needs the recording camera, not merely a source file')
        candidate=(root/row['file_path']).resolve()
        if not candidate.is_relative_to(root) or not candidate.is_file():raise ValueError('Asset must be a file inside dataset root')
        checksum=sha256(candidate)
        for key,lookup in (((row['face_identity'],row['session_id']),sessions),
                           (row['source_asset_id'],assets),(checksum,file_splits)):
            if key in lookup and lookup[key]!=row['split']:raise ValueError('Session/source/content leaks between splits')
            lookup[key]=row['split']
        row.update(resolved_path=str(candidate),file_sha256=checksum)
        rows.append(row)
    return rows
