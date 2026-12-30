import {jsonBlob} from './core.mjs';
export class CloudSync{
 constructor(key,onStatus){this.key=key;this.onStatus=onStatus;this.pending=0;}
 async verify(person){const response=await fetch('/api/me',{headers:{Authorization:`Bearer ${this.key}`},cache:'no-store'});const result=await response.json();if(!response.ok||result.person_id!==person)throw Error('Mã thu không đúng người đã chọn. Hãy dùng mã riêng Huấn gửi.');return result;}
 async send(session,asset){
  if(asset.sync?.receipt_id)return;
  if(!asset.complete||!asset.metadata.quality?.passed)return;
  this.pending++;asset.sync={status:'UPLOADING'};this.onStatus();
  try{
   const metadata={session,asset:{name:asset.name,kind:asset.kind,sha256:asset.sha256,bytes:asset.blob.size,...asset.metadata},consent_to_cloud_upload:true};
   const meta=jsonBlob(metadata),size=new Uint8Array(4);new DataView(size.buffer).setUint32(0,meta.size,true);
   const response=await fetch('/api/upload',{method:'POST',headers:{Authorization:`Bearer ${this.key}`,'Content-Type':'application/octet-stream'},body:new Blob([size,meta,asset.blob]),signal:AbortSignal.timeout(120000)});
   const result=await response.json();if(!response.ok)throw Error(result.error||'Máy chủ chưa nhận file.');
   asset.sync={status:'STORED_PENDING_REVIEW',receipt_id:result.receipt_id};
  }catch(e){asset.sync={status:'UPLOAD_FAILED',error:e.name==='TimeoutError'?'Gửi quá lâu, hãy thử lại.':e.message};}
  finally{this.pending--;this.onStatus();}
 }
 async remove(asset){if(!asset.sync?.receipt_id)return;const r=await fetch(`/api/files/${asset.sync.receipt_id}`,{method:'DELETE',headers:{Authorization:`Bearer ${this.key}`}});if(!r.ok)throw Error('Chưa xóa được bản trên máy chủ. Hãy thử lại hoặc báo Huấn.');asset.sync={status:'DELETED'};this.onStatus();}
 async refresh(assets){const known=assets.filter(a=>a.sync?.receipt_id).slice(-10);if(!known.length)return;
  try{const r=await fetch('/api/status?ids='+known.map(a=>a.sync.receipt_id).join(','),{headers:{Authorization:`Bearer ${this.key}`},cache:'no-store'});if(!r.ok)return;const result=await r.json();let changed=false;for(const record of result.records){const asset=known.find(a=>a.sync.receipt_id===record.receipt_id);if(record.project_downloaded_at&&!asset.sync.project_downloaded){asset.sync.project_downloaded=true;changed=true;}}if(changed)this.onStatus();}catch{}
 }
}
