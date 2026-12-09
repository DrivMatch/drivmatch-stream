"""Build read-only LAB inventory from immutable review artifact; no account records."""
import json,re,sys
from pathlib import Path
from collections import Counter
from urllib.parse import urlsplit
data=json.loads(Path(sys.argv[1]).read_text())
assert data["status"]=="LOSSLESS_REVIEW_ONLY" and data["production_changed"] is False
rows=[];counts=Counter();excluded=Counter()
for channel in data["channels"]:
    for s in channel["signals"]:
        url=s["url"];name=s["name"];code=s["country"]
        if code=="GB":code="UK"
        if not re.fullmatch(r"[A-Z]{2}|OTHER",code):code="OTHER"
        if not isinstance(url,str) or not url.startswith("https://") or any(c in url for c in "\r\n") or not re.search(r"\.(m3u8|mp4)(?:[?#]|$)",url,re.I):
            excluded["unsupported_url"]+=1;continue
        if urlsplit(url).username or urlsplit(url).password:
            excluded["credentials_in_url"]+=1;continue
        # Existing curated/recovery evidence, not a new rights certification.
        name=name.replace("\r"," ").replace("\n"," ").replace(","," — ").replace('"',"'")
        if not name.strip():excluded["empty_name"]+=1;continue
        rows.append({"id":s["id"],"name":name,"country":code,"url":url,"extinf":f'#EXTINF:-1 tvg-id="{s["id"]}" dm-country="{code}" group-title="General",{name}'})
        counts[code]+=1
assert len(rows)+sum(excluded.values())==data["input_signals"]==5127
assert len({r["id"] for r in rows})==len(rows)
Path("ui-dist/lab-catalog.json").write_text(json.dumps({"rows":rows,"countries":[{"code":c,"count":n} for c,n in sorted(counts.items())]},ensure_ascii=False))
print({"input":5127,"lab_signals":len(rows),"countries":len(counts),"excluded":dict(excluded)})
