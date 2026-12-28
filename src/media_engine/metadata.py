import json
import os
import subprocess
from decimal import Decimal


def execute(exe, *args):
    env = {k: v for k, v in os.environ.items() if k in ('SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP')}
    proc = subprocess.run([str(exe), *args], env=env, capture_output=True, timeout=45,
                          stdin=subprocess.DEVNULL, encoding="utf8", errors="replace")
    if proc.returncode:
        raise ValueError(proc.stderr[:500] or "FFprobe failed")
    return proc.stdout


def probe(exe, path):
    data = json.loads(execute(exe, "-v", "error", "-protocol_whitelist", "file",
                              "-format_whitelist", "mov,matroska,webm,avi,mpegts,mxf,mpeg,asf",
                              "-show_format", "-show_streams", "-of", "json", str(path)))
    if not any(s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
               for s in data.get("streams", [])):
        raise ValueError("No video stream")
    fmt = data["format"]
    fmt.pop("filename", None)
    duration = fmt.get("duration")
    fmt["duration_us"] = int(Decimal(duration) * 1000000) if duration else None
    return data
