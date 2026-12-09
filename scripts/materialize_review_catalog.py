"""Lossless review catalog. Candidate group metadata never changes channel IDs or URLs."""
import json,sys,hashlib
from pathlib import Path
from collections import Counter
from catalog_identity_review import review
def materialize(rows):
    candidates=review(rows)
    membership={}
    for g in candidates["groups"]:
        gid="candidate:"+hashlib.sha256((g["country"]+"|"+g["normalized_name"]).encode()).hexdigest()[:24]
        for r in g["signals"]:membership[r["id"]]=gid
    output=[{"channel_id":r["id"],"identity_status":"REVIEW_REQUIRED" if r["id"] in membership else "UNRESOLVED","candidate_group":membership.get(r["id"]),"signals":[dict(r)]} for r in rows]
    flattened=[r for c in output for r in c["signals"]]
    assert Counter(r["id"] for r in flattened)==Counter(r["id"] for r in rows)
    assert flattened==rows
    return {"schema":1,"status":"LOSSLESS_REVIEW_ONLY","production_changed":False,"approved_merges":0,"input_signals":len(rows),"output_signals":len(flattened),"output_channels":len(output),"candidate_groups":candidates["candidate_groups"],"channels":output,"candidate_review":candidates}
if __name__=="__main__":
    source=Path(sys.argv[1]);r=materialize(json.loads(source.read_text())["entries"])
    r["source_sha256"]=hashlib.sha256(source.read_bytes()).hexdigest()
    Path("lossless-review-catalog.json").write_text(json.dumps(r,ensure_ascii=False,indent=2))
    print({k:v for k,v in r.items() if k not in ("channels","candidate_review")})
