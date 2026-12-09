#!/usr/bin/env python3
"""Consolidate evidence without overwriting production or promoting research URLs."""
import argparse, json, hashlib
from pathlib import Path
from daily_channel_autopilot import parse_playlist

def index(text, source):
    return {r["id"]:r for r in parse_playlist(text,(source,"","","",True))}

def group_broadcasters(entries, identities):
    """Only explicit reviewed mappings may merge different media URLs."""
    groups={}
    for row in entries:
        identity=identities.get(row["id"])
        if identity:
            if identity["country"]!=row["country"] or not identity.get("evidence"):
                raise ValueError("invalid broadcaster identity binding")
            key="verified:"+row["country"]+":"+identity["broadcaster_id"]
        else:
            key="unresolved:"+row["id"]
        group=groups.setdefault(key,{"channel_id":key,"country":row["country"],
            "name":identity["name"] if identity else row["name"],
            "identity_status":"REVIEWED" if identity else "UNRESOLVED",
            "signals":[]})
        group["signals"].append(row)
    return list(groups.values())

def consolidate(old, new, recovery, av, directories, identities=None):
    historical=index(old,"historical-curated")
    current=index(new,"existing-curated")
    expected=set(historical)-set(current)
    # Recovery IDs are name-based; metadata changes can affect IDs. Match only
    # exact historical IDs, never guess broadcaster identity from display name.
    recovered={r["id"] for r in recovery["results"] if r["status"]=="SEGMENT_OK"}
    if not recovered <= set(historical): raise ValueError("unknown recovery identity")
    av_rows=av["results"]
    if len({r["id"] for r in av_rows})!=len(av_rows): raise ValueError("duplicate AV evidence")
    if not {r["id"] for r in av_rows} <= set(historical): raise ValueError("unknown AV identity")
    av_ok={r["id"] for r in av_rows if r["status"]=="DECODED_AV" and r["video"]["decoded"] is True and r["audio"]["decoded"] is True}
    entries={}
    for key,row in current.items():
        entries[key]={"id":key,"name":row["name"],"country":row["country"],"url":row["url"],"segment_evidence":"AUTOPILOT"}
    for key in recovered:
        row=historical[key]
        entries.setdefault(key,{"id":key,"name":row["name"],"country":row["country"],"url":row["url"],"segment_evidence":"RECOVERY"})
    for key in av_ok:
        row=historical[key]
        entries.setdefault(key,{"id":key,"name":row["name"],"country":row["country"],"url":row["url"],"segment_evidence":"AV_SAMPLE_ONLY"})
    by_url={}
    for key,row in entries.items():
        row["av_sample_verified"]=key in av_ok
        signature=(row["country"],row["url"])
        if signature not in by_url or row["av_sample_verified"]: by_url[signature]=row
    groups=group_broadcasters(list(by_url.values()),identities or {})
    research=[{"directory":d["id"],"reference":r} for d in directories.get("directory_research_pages",[]) for r in d.get("references",[])]
    return {"schema":1,"status":"REVIEW_ONLY","production_changed":False,
            "historical_signals":len(historical),"isolated_signals":len(current),
            "recovery_approved":len(recovered),"av_sample_approved":len(av_ok),
            "consolidated_signals":len(by_url),"consolidated_av_verified":sum(r["av_sample_verified"] for r in by_url.values()),"directory_references":len(research),
            "entries":list(by_url.values()),"broadcaster_groups":groups,"unresolved_identity_groups":sum(g["identity_status"]=="UNRESOLVED" for g in groups),"research":research,
            "limitations":["URL identity is not broadcaster identity","No rights or device certification","No automatic publication"]}

def main():
    p=argparse.ArgumentParser()
    for name in ("old","new","recovery","av","directories"): p.add_argument(name)
    p.add_argument("--output",default="consolidated-review.json")
    a=p.parse_args()
    paths=[Path(getattr(a,n)) for n in ("old","new","recovery","av","directories")]
    report=consolidate(paths[0].read_text(),paths[1].read_text(),*[json.loads(x.read_text()) for x in paths[2:]])
    report["input_sha256"]={str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in paths}
    Path(a.output).write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print({k:v for k,v in report.items() if k not in ("entries","research","broadcaster_groups")})
if __name__=="__main__": main()
