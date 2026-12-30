import {strict as assert} from 'node:assert';
import {CloudSync} from './dist/sync.mjs';
let online=true,uploads=0,changes=0;const id='a'.repeat(64);
globalThis.fetch=async(path,options={})=>{
 if(!online)throw Error('EXAMPLE_ONLY_OFFLINE');
 if(path==='/api/me')return Response.json({person_id:'xuan_huan'});
 if(path==='/api/upload'){
  const body=new Uint8Array(await options.body.arrayBuffer()),size=new DataView(body.buffer).getUint32(0,true),metadata=JSON.parse(new TextDecoder().decode(body.subarray(4,4+size)));
  assert.equal(metadata.consent_to_cloud_upload,true);assert.equal(metadata.asset.name,'photo_001.jpg');assert.equal(new TextDecoder().decode(body.subarray(4+size)),'EXAMPLE_ONLY');uploads++;return Response.json({receipt_id:id});
 }
 if(path.startsWith('/api/status'))return Response.json({records:[{receipt_id:id,project_downloaded_at:'2026-12-09T00:00:00Z'}]});
 if(path==='/api/files/'+id&&options.method==='DELETE')return Response.json({deleted:true});
 throw Error('Unexpected fixture route');
};
const cloud=new CloudSync('EXAMPLE_ONLY_INVITE',()=>changes++);await cloud.verify('xuan_huan');await assert.rejects(cloud.verify('anh_hao'));
const session={person_id:'xuan_huan'},asset={name:'photo_001.jpg',kind:'photo',blob:new Blob(['EXAMPLE_ONLY']),sha256:'b'.repeat(64),complete:true,metadata:{quality:{passed:true}}};
online=false;await cloud.send(session,asset);assert.equal(asset.sync.status,'UPLOAD_FAILED');assert.equal(cloud.pending,0);
online=true;await cloud.send(session,asset);assert.equal(asset.sync.status,'STORED_PENDING_REVIEW');assert.equal(uploads,1);await cloud.send(session,asset);assert.equal(uploads,1);
await cloud.refresh([asset]);assert.equal(asset.sync.project_downloaded,true);await cloud.remove(asset);assert.equal(asset.sync.status,'DELETED');
await cloud.send(session,{...asset,sync:null,complete:false});await cloud.send(session,{...asset,sync:null,metadata:{quality:{passed:false}}});assert.equal(uploads,1);assert.ok(changes>=6);
console.log('PASS sync: framing, wrong-person code, failed upload/retry, idempotence, low-quality exclusion, project receipt and deletion');
