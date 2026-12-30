import csv,hashlib,json,os,re,signal,subprocess,sys,time,uuid
from datetime import datetime,timezone
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root))
from evaluation.pad_protocol import check_run,write_json
from evaluation.pad_metrics import load_trials
os.umask(0o077)
folder=Path(__file__).resolve().parent
pointer=json.loads((folder/'active.json').read_text());run=Path(pointer['run_dir'])
trial_id=sys.argv[1]
assert trial_id in pointer['selected_trial_ids']
setup=json.loads((folder/(trial_id+'_operator_setup.json')).read_text())
assert setup['record_video_local'] is True
cfg,manifest=check_run(run)
assert not any(r['trial_id']==trial_id for r in load_trials(run/'trials.csv'))
assert not (run/'pending_trial.json').exists()
clip=folder/(trial_id+'.mkv');assert not clip.exists()
title='PAD_RECORD_'+uuid.uuid4().hex
env=os.environ.copy();env['PAD_RECORD_TITLE']=title
child=folder/'trial_with_unique_window.py'
args=[str(root/'.venv/bin/python'),'-u','-c',child.read_text(),'trial','--run-dir',str(run),'--trial-id',trial_id,'--countdown','8','--notes','RECORDED_DEMO_ONLY; operator consent for local window video; reused protocol/assets; recording overhead; not independent accuracy']
def now():return datetime.now(timezone.utc).isoformat()
record_started=None;recorder=None;capture_error=None;window_id=None
with (folder/(trial_id+'_console.txt')).open('x') as console,(folder/(trial_id+'_ffmpeg.txt')).open('x') as fferr:
 process=subprocess.Popen(args,cwd=root,env=env,stdout=console,stderr=subprocess.STDOUT)
 started=time.monotonic()
 while process.poll() is None and time.monotonic()-started<12:
  info=subprocess.run(['xwininfo','-name',title],capture_output=True,text=True,timeout=2)
  match=re.search(r'Window id:\s+(0x[0-9a-fA-F]+)',info.stdout)
  if info.returncode==0 and match and '"'+title+'"' in info.stdout:
   window_id=int(match.group(1),16);assert window_id>0
   break
  time.sleep(.1)
 if window_id is not None and process.poll() is None:
  record_started=now()
  recorder=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-n','-f','x11grab','-window_id',str(window_id),'-framerate','15','-draw_mouse','0','-i',env['DISPLAY'],'-t','30','-an','-vf','scale=960:-2','-c:v','libx264','-preset','ultrafast','-crf','20','-pix_fmt','yuv420p','-threads','1',str(clip)],stdout=subprocess.DEVNULL,stderr=fferr)
  print('RECORDING PAD WINDOW ONLY; countdown then 8-second trial',flush=True)
 else:capture_error='Unique PAD window unavailable; no fallback capture'
 try:code=process.wait(timeout=40)
 except subprocess.TimeoutExpired:
  process.send_signal(signal.SIGINT)
  try:code=process.wait(timeout=5)
  except subprocess.TimeoutExpired:process.kill();code=process.wait()
  capture_error='Trial watchdog expired; retain failure and journal'
 finally:
  if recorder is not None and recorder.poll() is None:
   recorder.send_signal(signal.SIGINT)
   try:recorder.wait(timeout=5)
   except subprocess.TimeoutExpired:recorder.kill();recorder.wait()
 record_stopped=now()
result={'trial_id':trial_id,'recording_scope':'Explicit unique PAD window ID only; never root desktop','capture_fps':15,'audio':False,'cli_exit_code':code,'ffmpeg_exit_code':recorder.returncode if recorder else None,'record_started_utc':record_started,'record_stopped_utc':record_stopped,'window_id':window_id,'ui_change':'Random window title only; original TrialDisplay.show and inference code unchanged','helper_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'child_sha256':hashlib.sha256(child.read_bytes()).hexdigest(),'status':'RECORDING_FAILED','error':capture_error}
try:
 probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(clip)],text=True))
 streams=[s for s in probe['streams'] if s['codec_type']=='video']
 assert len(streams)==1 and not any(s['codec_type']=='audio' for s in probe['streams'])
 trials=load_trials(run/'trials.csv');row=next(t for t in trials if t['trial_id']==trial_id)
 assert record_started is not None and datetime.fromisoformat(record_started)<datetime.fromisoformat(row['start_time'])
 assert float(probe['format']['duration'])>=float(row['measured_seconds'])
 metadata=json.loads(row['camera_metadata_json']);assert metadata['source_info']['is_open'] is False
 result.update(status='RECORDED' if code==0 and capture_error is None else 'REVIEW_REQUIRED',clip_name=clip.name,clip_sha256=hashlib.sha256(clip.read_bytes()).hexdigest(),bytes=clip.stat().st_size,duration_seconds=float(probe['format']['duration']),width=streams[0]['width'],height=streams[0]['height'],codec=streams[0]['codec_name'],final_decision=row['final_decision'],ever_accepted_live=row['ever_accepted_live'],frames_processed=int(row['frames_processed']),measured_seconds=float(row['measured_seconds']),avg_fps=row['avg_fps'],camera_closed=True,recording_started_before_measurement=True)
except Exception as exc:result['error']=str(exc)
write_json(folder/(trial_id+'_recording.json'),result,exclusive=True)
print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
raise SystemExit(0 if result['status']=='RECORDED' else 2)
