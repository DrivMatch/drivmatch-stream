const { chromium } = require('playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const http = require('node:http');
(async()=>{
 const source=fs.readFileSync('site/tv.js','utf8');
 const html=fs.readFileSync('site/tv.html','utf8');
 const server=http.createServer((req,res)=>{
  if(req.url==='/'){res.setHeader('Content-Type','text/html');return res.end(html);}
  if(req.url.startsWith('/stream/session')){res.setHeader('Content-Type','application/json');return res.end('{"allowed":true,"user_id":"browser-test"}');}
  if(req.url.startsWith('/stream/tv/tv.js')){res.setHeader('Content-Type','application/javascript');return res.end(source);}
  if(req.url.startsWith('/stream/tv/country-live-policy.js')){res.setHeader('Content-Type','application/javascript');return res.end(fs.readFileSync('site/country-live-policy.js'));}
  if(req.url.startsWith('/stream/official-access.json')){res.setHeader('Content-Type','application/json');return res.end(fs.readFileSync('site/official-access.json'));}
  res.statusCode=404;res.end('');
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 let browser;
 try{
  browser=await chromium.launch({headless:true,args:['--no-sandbox']});
  const page=await browser.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>route.request().url().startsWith('http://127.0.0.1:')?route.continue():route.abort());
  await page.goto('http://127.0.0.1:'+server.address().port+'/',{waitUntil:'domcontentloaded'});
  assert.equal(await page.locator('#video').count(),1);
  assert.equal(await page.locator('#official-embed').count(),1);
  assert.equal(await page.locator('#official-embed').getAttribute('allowfullscreen'),'');
  const result=await page.evaluate(({source})=>{
   const extract=(a,b)=>source.slice(source.indexOf('function '+a+'('),source.indexOf('function '+b+'('));
   const video=document.querySelector('#video'), frame=document.querySelector('#official-embed');
   const c={id:'fixture',code:'US',urls:['https://example.com/live.m3u8'],embed:{channelId:'UCfixture'},identityBinding:{level:'PUBLISHER_CONFIRMED',activation:'APPROVED',reviewed:true,country:'US',youtubeChannelId:'UCfixture',evidence:'synthetic fixture',urls:['https://example.com/live.m3u8']}};
   const calls=[];
   const program=extract('hasVerifiedCrossModeBinding','recoverActiveSignal')+extract('nextYoutubeSignal','recoverYoutubeSignal')+`
    var selected=c,crossModeUsed=false,youtubeVideos={a:{id:'live',channelId:'UCfixture',verifiedSource:true,expires:Date.now()+60000,rank:1}};
    function D(id){return document.getElementById(id)}
    function visibleEl(el,on){el.hidden=!on;el.style.display=on?'':'none'}
    function clearPlaybackWatch(){calls.push('clear-hls')}
    function clearOfficialFrame(){visibleEl(frame,false);calls.push('clear-youtube')}
    function startYoutubeSignal(e){visibleEl(frame,true);calls.push(e.id)}
    function startPlaybackWatch(c,i){calls.push(c.id+':'+i)}
    var forward=switchToVerifiedYoutube(c),forwardVisible=!frame.hidden&&video.hidden,cycleBlocked=!switchToVerifiedHls(c);
    crossModeUsed=false;
    var reverse=switchToVerifiedHls(c),reverseVisible=frame.hidden&&!video.hidden;
    return {forward,forwardVisible,cycleBlocked,reverse,reverseVisible,identityPreserved:selected===c,calls};
   `;
   return new Function('c','calls','video','frame',program)(c,calls,video,frame);
  },{source});
  for(const k of ['forward','forwardVisible','cycleBlocked','reverse','reverseVisible','identityPreserved'])assert.equal(result[k],true,k);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({status:'PASS',scope:'Chromium DOM smoke and extracted transition functions with mocked playback; no remote decoding or deployment',...result}));
 } finally {if(browser)await browser.close();await new Promise(r=>server.close(r));}
})().catch(e=>{console.error(e);process.exitCode=1});
