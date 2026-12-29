"""Extract chronological visual evidence under the restricted scan identity."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
from threading import Timer

import cv2
import numpy as np

from . import library, metadata, safety
from .hashing import sha256

WIDTH, HEIGHT = 768, 432
STEP = 500000
REVISION = 1


def select(scores, duration):
    seconds = duration / 1e6
    count = 2 if seconds < 5 else 3 if seconds <= 30 else 5 if seconds <= 60 else 8
    last = len(scores)-1
    picks = {round(last * t): "interval" for t in np.linspace(.15, .85, count)}
    # Sample unusually large visual changes, not absolute camera speed.
    threshold = max(8.0, 1.8 * float(np.median(scores)))
    for n in sorted(range(1, len(scores)), key=scores.__getitem__, reverse=True):
        if scores[n] < threshold or len(picks) >= count+2:
            break
        if all(abs(n-other) >= 2 for other in picks):
            picks[n] = "motion"
    return sorted(picks.items())


def extract(exe, path, item):
    duration = item["duration_us"]
    if not duration or duration <= 0:
        raise ValueError("Missing clip duration")
    # Bound the number of buffered JPEGs on long videos.
    step = max(STEP, (duration+239)//240)
    rate = f"1000000/{step}"
    filters = (f"setpts=PTS-STARTPTS,fps={rate}:round=up,"
               f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease:flags=fast_bilinear,"
               f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,format=bgr24")
    args = [str(exe), "-nostdin", "-xerror", "-v", "error", "-protocol_whitelist", "file",
            "-format_whitelist", "mov,matroska,webm,avi,mpegts,mxf,mpeg,asf", "-i", str(path),
            "-map", f"0:{int(item['video']['stream_index'])}", "-an", "-sn", "-dn",
            "-vf", filters, "-f", "rawvideo", "pipe:1"]
    previous = None
    images, scores = [], []
    with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","WINDIR")}) as p:
        timer = Timer(max(180, duration/250000), p.kill)
        timer.start()
        try:
            while raw := p.stdout.read(WIDTH*HEIGHT*3):
                frame = np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH, 3)
                gray = cv2.cvtColor(cv2.resize(frame, (96,54), interpolation=cv2.INTER_AREA),
                                    cv2.COLOR_BGR2GRAY)
                scores.append(0.0 if previous is None else float(cv2.absdiff(previous,gray).mean()))
                previous = gray
                ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                if not ok or len(images) >= 250:
                    raise ValueError("Invalid sample sequence")
                images.append(jpeg.tobytes())
            if p.wait() or not images:
                raise ValueError("No complete frame sequence")
        finally:
            timer.cancel()
            if p.poll() is None:
                p.kill()
    return [(n*step, reason, scores[n], images[n]) for n, reason in select(scores, duration)]


def run(db, root, work, exe, metrics=False):
    root, work = safety.validate(root, work)
    exe = safety.local(exe)
    if exe.name.lower() != "ffmpeg.exe" or exe.is_relative_to(root):
        raise ValueError("Expected external FFmpeg")
    profile = json.dumps(dict(revision=REVISION, width=WIDTH, height=HEIGHT, step_us=STEP,
                              ffmpeg=metadata.execute(exe,"-version").splitlines()[0],
                              opencv=cv2.__version__), sort_keys=True)
    if metrics:
        from . import quality
        profile = json.dumps(dict(revision=quality.REVISION,hz=quality.HZ,opencv=cv2.__version__,
                                  ffmpeg=json.loads(profile)["ffmpeg"]),sort_keys=True)
        db.execute("""CREATE TABLE IF NOT EXISTS quality_runs(
            id INTEGER PRIMARY KEY,asset_id INTEGER REFERENCES media_assets(id),
            profile TEXT,data TEXT,UNIQUE(asset_id,profile))""")
    counts = Counter()
    items = library.snapshot(work)[0]
    items = [a for a in items if a["kind"]=="Video"]
    for index,item in enumerate(items):
        from .jobs import checkpoint
        checkpoint(index, len(items))
        paths = [Path(loc["absolute_path"]) for loc in item["locations"]]
        paths = [p for p in paths if p.is_relative_to(root)]
        if not paths:
            continue
        table = "quality_runs" if metrics else "sample_sets"
        if db.execute(f"SELECT id FROM {table} WHERE asset_id=? AND profile=?",
                      (item["id"],profile)).fetchone():
            counts["cached"] += 1
            continue
        for path in paths:
            try:
                path = safety.local(path)
                if not path.is_relative_to(root):
                    raise ValueError("Outside selected folder")
                safety.require_readonly(path)
                with safety.open_media(path) as handle:
                    if sha256(handle) != item["sha256"]:
                        raise ValueError("Source changed since indexing")
                    if metrics:
                        measurements = quality.extract(exe,path,item)
                        with db:
                            db.execute("INSERT INTO quality_runs(asset_id,profile,data) VALUES(?,?,?)",
                                       (item["id"],profile,json.dumps(measurements)))
                        counts["measured"] += 1
                        break
                    rows = extract(exe, path, item)
                with db:
                    sid = db.execute("INSERT INTO sample_sets(asset_id,profile) VALUES(?,?)",
                                     (item["id"],profile)).lastrowid
                    db.executemany("INSERT INTO samples VALUES(?,?,?,?,?)", [(sid,*r) for r in rows])
                counts["sampled"] += 1
                counts["frames"] += len(rows)
                break
            except (OSError, ValueError, cv2.error) as exc:
                print("Asset", item["id"], exc)
        else:
            counts["failed"] += 1
    return counts
