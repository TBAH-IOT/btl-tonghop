"""Sync the private collection inbox to the local project; never enroll automatically."""
import argparse,hashlib,json,os,re,shutil,tempfile,time,urllib.request,urllib.parse
from datetime import datetime,timezone
from pathlib import Path
from src.config import ROOT
from src.dataset import validate_manifest
from src.registry import TEAM_IDS

DEFAULT_CREDENTIALS=ROOT/'outputs/collection_cloud/credentials.json'
DEFAULT_ROOT=ROOT/'data/raw/collection_cloud_v2'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def private_write(path,data):
    path=Path(path);path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as f:f.write(data)

class Client:
    def __init__(self,credentials):
        self.credentials=credentials;self.base=credentials['base_url'].rstrip('/')
        url=urllib.parse.urlsplit(self.base)
        if url.scheme!='https' or url.username or url.query or url.fragment or url.path:raise ValueError('Use the exact HTTPS site origin')
        self.opener=urllib.request.build_opener(NoRedirect())
    def request(self,path,method='GET',data=None):
        if not path.startswith('/api/') or path.startswith('//'):raise ValueError('Invalid API route')
        req=urllib.request.Request(self.base+path,data=data,method=method,headers={'Authorization':'Bearer '+self.credentials['admin_key'],'Content-Type':'application/octet-stream','User-Agent':'Mozilla/5.0 CollectionProject/2'})
        return self.opener.open(req,timeout=120)
    def records(self):
        result=[];cursor=None;seen=set()
        while True:
            query='?cursor='+urllib.parse.quote(cursor,safe='') if cursor else ''
            with self.request('/api/admin/records'+query) as r:page=json.load(r)
            result.extend(page['records']);cursor=page.get('cursor')
            if not cursor:return result
            if cursor in seen or len(result)>5000:raise ValueError('Invalid pagination')
            seen.add(cursor)
    def ack(self,receipt):
        with self.request('/api/admin/ack/'+receipt,'POST',b'') as response:json.load(response)

def validate_record(record):
    person=record.get('person_id');sid=record.get('session',{}).get('session_id','');a=record.get('asset',{});receipt=record.get('receipt_id','')
    split=record.get('session',{}).get('split')
    if person not in TEAM_IDS or split not in ('enroll','validation','test') or not re.fullmatch(r'[a-f0-9]{64}',receipt):raise ValueError('Invalid cloud record')
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,180}',sid) or not sid.startswith(person+'_'):raise ValueError('Invalid session path')
    if not re.fullmatch(r'(?:photo_[0-9]{3}\.jpg|video_[0-9]{3}\.(?:webm|mp4))',a.get('name','')):raise ValueError('Invalid asset filename')
    if not isinstance(a.get('bytes'),int) or not 0<a['bytes']<=32*1024*1024 or not re.fullmatch('[a-f0-9]{64}',record.get('sha256','')):raise ValueError('Invalid size or hash')
    if record.get('verification')!='UNVERIFIED':raise ValueError('Cloud data must await local group review')
    return person,split,sid,a,receipt

