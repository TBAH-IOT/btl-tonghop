"""Explicit per-trial recording of actual MiniFASNet inputs, local and bounded.

No inference/quality/decision parameter changes. A net proxy copies the exact
float32 model input; a successful numeric frame callback commits eligible PNGs.
Default execution never constructs this recorder. Deletion is confined to an
owned capture directory opened with directory FDs and no symlink traversal.
"""

from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import uuid

import numpy as np


class CropCaptureError(ValueError):
    pass


PURPOSE = 'PAD_SCORE_CROP_AUDIT_LOCAL_INPUTS'
CAPTURE_ID = re.compile(r'crop_[0-9a-f]{32}\Z')
PNG_NAME = re.compile(r'input-([0-9]{6})\.png\Z')
NOFOLLOW = os.O_NOFOLLOW
DIRECTORY = os.O_DIRECTORY


def _utc():
    return datetime.now(timezone.utc).isoformat()


def _open_directory(path):
    """Pin each ancestor instead of resolve/check followed by path-based I/O."""
    path = Path(os.path.abspath(path))
    fd = os.open('/', os.O_RDONLY | DIRECTORY | NOFOLLOW)
    try:
        for component in path.parts[1:]:
            child = os.open(component, os.O_RDONLY | DIRECTORY | NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _read_bytes(fd, name, limit=2_000_000):
    descriptor = os.open(name, os.O_RDONLY | NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            raise CropCaptureError('Capture file is not an owned bounded regular file')
        with os.fdopen(descriptor, 'rb', closefd=False) as stream:
            result = stream.read(limit+1)
        if len(result) > limit:
            raise CropCaptureError('Capture file exceeds its size limit')
        return result
    finally:
        os.close(descriptor)


def _read_json(fd, name):
    result = json.loads(_read_bytes(fd, name))
    if not isinstance(result, dict):
        raise CropCaptureError('Capture metadata must be an object')
    return result


def _new_bytes(fd, name, data):
    descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | NOFOLLOW, 0o600, dir_fd=fd)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, 'wb', closefd=False) as stream:
            stream.write(data)
            stream.flush()
            os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _atomic_json(fd, name, value):
    temporary = f'.metadata-{uuid.uuid4().hex}.tmp'
    data = (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2)+'\n').encode()
    _new_bytes(fd, temporary, data)
    try:
        os.replace(temporary, name, src_dir_fd=fd, dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        try:
            os.unlink(temporary, dir_fd=fd)
        except FileNotFoundError:
            pass


def _open_store(run_fd, run_id, *, create):
    if create:
        try:
            os.mkdir('crop-captures', 0o700, dir_fd=run_fd)
        except FileExistsError:
            pass
    fd = os.open('crop-captures', os.O_RDONLY | DIRECTORY | NOFOLLOW, dir_fd=run_fd)
    try:
        if create:
            os.fchmod(fd, 0o700)
            try:
                _new_bytes(fd, 'store.json', (json.dumps(dict(schema_version=1,purpose=PURPOSE,run_id=run_id))+'\n').encode())
            except FileExistsError:
                pass
        record = _read_json(fd, 'store.json')
        if record != dict(schema_version=1,purpose=PURPOSE,run_id=run_id):
            raise CropCaptureError('Directory is not this run\'s owned crop store')
        return fd
    except BaseException:
        os.close(fd)
        raise


def _identifier(value, name):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,160}',value):
        raise CropCaptureError(f'Invalid {name}')
    return value


class _NetTap:
    def __init__(self, original, capture):
        self.original, self.capture = original, capture

    def __getattr__(self, name):
        return getattr(self.original, name)

    def setInput(self, blob, *args, **kwargs):
        self.capture._accept_tensor(blob)
        return self.original.setInput(blob, *args, **kwargs)


class _AuditedPAD:
    def __init__(self, original, capture):
        self.original, self.capture = original, capture

    def check(self, image, detection):
        self.capture.discard_pending()
        try:
            result = self.original.check(image,detection)
            if result.live_score is None:
                self.capture.discard_pending()
            else:
                self.capture._complete_inference(result)
            return result
        except BaseException:
            self.capture.discard_pending()
            raise


