import {strict as assert} from 'node:assert';
import {writeFile} from 'node:fs/promises';
import {PEOPLE,SESSIONS,durationFor,promptAt,makeSession,extensionFor,crc32,exportable,manifestFor,zipStore} from './dist/core.mjs';
const session=makeSession({person:'xuan_huan',code:'V01',camera:'Test camera',lighting:'front_even',now:new Date('2026-12-09T01:00:00Z'),nonce:'abc123'});
assert.equal(Object.keys(PEOPLE).length,4);assert.equal(Object.keys(SESSIONS).length,6);
assert.equal(session.split,'validation');assert.equal(session.identity_confirmed,false);assert.equal(session.consent_to_local_project_use,true);
assert.equal(durationFor('E01'),45);assert.equal(durationFor('T02'),25);assert.throws(()=>durationFor('X01'));
assert.throws(()=>makeSession({person:'member_001',code:'V01',camera:'c',lighting:'normal',nonce:'abc'}));
assert.throws(()=>makeSession({person:'xuan_huan',code:'V01',camera:'c',lighting:'normal',nonce:'../abc'}));
assert.match(promptAt(0,45)[0],/thẳng/);assert.match(promptAt(8,45)[0],/trái/);assert.equal(promptAt(45,45),promptAt(500,45));
assert.equal(extensionFor('video/webm;codecs=vp8'),'webm');assert.equal(extensionFor('video/mp4'),'mp4');assert.throws(()=>extensionFor('video/x-unknown'));
assert.equal(crc32(new TextEncoder().encode('123456789')),0xcbf43926);
const assets=[{name:'video_001.webm',kind:'video',sha256:'a'.repeat(64),blob:new Blob(['synthetic video fixture']),complete:true,reviewed:true},
{name:'partial.webm',kind:'video',blob:new Blob(['partial']),complete:false,reviewed:true},
{name:'unreviewed.jpg',kind:'photo',blob:new Blob(['unreviewed']),complete:true,reviewed:false}];
assert.equal(exportable(assets).length,1);const manifest=manifestFor(session,assets);assert.equal(manifest.samples[0].verification,'UNVERIFIED');assert.equal(manifest.samples[0].presentation_type,'ORIGINAL_VIDEO');
assert.equal(manifest.samples.length,1);assert.match(manifest.samples[0].file_path,/xuan_huan\/validation\/V01_/);
await assert.rejects(zipStore([{name:'../escape',blob:new Blob(['x'])}]));
await assert.rejects(zipStore([{name:'a',blob:new Blob(['x'])},{name:'a',blob:new Blob(['y'])}]));
const zip=await zipStore([{name:'ghi_chú.txt',blob:new Blob(['Tiếng Việt'])},{name:'empty',blob:new Blob([])}]);
if(process.argv[2])await writeFile(process.argv[2],Buffer.from(await zip.arrayBuffer()));
console.log('PASS: identity/splits, review and incomplete gates, provenance, MIME, prompts, CRC32 and ZIP paths');
