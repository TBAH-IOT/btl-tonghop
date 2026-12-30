export const VERSION = 'collection_web_v2';
export const PEOPLE = {xuan_huan:'Xuân Huấn',anh_hao:'Anh Hào',van_hoang:'Văn Hoàng',nhat_trung:'Nhật Trung'};
export const SESSIONS = {E01:'enroll',E02:'enroll',V01:'validation',V02:'validation',T01:'test',T02:'test'};
export function durationFor(code) { if (!SESSIONS[code]) throw Error('Phiên không hợp lệ'); return code.startsWith('E') ? 45 : 25; }
export const POSES = [
  ['Nhìn thẳng vào camera','Giữ yên, nét mặt tự nhiên. Kiểm tra mắt không bị lóa.'],
  ['Quay nhẹ sang trái của bạn','Quay chậm khoảng 15–25°, vẫn để camera thấy cả hai mắt.'],
  ['Trở về chính diện','Dừng lại một chút, nhìn vào ống kính.'],
  ['Quay nhẹ sang phải của bạn','Giữ đầu và vai trong khung. Không quay ngang hẳn.'],
  ['Nhìn thẳng, hơi nâng rồi hạ cằm','Chuyển động nhỏ và chậm, không che mắt.'],
  ['Biểu cảm tự nhiên, trở về chính diện','Có thể cười nhẹ. Giữ hình rõ đến khi hết giờ.'],
];
export function promptAt(elapsed, duration) { return POSES[Math.min(POSES.length-1,Math.max(0,Math.floor(elapsed/duration*POSES.length)))]; }
export function makeSession({person,code,camera,lighting,notes='',now=new Date(),nonce}) {
  if (!PEOPLE[person] || !SESSIONS[code] || !camera?.trim() || !lighting || !/^[a-z0-9]+$/i.test(nonce)) throw Error('Thông tin phiên chưa đầy đủ');
  const suffix=now.toISOString().replace(/[-:.]/g,'');
  const folder=`${code}_${suffix}_${nonce}`;
  return {schema_version:1,collection_version:VERSION,person_id:person,display_name:PEOPLE[person],
    session_id:`${person}_${folder}`,session_code:code,folder:`${person}/${SESSIONS[code]}/${folder}`,
    split:SESSIONS[code],capture_camera:camera.trim(),recorded_at:now.toISOString(),lighting,notes,
    identity_confirmed:false,participant_identity_confirmed:true,consent_to_local_project_use:true,
    review_status:'PENDING_GROUP_REVIEW',presentation_type:'ORIGINAL_VIDEO',
    quality_status:'NOT_AI_ASSESSED',audio_recorded:false,source:'DIRECT_BROWSER_CAMERA',
    test_use:'SOURCE_COLLECTION_ONLY_NOT_OFFICIAL_ACCURACY'};
}
export function extensionFor(mime) {
  if (mime.startsWith('video/mp4')) return 'mp4';
  if (mime.startsWith('video/webm')) return 'webm';
  throw Error('Trình duyệt chưa hỗ trợ định dạng video MP4/WebM phù hợp.');
}
export function exportable(assets) { return assets.filter(a=>a.complete && a.reviewed && a.metadata?.quality?.passed!==false && a.blob.size>0); }
export function manifestFor(session, assets) {
  return {schema_version:1,samples:exportable(assets).map(a=>({
    sample_id:`${session.session_id}_${a.name}`,face_identity:session.person_id,presenter_id:session.person_id,
    session_id:session.session_id,capture_camera:session.capture_camera,
    presentation_type:a.kind==='photo'?'ORIGINAL_IMAGE':'ORIGINAL_VIDEO',source_asset_id:`sha256_${a.sha256}`,
    display_device:'NONE',split:session.split,file_path:`${session.folder}/${a.name}`,
    notes:`Self-reported; group review required; ${session.lighting}; ${session.notes}`,verification:'UNVERIFIED',
  }))};
}
const enc = new TextEncoder();
const crcTable=Array.from({length:256},(_,n)=>{for(let k=0;k<8;k++)n=(n&1)?0xedb88320^(n>>>1):n>>>1;return n>>>0;});
export function crc32(bytes){let n=0xffffffff;for(const b of bytes)n=crcTable[(n^b)&255]^(n>>>8);return(n^0xffffffff)>>>0;}
function header(size){const a=new Uint8Array(size);return[a,new DataView(a.buffer)];}
// ZIP STORE, UTF-8, no network library. Kept below 150 MiB to bound browser memory.
export async function zipStore(entries) {
  let offset=0;const chunks=[],central=[];const names=new Set();
  if(entries.length>500)throw Error('Quá nhiều tệp trong một phiên.');
  for(const {name,blob} of entries){
    if(!name || name.startsWith('/') || name.includes('\\') || name.split('/').some(s=>!s||s==='.'||s==='..') || names.has(name))throw Error('Đường dẫn ZIP không hợp lệ');
    names.add(name);if(blob.size+offset>150*1024*1024)throw Error('Phiên quá lớn. Giữ tối đa 150 MiB mỗi gói.');
    const bytes=new Uint8Array(await blob.arrayBuffer()), filename=enc.encode(name),crc=crc32(bytes);
    const [local,v]=header(30);v.setUint32(0,0x04034b50,true);v.setUint16(4,20,true);v.setUint16(6,0x800,true);
    v.setUint16(12,33,true);v.setUint32(14,crc,true);v.setUint32(18,bytes.length,true);v.setUint32(22,bytes.length,true);v.setUint16(26,filename.length,true);
    chunks.push(local,filename,bytes);
    const [c,cv]=header(46);cv.setUint32(0,0x02014b50,true);cv.setUint16(4,20,true);cv.setUint16(6,20,true);cv.setUint16(8,0x800,true);cv.setUint16(14,33,true);
    cv.setUint32(16,crc,true);cv.setUint32(20,bytes.length,true);cv.setUint32(24,bytes.length,true);cv.setUint16(28,filename.length,true);cv.setUint32(42,offset,true);
    central.push(c,filename);offset+=local.length+filename.length+bytes.length;
  }
  const centralSize=central.reduce((n,x)=>n+x.length,0),[end,ev]=header(22);ev.setUint32(0,0x06054b50,true);
  ev.setUint16(8,entries.length,true);ev.setUint16(10,entries.length,true);ev.setUint32(12,centralSize,true);ev.setUint32(16,offset,true);
  return new Blob([...chunks,...central,end],{type:'application/zip'});
}
export function jsonBlob(value){return new Blob([JSON.stringify(value,null,2)+'\n'],{type:'application/json'});}