class CropCapture:
    def __init__(self, run_directory, *, run_id, trial_id, consent=False,
                 max_frames=20, min_interval_ms=500):
        if consent is not True:
            raise CropCaptureError('Explicit consent for this trial is required; nothing was created')
        self.run_id = _identifier(run_id, 'run_id')
        self.trial_id = _identifier(trial_id, 'trial_id')
        if type(max_frames) is not int or not 1 <= max_frames <= 60:
            raise CropCaptureError('max_frames must be an integer in [1,60]')
        if type(min_interval_ms) is not int or min_interval_ms < 500:
            raise CropCaptureError('min_interval_ms must be an integer >=500')
        self.max_frames, self.min_interval_ms = max_frames, min_interval_ms
        self.directory = Path(os.path.abspath(run_directory))/'crop-captures'/('crop_'+uuid.uuid4().hex)
        self.capture_id = self.directory.name
        self._run_fd = self._store_fd = self._capture_fd = self._lock_fd = None
        self._pending = None
        self._files = []
        self._last_seen = self._last_saved = None
        self._closed = False
        self._record = dict(schema_version=1,purpose=PURPOSE,run_id=run_id,trial_id=trial_id,
            capture_id=self.capture_id,consent='EXPLICIT_THIS_TRIAL_ONLY',created_at=_utc(),state='ACTIVE',
            max_frames=max_frames,min_interval_ms=min_interval_ms,files=[],deletions=[],
            tensor_contract='float32 [1,3,80,80] BGR raw 0..255; PNG lossless roundtrip',
            selection='Any finite scored model input; independent of score/outcome/GT; quality/context eligible only',
            full_frame_saved=False)
        try:
            self._run_fd = _open_directory(run_directory)
            self._store_fd = _open_store(self._run_fd,run_id,create=True)
            os.mkdir(self.capture_id,0o700,dir_fd=self._store_fd)
            self._capture_fd = os.open(self.capture_id,os.O_RDONLY|DIRECTORY|NOFOLLOW,dir_fd=self._store_fd)
            os.fchmod(self._capture_fd,0o700)
            self._lock_fd = os.open('.capture.lock',os.O_RDWR|os.O_CREAT|NOFOLLOW,0o600,dir_fd=self._capture_fd)
            fcntl.flock(self._lock_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            _atomic_json(self._capture_fd,'capture.json',self._record)
        except BaseException as exc:
            self._release()
            raise CropCaptureError(f'Cannot create private crop capture: {exc}') from exc

    def _release(self):
        self.discard_pending()
        for name in ('_lock_fd','_capture_fd','_store_fd','_run_fd'):
            descriptor = getattr(self,name,None)
            if descriptor is not None:
                os.close(descriptor)
                setattr(self,name,None)
        self._closed = True

    def discard_pending(self):
        self._pending = None

    def attach(self, pad):
        if self._closed or not callable(getattr(pad,'check',None)) or not hasattr(pad,'_net'):
            raise CropCaptureError('Capture needs an open recorder and the actual PAD network')
        if isinstance(pad._net,_NetTap):
            raise CropCaptureError('PAD network already has a capture tap')
        pad._net = _NetTap(pad._net,self)
        return _AuditedPAD(pad,self)

    def _accept_tensor(self, blob):
        self.discard_pending()
        if self._closed:
            raise CropCaptureError('Capture is closed')
        if (not isinstance(blob,np.ndarray) or blob.shape!=(1,3,80,80) or blob.dtype!=np.float32
                or not np.isfinite(blob).all() or np.min(blob)<0 or np.max(blob)>255):
            raise CropCaptureError('Actual PAD input is not finite float32 NCHW [1,3,80,80] in [0,255]')
        copied = np.ascontiguousarray(blob).copy()
        pixels = np.ascontiguousarray(copied[0].transpose(1,2,0),dtype=np.uint8)
        restored = np.ascontiguousarray(pixels.transpose(2,0,1)[None],dtype=np.float32)
        if copied.tobytes()!=restored.tobytes():
            raise CropCaptureError('PNG cannot exactly represent this tensor; no rounding/clipping is allowed')
        self._pending = (copied,pixels)

    def _complete_inference(self, result):
        if self._pending is None or result.status not in ('LIVE','SPOOF','UNCERTAIN'):
            raise CropCaptureError('Successful PAD result has no matching actual tensor')
        score = result.live_score
        if type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=1:
            raise CropCaptureError('Successful PAD result needs a finite score')
        self._pending = (*self._pending,score,'UNKNOWN' if result.status=='UNCERTAIN' else result.status)

    def consider(self, row):
        if self._closed:
            raise CropCaptureError('Capture is closed')
        pending,self._pending = self._pending,None
        if row.get('run_id')!=self.run_id or row.get('trial_id')!=self.trial_id:
            raise CropCaptureError('Frame does not belong to the consenting trial')
        index,timestamp = row.get('frame_idx'),row.get('timestamp_ms')
        if (type(index) is not int or index<0 or type(timestamp) is not int or timestamp<0
                or self._last_seen is not None and (index<=self._last_seen[0] or timestamp<self._last_seen[1])):
            raise CropCaptureError('Capture frame index/time must increase monotonically')
        self._last_seen = (index,timestamp)
        score = row.get('pad_score')
        if score is None:
            return False
        if type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=1 or pending is None:
            raise CropCaptureError('A scored capture must match an actual successful model input')
        if len(pending)!=4 or score!=pending[2] or row.get('pad_label')!=pending[3]:
            raise CropCaptureError('Numeric score/label does not match the actual completed inference')
        if len(self._files)>=self.max_frames or self._last_saved is not None and timestamp-self._last_saved<self.min_interval_ms:
            return False
        import cv2
        blob,pixels = pending[:2]
        success,encoded = cv2.imencode('.png',pixels)
        if not success:
            raise CropCaptureError('Cannot encode input crop losslessly')
        data = encoded.tobytes()
        decoded = cv2.imdecode(np.frombuffer(data,dtype=np.uint8),cv2.IMREAD_COLOR)
        if decoded is None or not np.array_equal(decoded,pixels):
            raise CropCaptureError('Lossless input PNG verification failed')
        filename = f'input-{len(self._files):06d}.png'
        metadata = dict(name=filename,png_sha256=hashlib.sha256(data).hexdigest(),
            tensor_sha256=hashlib.sha256(blob.tobytes()).hexdigest(),frame_idx=index,timestamp_ms=timestamp,
            live_score=score,pad_label=row.get('pad_label'),reason=row.get('reason'),
            decision_label=row.get('decision_label'),decision_reason=row.get('decision_reason'))
        if row.get('quality_json'):
            quality = json.loads(row['quality_json'])
            metadata['crop_metadata'] = quality.get('quality',{}).get('check')
        published = False
        try:
            _new_bytes(self._capture_fd,filename,data)
            published = True
            self._files.append(metadata)
            self._record['files'] = self._files
            _atomic_json(self._capture_fd,'capture.json',self._record)
            self._last_saved = timestamp
            return True
        except BaseException as exc:
            if self._files and self._files[-1] is metadata:
                self._files.pop()
            if published:
                os.unlink(filename,dir_fd=self._capture_fd)
            raise CropCaptureError(f'Cannot save private input crop: {exc}') from exc

    def close(self):
        if not self._closed:
            try:
                self._record.update(state='CLOSED',closed_at=_utc(),files=self._files)
                _atomic_json(self._capture_fd,'capture.json',self._record)
            finally:
                self._release()

    def info(self):
        return dict(enabled=True,consent='EXPLICIT_THIS_TRIAL_ONLY',capture_id=self.capture_id,
            directory=str(self.directory),manifest_path=str(self.directory/'capture.json'),
            frames_saved=len(self._files),max_frames=self.max_frames,min_interval_ms=self.min_interval_ms,
            selection=self._record['selection'],tensor_contract=self._record['tensor_contract'],closed=self._closed)


def delete_capture(run_directory, capture_id, *, run_id):
    """Remove this owned capture's PNGs only; retain metadata and numeric trials.

    Unlinking local files does not promise secure erasure of SSDs/backups.
    An interrupted DELETING state can be resumed without following index paths.
    """
    if not isinstance(capture_id,str) or not CAPTURE_ID.fullmatch(capture_id):
        raise CropCaptureError('Invalid capture ID')
    _identifier(run_id,'run_id')
    descriptors=[]
    try:
        run_fd=_open_directory(run_directory);descriptors.append(run_fd)
        store_fd=_open_store(run_fd,run_id,create=False);descriptors.append(store_fd)
        capture_fd=os.open(capture_id,os.O_RDONLY|DIRECTORY|NOFOLLOW,dir_fd=store_fd);descriptors.append(capture_fd)
        lock_fd=os.open('.capture.lock',os.O_RDWR|NOFOLLOW,dir_fd=capture_fd);descriptors.append(lock_fd)
        fcntl.flock(lock_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        record=_read_json(capture_fd,'capture.json')
        if (record.get('schema_version')!=1 or record.get('purpose')!=PURPOSE or record.get('run_id')!=run_id
                or record.get('capture_id')!=capture_id or record.get('consent')!='EXPLICIT_THIS_TRIAL_ONLY'
                or record.get('state') not in ('ACTIVE','CLOSED','DELETING','DELETED')):
            raise CropCaptureError('Capture ownership metadata is invalid')
        maximum=record.get('max_frames')
        files=record.get('files')
        if type(maximum) is not int or not 1<=maximum<=60 or not isinstance(files,list) or len(files)>maximum:
            raise CropCaptureError('Capture file list exceeds its declared bound')
        expected={}
        for item in files:
            name=item.get('name') if isinstance(item,dict) else None
            match=PNG_NAME.fullmatch(name) if isinstance(name,str) else None
            if not match or int(match[1])>=maximum or name in expected:
                raise CropCaptureError('Capture manifest contains an unsafe/duplicate filename')
            expected[name]=item
        names=os.listdir(capture_fd)
        images=[]
        for name in names:
            if name in ('capture.json','.capture.lock'):
                _read_bytes(capture_fd,name)
                continue
            if re.fullmatch(r'\.metadata-[0-9a-f]{32}\.tmp',name):
                _read_bytes(capture_fd,name)
                continue
            match=PNG_NAME.fullmatch(name)
            if not match or int(match[1])>=maximum:
                raise CropCaptureError('Unexpected file in capture; refusing broad deletion')
            data=_read_bytes(capture_fd,name,limit=100_000)
            if name in expected and hashlib.sha256(data).hexdigest()!=expected[name].get('png_sha256'):
                raise CropCaptureError('Input PNG checksum mismatch; deletion stopped')
            images.append(name)
        if record['state']=='DELETED' and not images:
            return dict(capture_id=capture_id,state='DELETED',deleted_now=0,already_deleted=True)
        record['state']='DELETING'
        _atomic_json(capture_fd,'capture.json',record)
        deleted=0
        for name in images:
            # The fixed basename is relative to the pinned owned directory; an
            # attacker replacing it with a symlink cannot redirect unlink().
            os.unlink(name,dir_fd=capture_fd)
            deleted+=1
        remaining=[name for name in os.listdir(capture_fd) if PNG_NAME.fullmatch(name)]
        if remaining:
            raise CropCaptureError('Deletion incomplete; metadata remains DELETING')
        record['state']='DELETED'
        record.setdefault('deletions',[]).append(dict(timestamp=_utc(),deleted_files=deleted,
            scope='Local PNG unlink only; numeric metadata/results retained'))
        _atomic_json(capture_fd,'capture.json',record)
        return dict(capture_id=capture_id,state='DELETED',deleted_now=deleted,already_deleted=False)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        if isinstance(exc,CropCaptureError):
            raise
        raise CropCaptureError(f'Cannot safely delete this capture: {exc}') from exc
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def inspect_capture(run_directory, capture_id, *, run_id):
    """Read owned numeric metadata only, for interrupted-attempt recovery."""
    if not isinstance(capture_id,str) or not CAPTURE_ID.fullmatch(capture_id):
        raise CropCaptureError('Invalid capture ID')
    _identifier(run_id,'run_id')
    descriptors=[]
    try:
        run_fd=_open_directory(run_directory);descriptors.append(run_fd)
        store_fd=_open_store(run_fd,run_id,create=False);descriptors.append(store_fd)
        capture_fd=os.open(capture_id,os.O_RDONLY|DIRECTORY|NOFOLLOW,dir_fd=store_fd);descriptors.append(capture_fd)
        lock_fd=os.open('.capture.lock',os.O_RDONLY|NOFOLLOW,dir_fd=capture_fd);descriptors.append(lock_fd)
        fcntl.flock(lock_fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
        record=_read_json(capture_fd,'capture.json')
        if (record.get('purpose')!=PURPOSE or record.get('schema_version')!=1 or record.get('run_id')!=run_id
                or record.get('capture_id')!=capture_id or record.get('consent')!='EXPLICIT_THIS_TRIAL_ONLY'
                or not isinstance(record.get('files'),list) or len(record['files'])>60):
            raise CropCaptureError('Capture metadata is not owned by this audit')
        return dict(enabled=True,consent=record['consent'],capture_id=capture_id,
            frames_saved=len(record['files']),max_frames=record['max_frames'],min_interval_ms=record['min_interval_ms'],
            tensor_contract=record['tensor_contract'],selection=record['selection'],
            closed=record['state']!='ACTIVE',storage_state=record['state'])
    except (OSError,ValueError,KeyError,TypeError) as exc:
        if isinstance(exc,CropCaptureError):
            raise
        raise CropCaptureError(f'Cannot inspect the owned capture: {exc}') from exc
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)
