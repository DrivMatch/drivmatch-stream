/* ES5-compatible country guide policy, adapted from Road TV freshness and identity gates. */
(function(root){
"use strict";
function rank(c,lookup,now){
 var id=c.priorityLiveId||c.liveId;
 var e=id&&lookup(id);
 return e&&!e.external&&e.verifiedSource&&now<e.expires&&isFinite(e.rank)&&e.rank>0&&e.rank<=now?e.rank:0;
}
function compare(a,b,lookup,now){
 var d=rank(b,lookup,now)-rank(a,lookup,now);
 if(d)return d;
 var x=String(a.originalName||a.name||"").toLowerCase(),y=String(b.originalName||b.name||"").toLowerCase();
 return x<y?-1:x>y?1:0;
}
function merge(base,live,lookup,now){
 var fresh=live.filter(function(c){return rank(c,lookup,now)>0&&c.embed&&c.embed.channelId;});
 fresh.sort(function(a,b){return compare(a,b,lookup,now);});
 var chosen=Object.create(null),used=Object.create(null),out=[],i,c,key;
 for(i=0;i<fresh.length;i++){c=fresh[i];key=c.embed.channelId;if(!chosen[key])chosen[key]=c;}
 for(i=0;i<base.length;i++){
  c=base[i];key=c.embed&&c.embed.channelId;
  if(key&&chosen[key]&&!used[key]&&!c.premium){
   var e=chosen[key],m={},p;
   for(p in c)if(Object.prototype.hasOwnProperty.call(c,p))m[p]=c[p];
   m.priorityLiveId=e.liveId;used[key]=true;
   if(!c.urls||!c.urls.length){m.liveId=e.liveId;m.liveTitle=e.liveTitle;m.regionRestricted=e.regionRestricted;m.embed=e.embed;m.officialUrl=e.officialUrl;}
   out.push(m);
  }else out.push(c);
 }
 for(i=0;i<fresh.length;i++){c=fresh[i];key=c.embed.channelId;if(!used[key]){out.push(c);used[key]=true;}}
 return out.sort(function(a,b){return compare(a,b,lookup,now);});
}
var api={rank:rank,compare:compare,merge:merge};
if(typeof module==="object"&&module.exports)module.exports=api;else root.StreamNowCountryLive=api;
})(this);
