// Chromium with synthetic camera only. No physical webcam or participant media.
import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile,rm,mkdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {strict as assert} from 'node:assert';
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const baseUrl=process.argv[2]||'http://localhost:8765';
const profile=await mkdtemp(path.join(tmpdir(),'collection-browser-'));
const download=path.join(profile,'downloads');await mkdir(download);
const chrome=spawn('/usr/bin/google-chrome',['--headless=new','--no-sandbox','--disable-dev-shm-usage','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--remote-debugging-port=0',`--user-data-dir=${profile}`,'about:blank'],{stdio:'ignore'});
let socket;const pending=new Map();let seq=0;const errors=[];let page;
try{
  let port;for(let i=0;i<100;i++){try{port=(await readFile(path.join(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];break;}catch{}await wait(100);}if(!port)throw Error('Chromium did not start');
  const targets=await(await fetch(`http://127.0.0.1:${port}/json`)).json();
  socket=new WebSocket(targets.find(t=>t.type==='page').webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
  socket.onmessage=e=>{const p=JSON.parse(e.data);if(p.id){const task=pending.get(p.id);pending.delete(p.id);if(p.error)task.reject(Error(p.error.message));else task.resolve(p.result);}if(p.method==='Runtime.exceptionThrown')errors.push(p.params.exceptionDetails.text);};
  const cmd=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
  const js=async expression=>{const r=await cmd('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
  const until=async expression=>{for(let i=0;i<400;i++){if(await js(expression))return;await wait(100);}throw Error(`Timeout: ${expression}`);};
  await cmd('Runtime.enable');await cmd('Network.enable');const requests=[];socket.addEventListener('message',e=>{const p=JSON.parse(e.data);if(p.method==='Network.requestWillBeSent')requests.push({method:p.params.request.method,url:p.params.request.url});});
  await cmd('Page.setDownloadBehavior',{behavior:'allow',downloadPath:download});
  await cmd('Page.navigate',{url:baseUrl});await until('document.querySelector("#enable") && document.readyState === "complete"');
  await js('document.querySelector("#enable").click()');assert.match(await js('document.querySelector("#message").textContent'),/đồng ý/);
  await js(`document.querySelector('#cameraName').value='SYNTHETIC TEST CAMERA';document.querySelector('#identity').checked=true;document.querySelector('#consent').checked=true;document.querySelector('#session').value='V01';document.querySelector('#session').dispatchEvent(new Event('change'));document.querySelector('#enable').click();`);
  await until('document.querySelector("#preview").srcObject && document.querySelector("#qualityTitle").textContent.includes("Chưa thấy mặt")');
  assert.equal(await js('document.querySelector("#record").disabled'),true);assert.equal(await js('document.querySelector("#photo").disabled'),true);
  // First verified the actual bundled model on a no-face synthetic camera.
  // Replace only the test page's monitor instance for the rest of the capture flow.
  await js(`(async()=>{document.querySelector('#close').click();const mod=await import('/quality.mjs');mod.QualityMonitor.prototype.start=function(){this.running=true;const emit=()=>this.onResult({version:'collection_quality_v2',at_ms:performance.now(),good:true,reasons:[],box:{x:200,y:100,w:240,h:260},confidence:.99,mean:110,blur:100});emit();this.timer=setInterval(emit,300);};document.querySelector('#enable').click();})()`);
  await until('!document.querySelector("#record").disabled');assert.equal(await js('document.querySelector("#preview").srcObject.getAudioTracks().length'),0);
  await js('document.querySelector("#photo").click()');await until('document.querySelectorAll(".asset").length === 1');
  assert.equal(await js('document.querySelector("#download").disabled'),true);
  await js('document.querySelector(".asset input").click()');assert.equal(await js('document.querySelector("#download").disabled'),false);
  await js('document.querySelector("#record").click()');await until('!document.querySelector("#stop").disabled');await wait(1200);await js('document.querySelector("#stop").click()');await until('!document.querySelector("#record").disabled');
  assert.equal(await js('document.querySelectorAll(".asset")[1].querySelector("input").disabled'),true);
  await js('document.querySelector("#record").click()');await until('!document.querySelector("#stop").disabled');await until('document.querySelectorAll(".asset").length===3 && !document.querySelector("#record").disabled');
  await js('document.querySelectorAll(".asset")[2].querySelector("input").click()');
  await js('document.querySelector("#download").click()');await until('document.querySelector("#exportStatus").textContent.includes("yêu cầu tải")');
  assert.equal(await js('document.querySelector("#preview").srcObject===null'),true);
  assert.deepEqual(requests.filter(r=>/^https?:/.test(r.url)&&(r.method!=='GET'||new URL(r.url).origin!==new URL(baseUrl).origin)),[]);
  const {readdir,copyFile}=await import('node:fs/promises');let files;for(let i=0;i<50;i++){files=(await readdir(download)).filter(x=>x.endsWith('.zip'));if(files.length)break;await wait(100);}assert.equal(files.length,1);
  await copyFile(path.join(download,files[0]),'/tmp/collection-browser-export.zip');
  // Responsive layout check and visual artifact, no participant images.
  await cmd('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert.equal(await js('document.documentElement.scrollWidth <= innerWidth'),true);
  await cmd('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
  const shot=await cmd('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});await writeFile('/tmp/collection-browser.png',Buffer.from(shot.data,'base64'));
  assert.deepEqual(errors,[]);console.log('PASS browser: bundled face model rejects no-face camera, controls block low quality; injected EXAMPLE_ONLY quality tests photo review, partial clip exclusion, guided 25s recording, ZIP, shutdown and 390px layout');
}finally{socket?.close();chrome.kill('SIGTERM');await wait(300);await rm(profile,{recursive:true,force:true});}
