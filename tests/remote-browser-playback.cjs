const {chromium}=require("playwright");
const fs=require("node:fs"),http=require("node:http");
(async()=>{
 const selected=JSON.parse(fs.readFileSync("browser-av-input.json","utf8"));
 if(!selected.length)throw Error("No matched FFmpeg-approved signals");
 const server=http.createServer((req,res)=>{
  if(req.url==="/hls.js"){res.setHeader("Content-Type","application/javascript");return res.end(fs.readFileSync(require.resolve("hls.js/dist/hls.min.js")));}
  res.setHeader("Content-Type","text/html");res.end('<video muted autoplay playsinline></video><script src="/hls.js"></script>');
 });
 await new Promise(r=>server.listen(0,"127.0.0.1",r));
 let browser;const results=[];let capabilities=null;
 try{
  browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox"]});
  const probe=await browser.newPage();
  capabilities=await probe.evaluate(()=>({ua:navigator.userAgent,h264:MediaSource.isTypeSupported('video/mp4; codecs="avc1.42E01E"'),aac:MediaSource.isTypeSupported('audio/mp4; codecs="mp4a.40.2"')}));
  await probe.close();console.log("CODEC_PREFLIGHT",JSON.stringify(capabilities));
  if(!capabilities.h264||!capabilities.aac)throw Error("Chrome codec preflight failed");
  for(const row of selected){
   const page=await browser.newPage();
   try{
    await page.goto("http://127.0.0.1:"+server.address().port);
    const failures=[],httpEvidence=[],corsMessages=[];page.on("requestfailed",r=>{if(failures.length<10)failures.push(String(r.failure()?.errorText||"unknown"));});page.on("response",r=>{if(httpEvidence.length<20&&r.url().startsWith("https://"))httpEvidence.push({status:r.status(),cors:r.headers()["access-control-allow-origin"]||null});});page.on("console",m=>{if(/CORS policy|Access-Control-Allow-Origin/i.test(m.text()))corsMessages.push("CORS_BLOCK_REPORTED");});
    const result=await page.evaluate(url=>new Promise(resolve=>{
     const v=document.querySelector("video");let done=false,hls=null,detail=null,baselineAudio=Number(v.webkitAudioDecodedByteCount)||0,first=null;
     const finish=(status)=>{if(done)return;done=true;clearInterval(poll);clearTimeout(timer);const q=v.getVideoPlaybackQuality();resolve({status,detail,seconds:v.currentTime,frames:q.totalVideoFrames,width:v.videoWidth,height:v.videoHeight,audioDecodedBytes:Math.max(0,(Number(v.webkitAudioDecodedByteCount)||0)-baselineAudio),audioCounterSupported:typeof v.webkitAudioDecodedByteCount==="number"});if(hls)hls.destroy();};
     const poll=setInterval(()=>{const frames=v.getVideoPlaybackQuality().totalVideoFrames,audio=Number(v.webkitAudioDecodedByteCount)||0;if(v.videoWidth>0&&frames>0&&!v.paused){if(!first)first={time:v.currentTime,frames,audio};else if(v.currentTime-first.time>=3&&frames-first.frames>=30&&audio>first.audio)finish("AV_DECODED");else if(v.currentTime-first.time>=8)finish("VIDEO_ONLY_OR_AUDIO_UNVERIFIED");}},250);
     const timer=setTimeout(()=>finish("TIMEOUT"),45000);
     if(!Hls.isSupported()){finish("HLS_UNSUPPORTED");return;}
     hls=new Hls();hls.on(Hls.Events.ERROR,(_,d)=>{if(d.fatal){detail={type:d.type,details:d.details,httpStatus:d.response?.code||null};finish("HLS_FATAL")}});hls.on(Hls.Events.MEDIA_ATTACHED,()=>hls.loadSource(url));hls.on(Hls.Events.MANIFEST_PARSED,()=>v.play().catch(()=>finish("PLAY_REJECTED")));hls.attachMedia(v);
    }),row.url);
    results.push({id:row.id,country:row.country,...result,requestFailures:failures,httpEvidence,corsMessages});
   }catch(e){results.push({id:row.id,country:row.country,status:"BROWSER_ERROR"});}finally{await page.close();}
  }
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
 const report={capabilities,tested:results.length,decoded_video:results.filter(x=>["AV_DECODED","VIDEO_ONLY_OR_AUDIO_UNVERIFIED"].includes(x.status)).length,decoded_av:results.filter(x=>x.status==="AV_DECODED").length,scope:"remote video frames and Chromium decoded audio byte counter; muted output; no audibility, rights or Samsung certification",results};
 fs.writeFileSync("remote-browser-report.json",JSON.stringify(report,null,2));console.log(JSON.stringify(report));
 if(!report.tested||!report.decoded_av)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
