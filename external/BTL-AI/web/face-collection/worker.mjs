// R2 is private. Only allowlisted runtime assets are public, never participant media.
const PEOPLE=['xuan_huan','anh_hao','van_hoang','nhat_trung'];
const SPLITS={E01:'enroll',E02:'enroll',V01:'validation',V02:'validation',T01:'test',T02:'test'};
const MAX=32*1024*1024;
const hex=buffer=>Array.from(new Uint8Array(buffer),b=>b.toString(16).padStart(2,'0')).join('');
const digest=async value=>hex(await crypto.subtle.digest('SHA-256',value));
const enc=new TextEncoder();
function json(value,status=200){return new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});}
function equal(a,b){if(typeof a!=='string'||typeof b!=='string'||!b||a.length!==b.length)return false;let n=0;for(let i=0;i<a.length;i++)n|=a.charCodeAt(i)^b.charCodeAt(i);return n===0;}
function auth(request,env){const key=request.headers.get('Authorization')?.replace(/^Bearer /,'')||'';
 if(equal(key,env.COLLECTION_ADMIN_KEY))return{admin:true};
 const keys=JSON.parse(env.COLLECTION_INVITE_KEYS||'{}');for(const person of PEOPLE)if(equal(key,keys[person]))return{person};return null;}
async function boundedBody(request,max){
 const declared=Number(request.headers.get('Content-Length'));if(declared>max)throw Error('SIZE_LIMIT');
 const reader=request.body?.getReader();if(!reader)throw Error('EMPTY_BODY');const parts=[];let size=0;
 while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>max){await reader.cancel();throw Error('SIZE_LIMIT');}parts.push(value);}
 const bytes=new Uint8Array(size);let at=0;for(const part of parts){bytes.set(part,at);at+=part.byteLength;}return bytes;
}
export function validateMetadata(m,person){
 const s=m?.session,a=m?.asset;
 if(!s||!a||m.consent_to_cloud_upload!==true||s.consent_to_local_project_use!==true||s.participant_identity_confirmed!==true)throw Error('CONSENT_REQUIRED');
 if(s.person_id!==person||s.split!==SPLITS[s.session_code]||!SPLITS[s.session_code])throw Error('IDENTITY_OR_SPLIT_MISMATCH');
 if(!/^[a-zA-Z0-9_-]{1,180}$/.test(s.session_id)||!s.session_id.startsWith(person+'_')||!s.capture_camera?.trim()||s.capture_camera.length>100||!Number.isFinite(Date.parse(s.recorded_at)))throw Error('BAD_SESSION');
 if(!/^(photo_[0-9]{3}\.jpg|video_[0-9]{3}\.(webm|mp4))$/.test(a.name)||!['photo','video'].includes(a.kind)||(a.kind==='photo')!==a.name.endsWith('.jpg')||!Number.isInteger(a.bytes)||a.bytes<1||a.bytes>MAX||!/^[a-f0-9]{64}$/.test(a.sha256))throw Error('BAD_ASSET');
 if(!a.quality?.passed||a.quality.version!=='collection_quality_v2')throw Error('QUALITY_NOT_PASSED');
 if(a.kind==='photo'&&a.quality.good!==true)throw Error('QUALITY_NOT_PASSED');
 if(a.kind==='video'&&(![a.duration_seconds,a.quality.samples,a.quality.good_ratio,a.quality.max_gap_ms,a.quality.span_ms].every(Number.isFinite)||!(a.duration_seconds>=((s.session_code[0]==='E')?44.8:24.8))||a.stop_reason!=='completed'||a.quality.samples<12||a.quality.good_ratio<.8||a.quality.good_ratio>1||a.quality.max_gap_ms>1500||a.quality.max_gap_ms<0||a.quality.span_ms<a.duration_seconds*1000-1500||a.quality.reasons?.MULTI_FACE))throw Error('INCOMPLETE_OR_LOW_QUALITY');
 // Identity/quality self reports are never promoted to verified dataset labels.
 return {session:{...s,folder:`${person}/${s.split}/${s.session_id}`,identity_confirmed:false,review_status:'PENDING_GROUP_REVIEW'},asset:a};
}
export default {async fetch(request,env){
 const url=new URL(request.url),p=url.pathname;
 try{
  if(request.method==='GET'&&Object.hasOwn(STATIC_FILES,p)){const item=STATIC_FILES[p];return new Response(item.body,{headers:{'Content-Type':item.type,'Cache-Control':'no-cache','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Permissions-Policy':'camera=(self), microphone=()'}});}
  if(request.method==='GET'&&Object.hasOwn(PUBLIC_VENDOR,p)){const object=await env.BUCKET.get('public-assets'+p);if(!object)return json({error:'QUALITY_ASSETS_NOT_READY'},503);return new Response(object.body,{headers:{'Content-Type':PUBLIC_VENDOR[p],'Cache-Control':'public, max-age=86400','X-Content-Type-Options':'nosniff'}});}
  if(!p.startsWith('/api/'))return json({error:'NOT_FOUND'},404);
  const origin=request.headers.get('Origin');if(origin&&origin!==url.origin)return json({error:'ORIGIN_NOT_ALLOWED'},403);
  const who=auth(request,env);if(!who)return json({error:'Mã truy cập không hợp lệ.'},401);
  if(p==='/api/me'&&request.method==='GET')return json({person_id:who.person||null,admin:!!who.admin});
  if(p==='/api/status'&&request.method==='GET'&&who.person){
   const ids=(url.searchParams.get('ids')||'').split(',').filter(Boolean);if(ids.length>10||ids.some(id=>!/^[a-f0-9]{64}$/.test(id)))throw Error('BAD_ASSET');
   const records=await Promise.all(ids.map(async id=>{const object=await env.BUCKET.get(`records/${who.person}/${id}.json`);if(!object)return{receipt_id:id,deleted:true};const record=await object.json();return{receipt_id:id,project_downloaded_at:record.project_downloaded_at||null};}));return json({records});
  }
  if(p==='/api/upload'&&request.method==='POST'&&who.person){
   const body=await boundedBody(request,MAX+65540);if(body.length<5)throw Error('BAD_BODY');const size=new DataView(body.buffer,body.byteOffset,body.byteLength).getUint32(0,true);
   if(size<2||size>65536||size+4>=body.length)throw Error('BAD_METADATA_SIZE');
   const {session,asset}=validateMetadata(JSON.parse(new TextDecoder().decode(body.subarray(4,4+size))),who.person),bytes=body.subarray(4+size);
   if(bytes.length!==asset.bytes||await digest(bytes)!==asset.sha256)throw Error('HASH_MISMATCH');
   const id=await digest(enc.encode(`${who.person}/${session.session_id}/${asset.name}`)),recordKey=`records/${who.person}/${id}.json`,existing=await env.BUCKET.get(recordKey);
   if(existing){const old=await existing.json();if(old.sha256!==asset.sha256)throw Error('EXISTING_ASSET_DIFFERENT');return json({receipt_id:id,status:'STORED_PENDING_REVIEW',duplicate:true});}
   const usage=await env.BUCKET.list({prefix:`records/${who.person}/`,limit:250});if(usage.objects.length>=250)throw Error('PARTICIPANT_QUOTA');
   const objectKey=`private/${who.person}/${id}/${asset.name}`;
   await env.BUCKET.put(objectKey,bytes,{httpMetadata:{contentType:asset.kind==='photo'?'image/jpeg':asset.name.endsWith('mp4')?'video/mp4':'video/webm'}});
   const record={schema_version:1,receipt_id:id,person_id:who.person,session,asset,object_key:objectKey,sha256:asset.sha256,received_at:new Date().toISOString(),verification:'UNVERIFIED',status:'STORED_PENDING_REVIEW'};
   await env.BUCKET.put(recordKey,JSON.stringify(record),{httpMetadata:{contentType:'application/json'}});
   return json({receipt_id:id,status:record.status},201);
  }
  const file=p.match(/^\/api\/files\/([a-f0-9]{64})$/);
  if(file){
   let record=null,key=null;for(const person of who.admin?PEOPLE:[who.person]){key=`records/${person}/${file[1]}.json`;const object=await env.BUCKET.get(key);if(object){record=await object.json();break;}}
   if(!record)return json({error:'NOT_FOUND'},404);
   if(request.method==='DELETE'){await env.BUCKET.delete(record.object_key);await env.BUCKET.delete(key);return json({deleted:true});}
   if(request.method==='GET'&&who.admin){const object=await env.BUCKET.get(record.object_key);if(!object)return json({error:'NOT_FOUND'},404);return new Response(object.body,{headers:{'Content-Type':'application/octet-stream','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});}
  }
  if(who.admin&&p==='/api/admin/records'&&request.method==='GET'){
   const page=await env.BUCKET.list({prefix:'records/',limit:25,cursor:url.searchParams.get('cursor')||undefined});const records=await Promise.all(page.objects.map(async o=>(await env.BUCKET.get(o.key)).json()));
   return json({records,cursor:page.truncated?page.cursor:null});
  }
  const ack=p.match(/^\/api\/admin\/ack\/([a-f0-9]{64})$/);
  if(who.admin&&ack&&request.method==='POST'){
   for(const person of PEOPLE){const key=`records/${person}/${ack[1]}.json`,object=await env.BUCKET.get(key);if(object){const record=await object.json();record.project_downloaded_at=new Date().toISOString();await env.BUCKET.put(key,JSON.stringify(record));return json({acknowledged:true});}}
   return json({error:'NOT_FOUND'},404);
  }
  if(who.admin&&p==='/api/admin/storage-probe'&&request.method==='POST'){
   const key=`health/${crypto.randomUUID()}`,value='EXAMPLE_ONLY_STORAGE_PROBE';await env.BUCKET.put(key,value);const read=await env.BUCKET.get(key);const ok=await read.text()===value;await env.BUCKET.delete(key);return json({ok,participant_data_created:false});
  }
  if(who.admin&&p.startsWith('/api/admin/vendor/')&&request.method==='PUT'){
   const path='/vendor/'+p.slice('/api/admin/vendor/'.length);if(!Object.hasOwn(PUBLIC_VENDOR,path))return json({error:'NOT_FOUND'},404);
   const body=await boundedBody(request,16*1024*1024);await env.BUCKET.put('public-assets'+path,body,{httpMetadata:{contentType:PUBLIC_VENDOR[path]}});return json({stored:true});
  }
  return json({error:'NOT_ALLOWED'},403);
 }catch(e){return json({error:['SIZE_LIMIT','BAD_BODY','BAD_METADATA_SIZE','CONSENT_REQUIRED','IDENTITY_OR_SPLIT_MISMATCH','BAD_SESSION','BAD_ASSET','QUALITY_NOT_PASSED','INCOMPLETE_OR_LOW_QUALITY','HASH_MISMATCH','EXISTING_ASSET_DIFFERENT','PARTICIPANT_QUOTA'].includes(e.message)?e.message:'REQUEST_FAILED'},400);}
}};
