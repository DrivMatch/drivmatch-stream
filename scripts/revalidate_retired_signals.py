#!/usr/bin/env python3
"""Reconcile retired catalog entries by country and exact media URL; no publication."""
import argparse, json, concurrent.futures, datetime as dt
from pathlib import Path
from daily_channel_autopilot import parse_playlist, check_channel, published_channel_signatures

def reconcile(before,after):
    source=("historical-curated","","","",True)
    old={(r["country"],r["url"]):r for r in parse_playlist(before,source)}
    new={(r["country"],r["url"]):r for r in parse_playlist(after,source)}
    return {"removed_entries":len(published_channel_signatures(before)-published_channel_signatures(after)),
            "missing_signals":len(old.keys()-new.keys()),
            "retained_signals":len(old.keys()&new.keys()),
            "added_signals":len(new.keys()-old.keys())}, [old[k] for k in sorted(old.keys()-new.keys())]

def run(before,after,workers=32,probe=check_channel):
    counts,rows=reconcile(before,after)
    def verify(row):
        try:
            key,ok=probe(row)
            if key!=row["id"]: raise ValueError("probe identity mismatch")
            return {"id":key,"country":row["country"],"name":row["name"],"status":"SEGMENT_OK" if ok else "NOT_VERIFIED"}
        except Exception as exc:
            return {"id":row["id"],"country":row["country"],"name":row["name"],"status":"INCONCLUSIVE","reason":type(exc).__name__}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results=list(pool.map(verify,rows))
    return {**counts,"checked_at":dt.datetime.now(dt.timezone.utc).isoformat(),"tested":len(results),
            "recovered":sum(r["status"]=="SEGMENT_OK" for r in results),"results":results,
            "scope":"historical public candidate segment revalidation; no promotion or device certification"}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("before");p.add_argument("after");p.add_argument("--output",default="retired-signal-report.json")
    a=p.parse_args()
    report=run(Path(a.before).read_text(),Path(a.after).read_text())
    Path(a.output).write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print({k:v for k,v in report.items() if k!="results"})
