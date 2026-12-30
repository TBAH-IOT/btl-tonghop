import {PEOPLE,SESSIONS,VERSION,durationFor,promptAt,makeSession,extensionFor,exportable,manifestFor,zipStore,jsonBlob} from './core.mjs';
import {QualityMonitor,freshQuality,summarizeQuality,REASONS} from './quality.mjs';
import {CloudSync} from './sync.mjs';
const $=id=>document.getElementById(id);
let stream=null,session=null,recorder=null,assets=[],sequence=0,busy=false,tick=null,starting=false,exporting=false;
let requestedStop='completed',captureError='',captureStart=0,recordStartISO='',duration=0,chunks=[],lastSaved=false;
let monitor=null,quality=null,goodStreak=0,qualitySamples=[],cloud=null,verifying=false;
const formFields=['person','session','cameraName','lighting','notes','identity','consent','invite','uploadConsent'];
const inviteParams=new URLSearchParams(location.hash.slice(1));
if(PEOPLE[inviteParams.get('person')])$('person').value=inviteParams.get('person');
if(inviteParams.get('key')){$('invite').value=inviteParams.get('key');history.replaceState(null,'',location.pathname+location.search);}
function message(text,error=false){$('message').textContent=text;$('message').classList.toggle('error',error);}
function ready(){return !!stream?.getVideoTracks().some(t=>t.readyState==='live') && $('preview').readyState>=2;}
function controls(){
  const locked=!!session||starting;
  for(const id of formFields)$(id).disabled=locked;
  $('enable').disabled=!!stream||starting||busy||exporting;$('close').disabled=!stream||busy||exporting;
  const suitable=freshQuality(quality,performance.now())&&goodStreak>=3;
  if(stream&&quality&&performance.now()-quality.at_ms>1000){$('qualityTitle').textContent='Tín hiệu chất lượng đã cũ — chờ hình camera mới.';document.querySelector('.quality-panel').classList.add('quality-warning');}
  $('record').disabled=!ready()||!suitable||busy||exporting||verifying;$('photo').disabled=!ready()||!suitable||busy||exporting||verifying;
  $('stop').disabled=!recorder||recorder.state!=='recording';
  $('download').disabled=busy||exporting||exportable(assets).length===0;$('clear').disabled=busy||exporting||(!session&&!assets.length);
  for(const input of document.querySelectorAll('.asset input'))input.disabled=busy||exporting||input.dataset.eligible!=='true';
  for(const button of document.querySelectorAll('.asset button'))button.disabled=busy||exporting;
}
function hint(){const code=$('session').value;$('sessionHint').textContent=code[0]==='E'?'45 giây / clip. Quay phiên thứ hai vào buổi hoặc bối cảnh khác.':code[0]==='V'?'25 giây / clip + 2–3 ảnh. Quay khác phiên đăng ký.':'25 giây / clip + 2–3 ảnh. Chỉ thu bộ test sau khi nhóm chốt cấu hình; giữ kín, không dùng chọn ngưỡng.';}
hint();$('session').addEventListener('change',hint);
$('mirror').addEventListener('change',()=>$('preview').classList.toggle('mirrored',$('mirror').checked));$('preview').classList.add('mirrored');
function stopCamera(){monitor?.stop();monitor=null;quality=null;goodStreak=0;const s=stream;stream=null;if(s)for(const t of s.getTracks()){t.onended=null;t.stop();}$('preview').srcObject=null;$('placeholder').hidden=false;$('cameraStatus').textContent='CAMERA ĐÃ TẮT';controls();}
function onQuality(q){if(quality&&q.at_ms-quality.at_ms>1000)goodStreak=0;quality=q;goodStreak=q.good?goodStreak+1:0;if(recorder?.state==='recording')qualitySamples.push(q);
 $('qualityTitle').textContent=q.good?(goodStreak>=3?'Đủ điều kiện thu hình hiện tại':'Giữ yên thêm một chút…'):q.reasons.map(r=>REASONS[r]).join(' ');
 $('qualityDetail').textContent=`${q.box?`Mặt ${Math.round(q.box.w)} × ${Math.round(q.box.h)} px · `:''}${q.mean!==null?`Sáng ${Math.round(q.mean)}/255 · Độ nét ${Math.round(q.blur)}`:'Đang chờ đo rõ khuôn mặt'}. Không xác minh danh tính hoặc PAD.`;
 document.querySelector('.quality-panel').classList.toggle('quality-warning',!q.good);controls();}
