#!/usr/bin/env python3
"""Decode actual media frames, separately from manifest health.
Local fixtures only in this decoder: network acquisition must be independently
authorized and sandboxed; never pass untrusted remote playlists to FFmpeg.
"""
import argparse
import json
import subprocess
from pathlib import Path

def decode(path, kind, timeout=20):
    if kind not in ("video", "audio"):
        raise ValueError("invalid media kind")
    p = Path(path).resolve(strict=True)
    if not p.is_file():
        raise ValueError("not a regular file")
    selector = "0:v:0" if kind == "video" else "0:a:0"
    fmt = {".ts": "mpegts", ".mp4": "mov"}.get(p.suffix.lower())
    if not fmt: raise ValueError("unsupported local container")
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-xerror",
           "-protocol_whitelist", "file,pipe", "-f", fmt, "-i", str(p),
           "-map", selector, "-t", "3", "-c:v" if kind == "video" else "-c:a",
           "rawvideo" if kind == "video" else "pcm_s16le",
           "-f", "framehash", "pipe:1"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
        frames = sum(1 for line in r.stdout.splitlines() if line and not line.startswith(b"#"))
        return {"decoded": r.returncode == 0 and frames > 0, "frames": frames,
                "exit_code": r.returncode}
    except subprocess.TimeoutExpired:
        return {"decoded": False, "frames": 0, "reason": "TIMEOUT"}

def verify(path):
    return {"video": decode(path, "video"), "audio": decode(path, "audio"),
            "scope": "LOCAL_SAMPLE_DECODE_ONLY_NOT_DEVICE_OR_LIVE_VERIFICATION"}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("sample")
    args = p.parse_args()
    print(json.dumps(verify(args.sample), indent=2))
