export const QUALITY_VERSION='collection_quality_v2';
// Collection guidance only. These bounds do not change PAD or identity thresholds.
export const LIMITS=Object.freeze({minFacePx:120,minConfidence:.8,minMean:45,maxMean:220,minBlur:40,maxAgeMs:1000,minGoodRatio:.8,minSamples:12});
export const REASONS={NO_FACE:'Chưa thấy mặt — nhìn vào camera và tránh che mặt.',MULTI_FACE:'Có nhiều mặt — chỉ để một người trong hình.',SMALL_FACE:'Mặt còn nhỏ — đưa camera gần hơn.',FRAME_EDGE:'Mặt sát mép — đưa cả đầu về giữa hình.',LOW_CONFIDENCE:'Camera chưa thấy mặt rõ — quay nhẹ về chính diện.',DARK:'Mặt thiếu sáng — thêm đèn ở phía trước.',BRIGHT:'Mặt quá sáng — tránh đèn chiếu gắt.',BLUR:'Mặt đang mờ — giữ máy chắc và chuyển động chậm.',UNAVAILABLE:'Chưa kiểm tra được mặt — không tự xác nhận chất lượng.',STALE:'Tín hiệu chất lượng đã cũ — chờ camera cập nhật.'};
export function evaluateQuality({faces,width,height,mean,blur,now=0}){
 const reasons=[];let box=null,confidence=null;
 if(!Array.isArray(faces))reasons.push('UNAVAILABLE');
 else if(faces.length===0)reasons.push('NO_FACE');
 else if(faces.length!==1)reasons.push('MULTI_FACE');
 else{
  box=faces[0].box;confidence=faces[0].confidence;
  if(!box||![box.x,box.y,box.w,box.h,confidence].every(Number.isFinite)||box.w<=0||box.h<=0)reasons.push('UNAVAILABLE');
  else{
   if(Math.min(box.w,box.h)<LIMITS.minFacePx)reasons.push('SMALL_FACE');
   if(box.x<width*.03||box.y<height*.03||box.x+box.w>width*.97||box.y+box.h>height*.97)reasons.push('FRAME_EDGE');
   if(confidence<LIMITS.minConfidence)reasons.push('LOW_CONFIDENCE');
   if(!Number.isFinite(mean)||!Number.isFinite(blur))reasons.push('UNAVAILABLE');
   else{if(mean<LIMITS.minMean)reasons.push('DARK');if(mean>LIMITS.maxMean)reasons.push('BRIGHT');if(blur<LIMITS.minBlur)reasons.push('BLUR');}
  }
 }
 return {version:QUALITY_VERSION,at_ms:now,good:reasons.length===0,reasons,box,confidence,mean:Number.isFinite(mean)?mean:null,blur:Number.isFinite(blur)?blur:null};
}
export function freshQuality(q,now){return !!q?.good && now-q.at_ms>=0 && now-q.at_ms<=LIMITS.maxAgeMs;}
export function summarizeQuality(samples,duration){
 const reasons={};for(const s of samples)for(const r of s.reasons)reasons[r]=(reasons[r]||0)+1;
 const good=samples.filter(s=>s.good).length,ratio=samples.length?good/samples.length:0;
 let maxGap=0;for(let i=1;i<samples.length;i++)maxGap=Math.max(maxGap,samples[i].at_ms-samples[i-1].at_ms);
 const span=samples.length>1?samples.at(-1).at_ms-samples[0].at_ms:0;
 const passed=samples.length>=LIMITS.minSamples&&ratio>=LIMITS.minGoodRatio&&!reasons.MULTI_FACE&&maxGap<=1500&&span>=Math.max(0,duration*1000-1500)&&samples.at(-1)?.good===true;
 return {version:QUALITY_VERSION,passed,samples:samples.length,good_samples:good,good_ratio:ratio,max_gap_ms:maxGap,span_ms:span,reasons,scope:'HEURISTIC_COLLECTION_ONLY_NOT_PAD_OR_IDENTITY'};
}
export function pixelMetrics(rgba,width,height){
 const gray=new Float32Array(width*height);let mean=0;for(let i=0;i<gray.length;i++){gray[i]=.299*rgba[4*i]+.587*rgba[4*i+1]+.114*rgba[4*i+2];mean+=gray[i];}mean/=gray.length;
 let sum=0,squares=0,n=0;for(let y=1;y<height-1;y++)for(let x=1;x<width-1;x++){const i=y*width+x,v=gray[i-width]+gray[i+width]+gray[i-1]+gray[i+1]-4*gray[i];sum+=v;squares+=v*v;n++;}
 return {mean,blur:n?Math.max(0,squares/n-(sum/n)**2):0};
}
export class QualityMonitor{
 constructor(video,onResult){this.video=video;this.onResult=onResult;this.running=false;this.lastFrame=-1;this.canvas=document.createElement('canvas');this.context=this.canvas.getContext('2d',{willReadFrequently:true});this.roi=document.createElement('canvas');this.roi.width=160;this.roi.height=160;this.roiContext=this.roi.getContext('2d',{willReadFrequently:true});}
 async start(){
  this.running=true;
  try{
   const {FilesetResolver,FaceDetector}=await import('./vendor/vision_bundle.mjs');
   const files=await FilesetResolver.forVisionTasks(new URL('./vendor/wasm',import.meta.url).href);
   this.detector=await FaceDetector.createFromOptions(files,{baseOptions:{modelAssetPath:new URL('./vendor/blaze_face_short_range.tflite',import.meta.url).href,delegate:'CPU'},runningMode:'VIDEO',minDetectionConfidence:.5});
   if(this.running)this.loop();else this.detector.close();
  }catch{this.onResult(evaluateQuality({faces:null,width:0,height:0,now:performance.now()}));}
 }
 stop(){this.running=false;clearTimeout(this.timer);this.detector?.close();this.detector=null;}
 loop(){
  if(!this.running)return;
  const v=this.video;
  try{if(v.readyState>=2&&v.currentTime!==this.lastFrame){
   this.lastFrame=v.currentTime;const w=v.videoWidth,h=v.videoHeight,scale=Math.min(1,640/w);this.canvas.width=Math.round(w*scale);this.canvas.height=Math.round(h*scale);this.context.drawImage(v,0,0,this.canvas.width,this.canvas.height);
   const result=this.detector.detectForVideo(this.canvas,performance.now());
   const faces=result.detections.map(d=>({box:{x:d.boundingBox.originX/scale,y:d.boundingBox.originY/scale,w:d.boundingBox.width/scale,h:d.boundingBox.height/scale},confidence:d.categories[0].score}));
   let metrics={mean:null,blur:null};if(faces.length===1){const b=faces[0].box,x=Math.max(0,b.x),y=Math.max(0,b.y),bw=Math.min(w-x,b.w),bh=Math.min(h-y,b.h);if(bw>1&&bh>1){this.roiContext.drawImage(v,x,y,bw,bh,0,0,160,160);metrics=pixelMetrics(this.roiContext.getImageData(0,0,160,160).data,160,160);}}
   this.onResult(evaluateQuality({faces,width:w,height:h,...metrics,now:performance.now()}));
  }}catch{this.onResult(evaluateQuality({faces:null,width:0,height:0,now:performance.now()}));}
  this.timer=setTimeout(()=>this.loop(),300);
 }
}
