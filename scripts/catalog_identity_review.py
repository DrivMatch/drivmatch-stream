"""Group candidate aliases across the entire consolidated review inventory.
Never grants identity or retransmission rights, never writes the production catalog.
"""
import json,re,unicodedata,sys
from collections import defaultdict
from pathlib import Path
def normalize(name):
    # Strip only explicit resolution suffixes and known source badges.
    name=re.sub(r"[ⓈⒼⓎ]","",name)
    name=re.sub(r"\s*\((?:\d{3,4}p|HD|SD|FHD|UHD|4K)\)\s*$","",name,flags=re.I)
    name=re.sub(r"\s+(?:HD|SD|FHD|UHD|4K|\d{3,4}p)\s*$","",name,flags=re.I)
    return " ".join(unicodedata.normalize("NFKC",name).casefold().split())
def review(rows):
    groups=defaultdict(list);seen=set()
    for r in rows:
        if r["id"] in seen: raise ValueError("duplicate evidence ID")
        seen.add(r["id"])
        key=normalize(r["name"])
        groups[(r["country"],key or r["id"])].append(r)
    candidates=[]
    for (country,name),items in sorted(groups.items()):
        if len(items)<2:continue
        candidates.append({"country":country,"normalized_name":name,"status":"REVIEW_REQUIRED","approved":False,"signals":[{"id":r["id"],"name":r["name"],"av_sample_verified":r.get("av_sample_verified",False)} for r in items]})
    return {"status":"REVIEW_ONLY","input_signals":len(rows),"candidate_groups":len(candidates),"candidate_signals":sum(len(x["signals"]) for x in candidates),"potential_duplicate_rows":sum(len(x["signals"])-1 for x in candidates),"approved_merges":0,"production_changed":False,"groups":candidates}
if __name__=="__main__":
    report=review(json.loads(Path(sys.argv[1]).read_text())["entries"])
    Path("catalog-identity-review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print({k:v for k,v in report.items() if k!="groups"})
