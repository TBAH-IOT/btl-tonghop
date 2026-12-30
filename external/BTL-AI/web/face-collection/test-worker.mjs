import {readFile} from 'node:fs/promises';
import {strict as assert} from 'node:assert';
import {makeSession} from './dist/core.mjs';
const source=await readFile(new URL('./dist/server/index.js',import.meta.url),'utf8');const worker=(await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))).default;
class Bucket{constructor(){this.data=new Map();}async put(k,v){this.data.set(k,typeof v==='string'?new TextEncoder().encode(v):new Uint8Array(v));}async get(k){if(!this.data.has(k))return null;const bytes=this.data.get(k);return{body:bytes,text:async()=>new TextDecoder().decode(bytes),json:async()=>JSON.parse(new TextDecoder().decode(bytes))};}async delete(k){this.data.delete(k);}async list({prefix,limit=1000}){return{objects:[...this.data.keys()].filter(k=>k.startsWith(prefix)).slice(0,limit).map(key=>({key})),truncated:false};}}
const env={BUCKET:new Bucket(),COLLECTION_ADMIN_KEY:'EXAMPLE_ONLY_ADMIN',COLLECTION_INVITE_KEYS:JSON.stringify({xuan_huan:'EXAMPLE_ONLY_MEMBER',anh_hao:'EXAMPLE_ONLY_OTHER'})};
const call=(p,method='GET',body=null,key='EXAMPLE_ONLY_MEMBER')=>worker.fetch(new Request('https://example.test'+p,{method,body,headers:{Authorization:'Bearer '+key}}),env);
assert.equal((await call('/api/admin/records','GET',null,'wrong')).status,401);assert.equal((await call('/private/example')).status,404);assert.equal((await call('/api/admin/records')).status,403);
const bytes=new TextEncoder().encode('EXAMPLE_ONLY_NOT_REAL_MEDIA'),hash=Buffer.from(await crypto.subtle.digest('SHA-256',bytes)).toString('hex');
const session=makeSession({person:'xuan_huan',code:'E01',camera:'EXAMPLE_ONLY',lighting:'normal',nonce:'abc'});
const metadata={session,asset:{name:'photo_001.jpg',kind:'photo',bytes:bytes.length,sha256:hash,quality:{passed:true,good:true,version:'collection_quality_v2'}},consent_to_cloud_upload:true};
function body(m,b=bytes){const json=new TextEncoder().encode(JSON.stringify(m)),header=new Uint8Array(4);new DataView(header.buffer).setUint32(0,json.length,true);return new Blob([header,json,b]);}
for(const change of [m=>m.consent_to_cloud_upload=false,m=>m.session.person_id='anh_hao',m=>m.asset.name='../escape.jpg',m=>m.asset.quality.passed=false,m=>m.asset.sha256='a'.repeat(64)]){const m=structuredClone(metadata);change(m);assert.equal((await call('/api/upload','POST',body(m))).status,400);}
let response=await call('/api/upload','POST',body(metadata));assert.equal(response.status,201);const receipt=(await response.json()).receipt_id;
assert.equal((await call('/api/files/'+receipt)).status,403);assert.equal((await call('/api/files/'+receipt,'DELETE',null,'EXAMPLE_ONLY_OTHER')).status,404);
response=await call('/api/upload','POST',body(metadata));assert.equal((await response.json()).duplicate,true);
response=await call('/api/admin/records','GET',null,'EXAMPLE_ONLY_ADMIN');const result=await response.json();assert.equal(result.records.length,1);assert.equal(result.records[0].verification,'UNVERIFIED');assert.equal(result.records[0].session.identity_confirmed,false);
response=await call('/api/files/'+receipt,'GET',null,'EXAMPLE_ONLY_ADMIN');assert.equal(await response.text(),'EXAMPLE_ONLY_NOT_REAL_MEDIA');
assert.equal((await call('/api/files/'+receipt,'DELETE')).status,200);assert.equal((await call('/api/files/'+receipt)).status,404);
response=await call('/api/admin/storage-probe','POST',null,'EXAMPLE_ONLY_ADMIN');assert.equal((await response.json()).ok,true);assert.equal(env.BUCKET.data.size,0);
console.log('PASS Worker: authorization, identity/split/consent/quality/path/hash validation, private media, idempotent uploads, unverified labels, deletion and storage probe');
