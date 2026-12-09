import json,sys
from pathlib import Path
from daily_channel_autopilot import parse_playlist, geographically_balanced
rows=parse_playlist(Path("site/daily-autopilot.m3u8").read_text(),("historical-curated","","","",True))
approved={r["id"] for r in json.loads(Path(sys.argv[1]).read_text())["results"] if r["status"]=="DECODED_AV" and r["video"]["decoded"] is True and r["audio"]["decoded"] is True}
matched={r["id"]:r for r in rows if r["id"] in approved}
if set(matched)!=approved: raise SystemExit("Evidence ID mismatch")
selected=geographically_balanced(list(matched.values()),24)
Path("browser-av-input.json").write_text(json.dumps([{"id":r["id"],"country":r["country"],"url":r["url"]} for r in selected]))
print({"matched":len(matched),"selected":len(selected)})
