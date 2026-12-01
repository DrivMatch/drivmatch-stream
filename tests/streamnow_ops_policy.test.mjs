import test from 'node:test';
import assert from 'node:assert/strict';
import {WATCHED,eligibleRun,shouldRetry,runIncidentKey,missedSchedules,saoPauloParts,shouldRecoverMissing,resumableFullAudit,canCloseRecoveredAuditIncident,githubContentsNeedsBlobFetch,decodeCanonicalGitBlob,isQuietHours,youtubeNeedsIntervention} from '../scripts/streamnow_ops_policy.mjs';
const run=(override={})=>({
 id:123,name:'Stream Now full-channel health audit',head_branch:'main',
 status:'completed',conclusion:'failure',run_attempt:1,
 ...override
});
test('six operational workflows covered, including account-favorite integrity',()=>{
 assert.equal(WATCHED.size,6);
 assert.ok(WATCHED.has('Stream Now P0 favorites integrity — independent account audits'));
});
test('one bounded rerun only, and only on main branch',()=>{
 assert.equal(shouldRetry(run()),true);
 assert.equal(shouldRetry(run({run_attempt:2})),false);
 assert.equal(shouldRetry(run({head_branch:'untrusted-pr'})),false);
 assert.equal(shouldRetry(run({conclusion:'success'})),false);
 assert.equal(shouldRetry(run(),true),false);
});
test('stable incident key prevents duplicate reports',()=>{
 assert.equal(runIncidentKey(run()),'run:123');
});
test('Sao Paulo local timestamps are calendar correct',()=>{
 assert.deepEqual(saoPauloParts('2026-11-26T12:30:00Z'),
   {date:'2026-11-26',hour:9,minute:30});
});
test('missing schedule detection respects grace and actual trigger',()=>{
 const noRuns=[];
 assert.deepEqual(missedSchedules(noRuns,'2026-11-26T10:00:00Z').map(x=>x.type),['02','04']);
 assert.deepEqual(missedSchedules(noRuns,'2026-11-26T08:10:00Z').map(x=>x.type),['02']);
 const got=[
  {name:'DrivMatch - Autopiloto diario de canais',head_branch:'main',created_at:'2026-11-26T05:06:00Z'},
  {name:'Stream Now independent 04h and 06h channel audits',head_branch:'main',created_at:'2026-11-26T07:04:00Z'}
 ];
 assert.deepEqual(missedSchedules(got,'2026-11-26T08:30:00Z').map(x=>x.type),[]);
});

test('one-shot recovery only when daily is absent or when auditors can safely run',()=>{
 const now='2026-11-26T13:00:00Z';
 const complete=[{name:'DrivMatch - Autopiloto diario de canais',head_branch:'main',
   created_at:'2026-11-26T11:00:00Z',status:'completed',conclusion:'success'}];
 assert.equal(shouldRecoverMissing('02',complete,now),false);
 assert.equal(shouldRecoverMissing('04',complete,now),true);
 assert.equal(shouldRecoverMissing('06',complete,now),true);
 assert.equal(shouldRecoverMissing('02',[],now),true);
 assert.equal(shouldRecoverMissing('04',[],now),false);
 const active=[{...complete[0],status:'in_progress',conclusion:null}];
 assert.equal(shouldRecoverMissing('02',active,now),false);
});

test('restore a complete full-scan from its artifacts rather than repeat 8k probes',()=>{
 const audit=run();
 const jobs=[
  ...Array.from({length:24},(_,n)=>({name:'scan ('+n+')',conclusion:'success'})),
  {name:'finalize',conclusion:'failure'}
 ];
 const artifacts=[
  {name:'streamnow-full-prepare',expired:false},
  ...Array.from({length:24},(_,n)=>({name:'streamnow-full-scan-'+n,expired:false}))
 ];
 assert.equal(resumableFullAudit(audit,jobs,artifacts),true);
 assert.equal(resumableFullAudit(audit,jobs.slice(1),artifacts),false);
 assert.equal(resumableFullAudit(audit,jobs,artifacts.slice(1)),false);
 assert.equal(resumableFullAudit(audit,jobs,artifacts,true),false);
 assert.equal(resumableFullAudit(audit,jobs,artifacts.map((x,i)=>i===0?{...x,expired:true}:x)),false);
 assert.equal(resumableFullAudit(audit,jobs,artifacts),true);
 assert.equal(resumableFullAudit(run({run_attempt:2}),jobs,artifacts),true);
 assert.equal(resumableFullAudit(run({conclusion:'success'}),jobs,artifacts),false);
});

test('do not clear incidents on a green job without public checksum and complete health',()=>{
 const failed=run({created_at:'2026-11-26T12:44:30Z'});
 const success=run({id:456,status:'completed',conclusion:'success',created_at:'2026-11-26T13:32:00Z'});
 const health={schema:1,status:'COMPLETE_HLS',tested:8599};
 assert.equal(canCloseRecoveredAuditIncident(failed,success,health,true),true);
 assert.equal(canCloseRecoveredAuditIncident(failed,success,health,false),false);
 assert.equal(canCloseRecoveredAuditIncident(failed,success,{...health,status:'PARTIAL'},true),false);
 assert.equal(canCloseRecoveredAuditIncident(failed,success,{...health,tested:0},true),false);
 assert.equal(canCloseRecoveredAuditIncident(failed,{...success,created_at:'2026-11-26T12:00:00Z'},health,true),false);
 assert.equal(canCloseRecoveredAuditIncident(failed,{...success,head_branch:'dev'},health,true),false);
});

test('GitHub Contents API larger than 1MB uses Git blob SHA instead of empty content',()=>{
 const contents={sha:'a'.repeat(40),encoding:'none',content:''};
 assert.equal(githubContentsNeedsBlobFetch(contents),true);
 const source={encoding:'base64',content:Buffer.from('#EXTM3U\n#EXTINF:-1,Public\nhttps://example.com/live.m3u8\n').toString('base64')};
 assert.equal(githubContentsNeedsBlobFetch(source),false);
 const decoded=decodeCanonicalGitBlob(source);
 assert.ok(decoded.toString('utf8').startsWith('#EXTM3U'));
 assert.throws(()=>decodeCanonicalGitBlob(contents),/unavailable/);
 assert.throws(()=>decodeCanonicalGitBlob({encoding:'base64',content:'  '}),/empty/);
});


test("operational quiet hours are 22:00–08:00 in São Paulo",()=>{
 assert.equal(isQuietHours("2026-12-01T00:59:00Z"),false);
 assert.equal(isQuietHours("2026-12-01T01:00:00Z"),true);
 assert.equal(isQuietHours("2026-12-01T10:59:00Z"),true);
 assert.equal(isQuietHours("2026-12-01T11:00:00Z"),false);
});
test("only a confirmed stale permission failure requires immediate intervention",()=>{
 const now="2026-12-01T03:00:00Z";
 const report={health:{state:"degraded",last_verified_at:"2026-12-01T02:30:00Z",
   api_breaker:{reason:"keyInvalid"}}};
 assert.equal(youtubeNeedsIntervention(report,now),true);
 assert.equal(youtubeNeedsIntervention({...report,health:{...report.health,api_breaker:{reason:"quotaExceeded"}}},now),false);
 assert.equal(youtubeNeedsIntervention({...report,health:{...report.health,last_verified_at:"2026-12-01T02:55:00Z"}},now),false);
});