function syncUI(){const stored=assets.filter(a=>a.sync?.status==='STORED_PENDING_REVIEW').length,failed=assets.filter(a=>a.sync?.status==='UPLOAD_FAILED').length;
 const downloaded=assets.filter(a=>a.sync?.project_downloaded).length;
 $('syncStatus').textContent=cloud?`Kho riêng: ${stored} file đã lưu, ${cloud.pending} đang gửi, ${downloaded} đã tải về dự án${failed?`, ${failed} lỗi — bấm gửi lại bên dưới`:''}. Nhóm còn phải xác minh.`:'Chưa bật gửi tự động.';renderAssets();}
function stopRecording(reason='early'){if(recorder?.state==='recording'){requestedStop=reason;clearInterval(tick);recorder.stop();controls();}}
$('enable').addEventListener('click',async()=>{
  if(starting||stream)return;
  if(!$('identity').checked||!$('consent').checked||!$('cameraName').value.trim()){message('Chọn đúng người, ghi tên thiết bị và đánh dấu hai ô đồng ý trước khi mở camera.',true);return;}
  if(!isSecureContext||!navigator.mediaDevices?.getUserMedia){message('Camera cần HTTPS hoặc http://localhost. Mở bằng trình duyệt Chrome/Safari trực tiếp, tránh trình duyệt bên trong ứng dụng chat.',true);return;}
  if(!window.MediaRecorder||!crypto.subtle){message('Trình duyệt này chưa hỗ trợ quay video và xuất dữ liệu. Hãy dùng Chrome/Safari bản mới.',true);return;}
  starting=true;controls();
  try{
    if($('uploadConsent').checked){verifying=true;const candidate=new CloudSync($('invite').value.trim(),syncUI);await candidate.verify($('person').value);cloud=candidate;verifying=false;$('syncStatus').textContent='Đã kết nối kho riêng. File đạt kiểm tra thu hình sẽ tự gửi sau khi quay/chụp xong.';}else cloud=null;
    stream=await navigator.mediaDevices.getUserMedia({audio:false,video:{facingMode:'user',width:{ideal:1920},height:{ideal:1080},frameRate:{ideal:30,max:30}}});
    $('preview').srcObject=stream;await $('preview').play();
    session ||= makeSession({person:$('person').value,code:$('session').value,camera:$('cameraName').value,lighting:$('lighting').value,notes:$('notes').value,nonce:crypto.randomUUID().slice(0,8)});
    const track=stream.getVideoTracks()[0];session.camera_settings=track.getSettings();session.camera_label=track.label;session.browser=navigator.userAgent;
    track.onended=()=>{captureError='CAMERA_DISCONNECTED';stopRecording('error');stopCamera();message('Camera đã ngắt. Video đang quay sẽ được giữ là bản dở, không xuất vào dữ liệu hoàn chỉnh.',true);};
    $('placeholder').hidden=true;$('cameraStatus').textContent='CAMERA ĐANG MỞ';
    const s=track.getSettings();$('settings').textContent=`${s.width||'?'} × ${s.height||'?'} · ${s.frameRate?Math.round(s.frameRate):'?'} fps thiết bị`;
    $('step2').classList.add('active');message(`Phiên ${session.session_code} · ${PEOPLE[session.person_id]}. Kiểm tra hình trước khi quay. Đây chưa phải đánh giá chất lượng AI.`);
    document.querySelector('.camera-shell').scrollIntoView({behavior:'smooth',block:'center'});
    monitor=new QualityMonitor($('preview'),onQuality);monitor.start();
  }catch(e){stopCamera();message(e.message||`Không mở được camera: ${e.name}. Kiểm tra quyền camera.`,true);}
  finally{starting=false;verifying=false;controls();}
});
$('close').addEventListener('click',()=>{stopCamera();message('Camera đã tắt. Bạn vẫn có thể xem lại, tải hoặc xóa các tệp trong phiên.');});
function updateCoach(){
  const elapsed=(performance.now()-captureStart)/1000,left=Math.max(0,duration-elapsed),[title,detail]=promptAt(elapsed,duration);
  $('timer').textContent=`ĐANG QUAY · CÒN ${Math.ceil(left)} GIÂY`;$('instruction').textContent=title;$('detail').textContent=detail;$('progress').value=Math.min(1,elapsed/duration);
  if(elapsed>=duration)stopRecording('completed');
}
async function addAsset(blob,kind,complete,metadata){
  if(!blob.size)throw Error('Không thu được dữ liệu. Hãy thử lại.');
  const ext=kind==='photo'?'jpg':extensionFor(blob.type),name=`${kind}_${String(++sequence).padStart(3,'0')}.${ext}`;
  const hash=await crypto.subtle.digest('SHA-256',await blob.arrayBuffer());
  assets.push({name,kind,complete,reviewed:false,blob,sha256:Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join(''),url:URL.createObjectURL(blob),metadata});
  lastSaved=false;renderAssets();
  if(cloud&&complete&&metadata.quality?.passed)cloud.send(session,assets.at(-1));
}
$('record').addEventListener('click',()=>{
  if(!ready()||busy||!freshQuality(quality,performance.now())||goodStreak<3)return;
  const chosen=['video/webm;codecs=vp8','video/webm','video/mp4'].find(t=>MediaRecorder.isTypeSupported(t));
  if(!chosen){message('Camera mở được nhưng trình duyệt chưa hỗ trợ ghi MP4/WebM. Hãy thử Chrome hoặc Safari mới.',true);return;}
  if(assets.reduce((n,a)=>n+a.blob.size,0)>90*1024*1024){message('Phiên sắp đầy. Hãy xem lại, tải hoặc xóa các clip trước khi quay tiếp.',true);return;}
  try{
    recorder=new MediaRecorder(stream,{mimeType:chosen,videoBitsPerSecond:4000000});chunks=[];qualitySamples=[];captureError='';requestedStop='completed';duration=durationFor(session.session_code);busy=true;
    recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);if(chunks.reduce((n,c)=>n+c.size,0)>50*1024*1024){captureError='SIZE_LIMIT';stopRecording('error');}};
    recorder.onerror=()=>{captureError='RECORDER_ERROR';stopRecording('error');};
    recorder.onstart=()=>{captureStart=performance.now();recordStartISO=new Date().toISOString();$('cameraStatus').textContent='ĐANG GHI VIDEO';$('cameraStatus').classList.add('recording');document.querySelector('.camera-shell').scrollIntoView({behavior:'smooth',block:'center'});updateCoach();tick=setInterval(updateCoach,100);controls();};
    recorder.onstop=async()=>{
      clearInterval(tick);const seconds=(performance.now()-captureStart)/1000,mime=recorder.mimeType||chosen;
      const complete=requestedStop==='completed'&&!captureError&&seconds>=duration-.2&&document.visibilityState==='visible';
      const summary=summarizeQuality(qualitySamples,seconds);
      try{await addAsset(new Blob(chunks,{type:mime}),'video',complete,{started_at:recordStartISO,duration_seconds:seconds,requested_seconds:duration,mime,stop_reason:complete?'completed':captureError||requestedStop,settings:session.camera_settings,quality:summary});message(!complete?'Bản quay dở không được tự gửi. Hãy quay đủ thời gian.':summary.passed?'Clip đạt kiểm tra thu hình. Xem lại bên dưới; nếu bật tự gửi, hãy chờ báo đã lưu.':`Clip chưa đủ chất lượng, không tự gửi. ${Object.keys(summary.reasons).map(r=>REASONS[r]).join(' ')||'Cần tín hiệu chất lượng ổn định xuyên suốt clip.'}`,!complete||!summary.passed);}
      catch(e){message(e.message,true);}
      finally{chunks=[];recorder=null;busy=false;$('cameraStatus').classList.remove('recording');$('cameraStatus').textContent=stream?'CAMERA ĐANG MỞ':'CAMERA ĐÃ TẮT';$('timer').textContent='ĐÃ DỪNG';$('instruction').textContent='Xem lại hình vừa quay';$('detail').textContent='Chỉ giữ những clip đúng người, đủ sáng và rõ mặt.';controls();}
    };
    recorder.start(500);controls();
  }catch(e){busy=false;recorder=null;message(`Không bắt đầu được video: ${e.message}`,true);controls();}
});
$('stop').addEventListener('click',()=>stopRecording('early'));
$('photo').addEventListener('click',async()=>{
  if(!ready()||busy||!freshQuality(quality,performance.now())||goodStreak<3)return;busy=true;controls();const snapshot=quality;
  try{const v=$('preview'),c=document.createElement('canvas');c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);const b=await new Promise(resolve=>c.toBlob(resolve,'image/jpeg',.95));if(!b)throw Error('Không chụp được ảnh.');await addAsset(b,'photo',true,{recorded_at:new Date().toISOString(),width:c.width,height:c.height,mirrored:false,settings:session.camera_settings,quality:{...snapshot,passed:true}});message('Đã chụp ảnh nguyên khung. Xem lại bên dưới và đổi tư thế trước ảnh tiếp theo.');}catch(e){message(e.message,true);}finally{busy=false;controls();}
});
function renderAssets(){
  const container=$('assets');container.replaceChildren();$('count').textContent=`${assets.length} file · ${exportable(assets).length} đã giữ`;
  if(!assets.length){const p=document.createElement('p');p.className='empty';p.textContent='Ảnh và video bạn giữ sẽ xuất hiện ở đây.';container.append(p);}
  for(const asset of assets){
    const card=document.createElement('article');card.className='asset';const media=document.createElement(asset.kind==='photo'?'img':'video');media.src=asset.url;if(asset.kind==='video'){media.controls=true;media.playsInline=true;media.preload='metadata';}else media.alt='Ảnh gốc vừa chụp';
    const p=document.createElement('p');p.textContent=`${asset.name} · ${(asset.blob.size/1024/1024).toFixed(1)} MB${asset.complete?'':' · BẢN DỞ'}${asset.metadata.quality?.passed?'':' · CHƯA ĐẠT THU HÌNH'}${asset.sync?' · '+({UPLOADING:'ĐANG GỬI',STORED_PENDING_REVIEW:'ĐÃ LƯU, CHỜ XÁC MINH',UPLOAD_FAILED:'GỬI LỖI',DELETED:'ĐÃ XÓA TRÊN WEB'}[asset.sync.status]):''}`;
    const eligible=asset.complete&&asset.metadata.quality?.passed;const label=document.createElement('label');label.className='check';const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=asset.reviewed;checkbox.dataset.eligible=String(!!eligible);checkbox.disabled=!eligible||busy||exporting;
    checkbox.addEventListener('change',()=>{asset.reviewed=checkbox.checked;lastSaved=false;renderAssets();controls();});label.append(checkbox,document.createTextNode('Tôi đã xem: đúng người, mặt rõ; giữ file này'));
    const del=document.createElement('button');del.textContent='Bỏ file trên thiết bị';del.disabled=busy||exporting;del.addEventListener('click',()=>{if(asset.sync?.status==='UPLOADING'){message('Đang gửi file, hãy chờ hoàn tất.',true);return;}URL.revokeObjectURL(asset.url);assets=assets.filter(a=>a!==asset);lastSaved=false;renderAssets();controls();});card.append(media,p,label,del);container.append(card);
    if(asset.sync?.status==='UPLOAD_FAILED'){const retry=document.createElement('button');retry.textContent='Gửi lại';retry.addEventListener('click',()=>cloud.send(session,asset));card.append(retry);}
    if(asset.sync?.receipt_id){const remove=document.createElement('button');remove.textContent='Xóa bản trên web';remove.addEventListener('click',async()=>{try{await cloud.remove(asset);message('Đã xóa bản trên web; bản đã tải vào dự án phải được nhóm xóa riêng nếu có.');}catch(e){message(e.message,true);}});card.append(remove);}
  }
  if(assets.length)$('step3').classList.add('active');controls();
}
$('download').addEventListener('click',async()=>{
  if(busy||exporting)return;const selected=exportable(assets);if(!selected.length)return;
  exporting=true;controls();renderAssets();$('exportStatus').textContent='Đang tạo ZIP cục bộ…';
  try{
    const metadata={...session,exported_at:new Date().toISOString(),files:selected.map(({name,kind,sha256,metadata,blob})=>({name,kind,sha256,bytes:blob.size,complete:true,participant_reviewed:true,...metadata}))};
    const entries=selected.map(a=>({name:`${session.folder}/${a.name}`,blob:a.blob}));
    entries.push({name:`${session.folder}/session.json`,blob:jsonBlob(metadata)},{name:'manifest.unverified.json',blob:jsonBlob(manifestFor(session,assets))},{name:'HUONG_DAN.txt',blob:new Blob(['Dữ liệu tự khai, chưa xác minh. Giữ nguyên thư mục. Nhóm kiểm tra đúng người, phiên và chất lượng trước khi đặt identity_confirmed=true trong session.json. Không dùng bộ test để chọn model/ngưỡng. Không coi ảnh/video gốc là phép thử PAD.\n'])});
    const blob=await zipStore(entries),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`${session.session_id}.zip`;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);lastSaved=true;stopCamera();$('exportStatus').textContent='Đã yêu cầu tải ZIP. Kiểm tra thư mục Downloads trước khi đóng trang, rồi gửi tệp ZIP qua kênh riêng của nhóm.';
  }catch(e){$('exportStatus').textContent=`Chưa xuất được: ${e.message}`;}
  finally{exporting=false;renderAssets();controls();}
});
$('clear').addEventListener('click',()=>{if(cloud?.pending){message('Chờ gửi xong trước khi tạo phiên mới.',true);return;}if(assets.length&&!confirm('Xóa file đang giữ trong trang? Bản đã lưu trên web và ZIP trên thiết bị không bị xóa.'))return;stopCamera();for(const a of assets)URL.revokeObjectURL(a.url);assets=[];session=null;cloud=null;sequence=0;lastSaved=false;$('consent').checked=false;$('identity').checked=false;$('uploadConsent').checked=false;$('step2').classList.remove('active');$('step3').classList.remove('active');$('exportStatus').textContent='';$('settings').textContent='';$('progress').value=0;syncUI();message('Đã xóa phiên khỏi bộ nhớ trang. Chọn thông tin cho phiên tiếp theo.');controls();});
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden'){if(recorder?.state==='recording'){captureError='PAGE_HIDDEN';stopRecording('error');}stopCamera();}});
window.addEventListener('pagehide',()=>{stopRecording('page_closed');stopCamera();});
window.addEventListener('beforeunload',e=>{if(cloud?.pending||(assets.length&&!lastSaved)||busy){e.preventDefault();e.returnValue='';}});
setInterval(controls,500);
setInterval(()=>cloud?.refresh(assets),5000);
controls();
