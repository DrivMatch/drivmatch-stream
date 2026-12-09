#!/usr/bin/env python3
"""Bounded, read-only remote AV sample validation; no automatic publication."""
import argparse
import concurrent.futures
import datetime as dt
import json
import http.client
import re
import tempfile
import time
import urllib.parse
from pathlib import Path
from daily_channel_autopilot import fetch_bytes, safe_url, parse_playlist, geographically_balanced
from audiovisual_verify import verify

ROOT=Path(__file__).resolve().parents[1]
def sample(url, getter=fetch_bytes, guard=safe_url, offset=0):
    deadline=time.monotonic()+45
    current=url
    for _ in range(3):
        if not guard(current): raise ValueError("unsafe URL")
        raw=getter(current,192000,deadline=deadline).decode("utf-8","replace")
        if not raw.lstrip().startswith("#EXTM3U"): raise ValueError("not a manifest")
        if any(tag in raw for tag in ("#EXT-X-KEY:", "#EXT-X-SESSION-KEY:", "#EXT-X-BYTERANGE:", "#EXT-X-ENDLIST")):
            raise ValueError("unsupported, protected or nonlive sample")
        rows=[line.strip() for line in raw.splitlines() if line.strip() and not line.startswith("#")]
        if not rows: raise ValueError("empty manifest")
        if "#EXT-X-STREAM-INF:" in raw:
            current=urllib.parse.urljoin(current,rows[min(offset,len(rows)-1)])
            continue
        if "#EXTINF:" not in raw: raise ValueError("no media segment")
        target=urllib.parse.urljoin(current,rows[max(0,len(rows)-1-offset)])
        if not guard(target): raise ValueError("unsafe segment")
        data=getter(target,8_000_000,deadline=deadline,segment=True)
        if "#EXT-X-MAP:" in raw:
            maps=[re.fullmatch(r'#EXT-X-MAP:URI="([^"]+)"',line.strip()) for line in raw.splitlines() if line.startswith("#EXT-X-MAP:")]
            if len(maps)!=1 or not maps[0]: raise ValueError("unsupported init map")
            init_url=urllib.parse.urljoin(current,maps[0].group(1))
            if not guard(init_url): raise ValueError("unsafe init map")
            init=getter(init_url,1_000_000,deadline=deadline,segment=True)
            if init[4:8]!=b"ftyp" or data[4:8] not in (b"styp",b"moof",b"sidx"):
                raise ValueError("invalid fragmented MP4")
            return init+data
        if len(data)<376 or data[0]!=0x47 or data[188]!=0x47: raise ValueError("not supported MPEGTS")
        return data
    raise ValueError("manifest depth exceeded")

def check(row, sampler=sample, decoder=verify):
    result={"id":row["id"],"name":row["name"],"country":row["country"]}
    attempts=[]
    for offset in range(3):
        try:
            with tempfile.TemporaryDirectory() as d:
                data=sampler(row["url"],offset=offset)
                p=Path(d)/("sample.mp4" if data[4:8]==b"ftyp" else "sample.ts")
                p.write_bytes(data)
                evidence=decoder(p)
            ok=evidence["video"]["decoded"] and evidence["audio"]["decoded"]
            attempts.append({"offset":offset, "status":"DECODED_AV" if ok else "PARTIAL_OR_UNVERIFIED",**evidence})
            if ok: break
        except (OSError,ValueError,TimeoutError,http.client.HTTPException) as e:
            attempts.append({"offset":offset,"status":"INCONCLUSIVE","reason":type(e).__name__})
    best=next((a for a in attempts if a["status"]=="DECODED_AV"),None)
    if best is None: best=next((a for a in attempts if a["status"]=="PARTIAL_OR_UNVERIFIED"),attempts[-1])
    return {**result,**best,"attempts":attempts}

def run(limit,workers):
    rows=parse_playlist((ROOT/"site/daily-autopilot.m3u8").read_text(),("existing-curated","","","",True))
    unique={r["id"]:r for r in rows}
    selected=geographically_balanced(list(unique.values()),limit)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results=list(pool.map(check,selected))
    return {"schema":2,"checked_at":dt.datetime.now(dt.timezone.utc).isoformat(),"catalog_candidates":len(unique),
            "tested":len(results),"decoded_av":sum(r["status"]=="DECODED_AV" for r in results),
            "scope":"remote sample decode only; not live continuity, rights or device certification","results":results}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--limit",type=int,default=120)
    p.add_argument("--workers",type=int,default=8)
    p.add_argument("--output",default="remote-av-report.json")
    a=p.parse_args()
    if not 1<=a.limit<=1200 or not 1<=a.workers<=16: p.error("out of bounds")
    report=run(a.limit,a.workers)
    Path(a.output).write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print({k:v for k,v in report.items() if k!="results"})
