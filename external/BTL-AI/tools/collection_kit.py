"""Prepare local remote-collection folders and build reviewed original-asset labels."""
import argparse,json
from pathlib import Path
from src.registry import TEAM_IDS,MEMBERS
from src.dataset import validate_manifest
from tools.member_files import private_json

SESSIONS=(('E01','enroll'),('E02','enroll'),('V01','validation'),('V02','validation'),('T01','test'),('T02','test'))
EXTENSIONS={'.mp4','.mov','.mkv','.avi','.webm','.jpg','.jpeg','.png'}

def create(root):
    root=Path(root);root.mkdir(mode=0o700,parents=True,exist_ok=False)
    for member in MEMBERS:
        if member.member_id not in TEAM_IDS:continue
        for session,split in SESSIONS:
            d=root/member.member_id/split/session;d.mkdir(mode=0o700,parents=True)
            private_json(d/'session.json',dict(person_id=member.member_id,display_name=member.display_name,
                session_id=f'{member.member_id}_{session}',split=split,capture_camera='UNKNOWN',
                recorded_at='TO_FILL',lighting='TO_FILL',notes='',identity_confirmed=False,
                consent_to_local_project_use=False,presentation_type='ORIGINAL_VIDEO'))
    return root


def build(root,output):
    root=Path(root).resolve();samples=[]
    for path in sorted(root.rglob('session.json')):
        session=json.loads(path.read_text())
        if not session.get('identity_confirmed') is True or not session.get('consent_to_local_project_use') is True:
            continue
        person=session['person_id'];split=session['split']
        if person not in TEAM_IDS or split not in ('enroll','validation','test'):raise ValueError('Invalid identity or split')
        if path.parent.parent.name!=split or path.parent.parent.parent.name!=person:raise ValueError('Folder and session labels disagree')
        if session['capture_camera'] in ('UNKNOWN','NONE','TO_FILL') or session['recorded_at']=='TO_FILL' or session['lighting']=='TO_FILL':
            raise ValueError('Complete recording camera/date/lighting before labelling')
        for file in sorted(path.parent.iterdir()):
            if file.suffix.lower() not in EXTENSIONS:continue
            kind='ORIGINAL_IMAGE' if file.suffix.lower() in ('.jpg','.jpeg','.png') else 'ORIGINAL_VIDEO'
            relative=str(file.relative_to(root));identifier=f'{person}_{path.parent.name}_{file.name}'
            samples.append(dict(sample_id=identifier,face_identity=person,presenter_id=person,
                session_id=session['session_id'],capture_camera=session['capture_camera'],
                presentation_type=kind,source_asset_id=identifier,display_device='NONE',split=split,
                file_path=relative,notes=f"Recorded {session['recorded_at']}; {session['lighting']}; {session['notes']}",verification='VERIFIED'))
    if not samples:raise ValueError('No reviewed original assets; fill session.json after receiving files')
    # Validate in a temporary file before publishing the manifest. All source stays untouched.
    import tempfile,os
    with tempfile.TemporaryDirectory() as d:
        temp=Path(d)/'manifest.json';temp.write_text(json.dumps(dict(schema_version=1,samples=samples)))
        validate_manifest(temp,root)
    private_json(output,dict(schema_version=1,samples=samples))
    return len(samples)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True)
    c=s.add_parser('create');c.add_argument('--output',type=Path,required=True)
    b=s.add_parser('manifest');b.add_argument('--root',type=Path,required=True);b.add_argument('--output',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        print(create(a.output) if a.command=='create' else f'Assets labelled: {build(a.root,a.output)}');return 0
    except (ValueError,OSError,KeyError) as exc:print(str(exc));return 2
if __name__=='__main__':raise SystemExit(main())
