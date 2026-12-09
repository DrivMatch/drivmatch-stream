"""Build only a LAB adapter from the exact delivered player functions; no eval in browser."""
from pathlib import Path
s=Path("site/tv.js").read_text()
block=s[s.index("function youtubeTrace("):s.index("function attachOfficial(")]
assert "function startYoutubeSignal(" in block
wrapper=r"""
var youtubeApiWaiters=[],youtubeApiLoading=false,youtubePlayer=null,youtubeAttempted={},youtubeActiveId="",youtubeApiEpoch=0,youtubeEnded={},youtubeVideos={};
var officialFrame=document.getElementById("official-embed"),youtubeExpiryTimer;
function D(id){return document.getElementById(id);}
function T(el,t){if(el)el.textContent=t;}
function visibleEl(el,on){if(el)el.hidden=!on;}
function updateYouTubeRanking(){}
function recoverYoutubeSignal(){return false;}
var trace=[];window.__streamNowLabTrace=function(kind,value){trace.push({kind:kind,value:value,ms:Date.now()});};
D("player-frame").className="player-frame youtube-frame";D("player-empty").hidden=true;D("video").hidden=true;
startYoutubeSignal({id:"M7lc1UVf-VE",expires:Date.now()+120000});
function readPlayer(method){try{return youtubePlayer&&typeof youtubePlayer[method]==="function"?youtubePlayer[method]():null;}catch(e){return null;}}
window.labYT={sample:function(){return {trace:trace.slice(),api:!!(window.YT&&window.YT.Player),iframeVisible:!officialFrame.hidden,iframeWidth:officialFrame.clientWidth,iframeHeight:officialFrame.clientHeight,ready:!!youtubePlayer&&typeof youtubePlayer.getCurrentTime==="function",time:readPlayer("getCurrentTime"),state:readPlayer("getPlayerState"),label:D("play-status").textContent,ended:!!youtubeEnded["M7lc1UVf-VE"]};},seekEnd:function(){youtubePlayer.seekTo(Math.max(0,youtubePlayer.getDuration()-2),true);}};
"""
Path("ui-dist/lab-youtube-adapter.js").write_text("(function(){\n"+block+wrapper+"\n})();\n")