def pull(client,root=DEFAULT_ROOT):
    root=Path(root).resolve();root.mkdir(mode=0o700,parents=True,exist_ok=True)
    records=client.records();rows=[];downloaded=0;acknowledge=[]
    for record in records:
        person,split,sid,asset,receipt=validate_record(record)
        directory=root/person/split/sid;directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        target=directory/asset['name']
        if target.exists():
            if hashlib.sha256(target.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('Existing local asset differs; retained without overwriting')
        else:
            fd,temp=tempfile.mkstemp(prefix='.download-',dir=directory)
            try:
                total=0;digest=hashlib.sha256()
                with os.fdopen(fd,'wb') as out,client.request('/api/files/'+receipt) as response:
                    while chunk:=response.read(1024*1024):
                        total+=len(chunk)
                        if total>asset['bytes']:raise ValueError('Downloaded media exceeds declared size')
                        digest.update(chunk);out.write(chunk)
                if total!=asset['bytes'] or digest.hexdigest()!=record['sha256']:raise ValueError('Downloaded asset failed SHA256 verification')
                os.link(temp,target);downloaded+=1
            finally:Path(temp).unlink(missing_ok=True)
        session=dict(record['session'],identity_confirmed=False,review_status='PENDING_GROUP_REVIEW')
        session_path=directory/'session.json'
        if not session_path.exists():private_write(session_path,(json.dumps(session,ensure_ascii=False,indent=2)+'\n').encode())
        sidecar=directory/(asset['name']+'.receipt.json')
        if not sidecar.exists():private_write(sidecar,(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode())
        rows.append(dict(sample_id=receipt,face_identity=person,presenter_id=person,session_id=sid,capture_camera=session['capture_camera'],presentation_type='ORIGINAL_IMAGE' if asset['kind']=='photo' else 'ORIGINAL_VIDEO',source_asset_id='sha256_'+record['sha256'],display_device='NONE',split=split,file_path=str(target.relative_to(root)),notes='Cloud collection, group review required; not PAD ground truth',verification='UNVERIFIED'))
        if not record.get('project_downloaded_at'):acknowledge.append(receipt)
    manifest=None
    if rows and downloaded:
        directory=ROOT/'data/processed/collection_cloud';directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');manifest=directory/f'manifest_{stamp}.json'
        private_write(manifest,(json.dumps(dict(schema_version=1,samples=rows),ensure_ascii=False,indent=2)+'\n').encode())
        validate_manifest(manifest,root)
    if hasattr(client,'ack'):
        for receipt in acknowledge:client.ack(receipt)
    return dict(remote_files=len(records),new_files=downloaded,manifest=str(manifest) if manifest else None,verification='UNVERIFIED')

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--credentials',type=Path,default=DEFAULT_CREDENTIALS)
    commands=parser.add_subparsers(dest='command',required=True)
    p=commands.add_parser('pull');p.add_argument('--root',type=Path,default=DEFAULT_ROOT);p.add_argument('--watch',type=float,default=0)
    commands.add_parser('seed-runtime');commands.add_parser('probe');commands.add_parser('links')
    args=parser.parse_args(argv)
    try:
        if args.credentials.stat().st_mode&0o077:raise ValueError('Credentials must have permissions 600')
        credentials=json.loads(args.credentials.read_text());client=Client(credentials)
        if args.command=='links':
            destination=args.credentials.parent/'participant-links.txt'
            text='\n'.join(f"{person}: {client.base}/#person={person}&key={urllib.parse.quote(key,safe='')}" for person,key in credentials['invites'].items())+'\n'
            private_write(destination,text.encode());print(f'Private participant links saved: {destination}');return 0
        if args.command=='probe':
            with client.request('/api/admin/storage-probe','POST',b'') as r:print(json.load(r))
            return 0
        if args.command=='seed-runtime':
            directory=ROOT/'web/face-collection/dist/vendor'
            for file in sorted(directory.rglob('*')):
                if file.is_file():
                    with client.request('/api/admin/vendor/'+str(file.relative_to(directory)),'PUT',file.read_bytes()) as r:json.load(r)
                    print('Runtime asset ready:',file.name)
            return 0
        if args.watch and args.watch<10:raise ValueError('Watch interval must be at least 10 seconds')
        while True:
            try:print(json.dumps(pull(client,args.root)),flush=True)
            except (OSError,ValueError,KeyError) as exc:
                if not args.watch:raise
                print(f'Sync pending; retrying: {type(exc).__name__}',flush=True)
            if not args.watch:return 0
            time.sleep(args.watch)
    except KeyboardInterrupt:return 0
    except (OSError,ValueError,KeyError) as exc:print(f'Collection sync failed: {type(exc).__name__}: {str(exc)[:160]}');return 2
if __name__=='__main__':raise SystemExit(main())
