import json
from pathlib import Path
from daily_channel_autopilot import parse_playlist
ids={"667921b4211facb7fd003486","6c990b8bed862ba477b3c25f","fd3604ea038a01402a105039","0242bec931ec6c13f70843bf"}
rows=parse_playlist(Path("site/daily-autopilot.m3u8").read_text(),("historical-curated","","","",True))
matched={r["id"]:r for r in rows if r["id"] in ids}
if set(matched)!=ids: raise SystemExit("Exact retry identity mismatch")
Path("browser-av-input.json").write_text(json.dumps([{"id":k,"country":matched[k]["country"],"url":matched[k]["url"]} for k in sorted(ids)]))
print("Exact failed-signal retry selection: 4/4")
