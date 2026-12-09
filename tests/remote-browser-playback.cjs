const {chromium}=require("playwright");
const fs=require("node:fs"),http=require("node:http");
(async()=>{
 const lines=fs.readFileSync("site/daily-autopilot.m3u8","utf8").split(/\r?\n/);
 const selected=[],seen=new Set();
 for(let i=0;i<lines.length-1;i++){
  if(!lines[i].startsWith("#EXTINF")||!/^https:\/\//.test(lines[i+1]))continue;
  const url=lines[i+1];if(!/\.m3u8(?:[?#]|$)/i.test(url))continue;
  const country=(/tvg-country="([^"]+)"/.exec(lines[i])||[])[1];
  if(!country||seen.has(country))continue;
  seen.add(country);selected.push({country,url});if(selected.length===12)break;
 }
 const server=http.createServer((req,res)=>{
  if(req.url==="/hls.js"){res.setHeader("Content-Type","application/javascript");return res.end(fs.readFileSync(require.resolve("hls.js/dist/hls.min.js")));}
  res.setHeader("Content-Type","text/html");res.end('<video muted autoplay playsinline></video><script src="/hls.js"></script>');
 });
 await new Promise(r=>server.listen(0,"127.0.0.1",r));
 let browser;const results=[];
 try{
  browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
  for(const row of selected){
   const page=await browser.newPage();
   try{
    await page.goto("http://127.0.0.1:"+server.address().port);
    const result=await page.evaluate(url=>new Promise(resolve=>{
     const v=document.querySelector("video");let done=false,hls=null,baselineAudio=Number(v.webkitAudioDecodedByteCount)||0;
     const finish=(status)=>{if(done)return;done=true;clearInterval(poll);clearTimeout(timer);const q=v.getVideoPlaybackQuality();resolve({status,seconds:v.currentTime,frames:q.totalVideoFrames,width:v.videoWidth,height:v.videoHeight,audioDecodedBytes:Math.max(0,(Number(v.webkitAudioDecodedByteCount)||0)-baselineAudio),audioCounterSupported:typeof v.webkitAudioDecodedByteCount==="number"});if(hls)hls.destroy();};
     const poll=setInterval(()=>{if(v.currentTime>=3&&v.videoWidth>0&&v.getVideoPlaybackQuality().totalVideoFrames>0){if((Number(v.webkitAudioDecodedByteCount)||0)>baselineAudio)finish("AV_DECODED");else if(v.currentTime>=8)finish("VIDEO_ONLY_OR_AUDIO_UNVERIFIED");}},250);
     const timer=setTimeout(()=>finish("TIMEOUT"),25000);
     if(!Hls.isSupported()){finish("HLS_UNSUPPORTED");return;}
     hls=new Hls();hls.on(Hls.Events.ERROR,(_,d)=>{if(d.fatal)finish("HLS_FATAL")});hls.on(Hls.Events.MEDIA_ATTACHED,()=>hls.loadSource(url));hls.on(Hls.Events.MANIFEST_PARSED,()=>v.play().catch(()=>finish("PLAY_REJECTED")));hls.attachMedia(v);
    }),row.url);
    results.push({country:row.country,...result});
   }catch(e){results.push({country:row.country,status:"BROWSER_ERROR"});}finally{await page.close();}
  }
 }finally{if(browser)await browser.close();await new Promise(r=>server.close(r));}
 const report={tested:results.length,decoded_video:results.filter(x=>["AV_DECODED","VIDEO_ONLY_OR_AUDIO_UNVERIFIED"].includes(x.status)).length,decoded_av:results.filter(x=>x.status==="AV_DECODED").length,scope:"remote video frames and Chromium decoded audio byte counter; muted output; no audibility, rights or Samsung certification",results};
 fs.writeFileSync("remote-browser-report.json",JSON.stringify(report,null,2));console.log(JSON.stringify(report));
 if(!report.tested)process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
