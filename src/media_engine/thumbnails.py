"""Generate a single cached JPEG per asset under an approved source root."""
import os
import subprocess
from collections import Counter
from pathlib import Path

from . import library, photos, safety
from .hashing import sha256


def extract(exe, path, index, duration):
    offset = min(5, (duration or 0) / 4000000)
    for second in dict.fromkeys([offset, 0]):
        args = [str(exe), "-nostdin", "-v", "error", "-protocol_whitelist", "file",
                "-format_whitelist", "mov,matroska,webm,avi,mpegts,mxf,mpeg,asf",
                "-ss", str(second), "-i", str(path), "-map", f"0:{int(index)}",
                "-frames:v", "1", "-vf", "scale=640:480:force_original_aspect_ratio=decrease",
                "-q:v", "3", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"]
        proc = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                              env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","WINDIR")})
        if not proc.returncode and proc.stdout.startswith(b"\xff\xd8") and proc.stdout.endswith(b"\xff\xd9"):
            return proc.stdout
    raise ValueError(proc.stderr.decode(errors="replace")[:300] or "No frame")


def movie(exe, path, index):
    args = [str(exe), "-nostdin", "-v", "error", "-protocol_whitelist", "file",
            "-format_whitelist", "mov,matroska,webm,avi,mpegts,mxf,mpeg,asf",
            "-i", str(path), "-map", f"0:{int(index)}", "-t", "30", "-an",
            "-vf", "fps=24,scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "24", "-maxrate", "4M", "-bufsize", "8M", "-map_metadata", "-1",
            "-movflags", "frag_keyframe+empty_moov", "-f", "mp4", "pipe:1"]
    proc = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=300,
                          env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","WINDIR")})
    if proc.returncode or proc.stdout[4:8] != b"ftyp":
        raise ValueError("Preview failed")
    return proc.stdout


def generate(root, work, exe, movies=False):
    root, work = safety.validate(root, work)
    exe = safety.local(exe)
    if exe.name.lower() != "ffmpeg.exe" or exe.is_relative_to(root):
        raise ValueError("Expected external ffmpeg.exe")
    folder = work / "thumbnails"
    folder.mkdir(exist_ok=True)
    folder = safety.local(folder)
    counts = Counter()
    items = library.snapshot(work)[0]
    if movies:
        items = [a for a in items if a["kind"]=="Video"]
    for index,item in enumerate(items):
        from .jobs import checkpoint
        checkpoint(index, len(items))
        paths = [Path(l["absolute_path"]) for l in item["locations"]]
        paths = [p for p in paths if p.is_relative_to(root)]
        if not paths:
            continue
        digest = item["sha256"]
        if (library.movie if movies else library.thumbnail)(work, digest):
            counts["cached"] += 1
            continue
        for path in paths:
            try:
                path = safety.local(path)
                if not path.is_relative_to(root):
                    raise ValueError("Outside root")
                safety.require_readonly(path)
                with safety.open_media(path) as handle:
                    if sha256(handle) != digest:
                        raise ValueError("Content changed. Rescan first.")
                    if movies:
                        data = movie(exe, path, item["video"]["stream_index"])
                    elif item["kind"] == "Photo":
                        data = (photos.arw if path.suffix.lower() == ".arw" else photos.inspect)(handle, preview=True)
                    else:
                        data = extract(exe, path, item["video"]["stream_index"], item["duration_us"])
                with (folder / (digest + (".mp4" if movies else ".jpg"))).open("xb") as output:
                    output.write(data)
                counts["created"] += 1
                break
            except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
                print(path, exc)
        else:
            counts["failed"] += 1
    return counts
