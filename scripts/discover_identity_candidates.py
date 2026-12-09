"""Read-only candidate discovery; never issue approved identity bindings."""
import argparse,json,re,unicodedata
from pathlib import Path
from urllib.parse import urlsplit
def normalize(name):
    name=unicodedata.normalize("NFKD",name.casefold())
    name="".join(c for c in name if not unicodedata.combining(c))
    name=re.sub(r"\(\d+p\)|\b(?:fhd|uhd|hd|sd|4k)\b"," ",name)
    return " ".join(re.findall(r"[a-z0-9]+",name))
def discover(catalog, directory):
    out=[]
    for official in directory["free"]:
        channel=official.get("embed",{}).get("channelId","")
        if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}",channel): continue
        candidate=official.get("identityCandidate",{})
        aliases={normalize(official["name"]),normalize(official.get("matchName",official["name"]))}
        aliases.discard("")
        for row in catalog["entries"]:
            if row["country"]!=official["code"]: continue
            exact=row["url"] in candidate.get("urls",[])
            if not exact and normalize(row["name"]) not in aliases: continue
            out.append({"signal_id":row["id"],"official_id":official["id"],"country":row["country"],"youtubeChannelId":channel,"url":row["url"],"level":candidate.get("level","CATALOG_CANDIDATE") if exact else "NAME_MATCH_ONLY","activation":"BLOCKED","reviewed":False,"basis":"registered exact URL" if exact else "normalized exact name within country","av_sample_verified":row.get("av_sample_verified",False)})
    return {"status":"RESEARCH_ONLY","candidate_count":len(out),"official_ids":len({r["official_id"] for r in out}),"approved_bindings":0,"candidates":out}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("catalog");p.add_argument("directory");p.add_argument("--output",default="identity-candidates.json");a=p.parse_args()
    report=discover(json.loads(Path(a.catalog).read_text()),json.loads(Path(a.directory).read_text()))
    Path(a.output).write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print({k:v for k,v in report.items() if k!="candidates"})
