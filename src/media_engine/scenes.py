"""Local, frame-by-frame shot boundary detection. No source writes or exports."""
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
import subprocess
from threading import Thread, Timer

import cv2
import numpy as np
import scenedetect
from scenedetect.detectors import AdaptiveDetector

from . import library, metadata, safety
from .hashing import sha256

WIDTH, HEIGHT = 320, 180
MIN_US = 500_000
TIMING = re.compile(rb"\bn:\s*(\d+)\s+pts:\s*(-?\d+).*?\bduration:\s*(-?\d+)")


def profile(exe):
    return json.dumps(dict(algorithm="AdaptiveDetector", revision=1, threshold=3.0,
                           min_content=15.0, window=2, minimum_us=MIN_US,
                           width=WIDTH, height=HEIGHT, scenedetect=scenedetect.__version__,
                           opencv=cv2.__version__, ffmpeg=metadata.execute(exe, "-version").splitlines()[0]),
                      sort_keys=True)


def segments(timing, candidates, fallback_us):
    """Use presentation times instead of assuming the average frame rate."""
    if not timing or timing[0][0] != 0 or any(x[0] >= y[0] for x,y in zip(timing, timing[1:])):
        raise ValueError("Invalid video timestamps")
    last, duration = timing[-1]
    end = last + duration if duration > 0 else fallback_us
    if not end or end <= last:
        raise ValueError("Unknown end of stream")
    starts = [0]
    for n in candidates:
        if timing[n][0] - timing[starts[-1]][0] >= MIN_US and end - timing[n][0] >= MIN_US:
            starts.append(n)
    return [(n, timing[n][0], timing[starts[i+1]][0] if i+1 < len(starts) else end,
             candidates[n]) for i,n in enumerate(starts)]


def detect(exe, path, stream, duration_us):
    detector = AdaptiveDetector(adaptive_threshold=3.0, min_scene_len=1,
                                window_width=2, min_content_val=15.0)
    filters = (f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease:flags=fast_bilinear,"
               f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,format=bgr24,"
               "setpts=PTS-STARTPTS,settb=1/1000000,showinfo=checksum=0")
    args = [str(exe), "-nostdin", "-hide_banner", "-nostats", "-xerror", "-loglevel", "info",
            "-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm,avi,mpegts,mxf,mpeg,asf",
            "-threads", "6", "-i", str(path), "-map", f"0:{int(stream)}", "-an", "-sn", "-dn",
            "-filter_threads", "2", "-vf", filters, "-fps_mode", "passthrough",
            "-threads", "1", "-f", "rawvideo", "pipe:1"]
    timing, candidates, errors = [], {}, deque(maxlen=5)
    frames = deque(maxlen=3)
    count = 0
    env = {k:v for k,v in os.environ.items() if k in ("SYSTEMROOT", "WINDIR")}
    with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env=env) as proc:
        def read_times():
            for line in proc.stderr:
                if b"showinfo" not in line:
                    errors.append(line[:300])
                    continue
                match = TIMING.search(line)
                if match and int(match[1]) == len(timing):
                    timing.append((int(match[2]), int(match[3])))

        reader = Thread(target=read_times, daemon=True)
        timeout = Timer(max(180, (duration_us or 120_000_000) / 250000), proc.kill)
        reader.start()
        timeout.start()
        try:
            while raw := proc.stdout.read(WIDTH * HEIGHT * 3):
                frame = np.frombuffer(raw, np.uint8).reshape(HEIGHT, WIDTH, 3)
                frames.append(frame)
                cuts = detector.process_frame(count, frame)
                # AdaptiveDetector reports a cut two frames after its target.
                # Retain the actual first frame, not the one that confirmed it.
                for n in ([0] if count == 0 else cuts):
                    ok, jpeg = cv2.imencode(".jpg", frames[n - count - 1], [cv2.IMWRITE_JPEG_QUALITY, 85])
                    if not ok:
                        raise ValueError("Preview encoding failed")
                    candidates[n] = jpeg.tobytes()
                count += 1
            code = proc.wait()
        finally:
            timeout.cancel()
            if proc.poll() is None:
                proc.kill()
            reader.join()
    if code or len(timing) != count or not count:
        msg = b"".join(errors).decode(errors="replace")
        raise ValueError(f"Decode failed ({code}, {len(timing)}/{count} timestamps): {msg}")
    return count, segments(timing, candidates, duration_us)


def analyze(root, exe, item):
    failures = []
    for loc in item["locations"]:
        path = Path(loc["absolute_path"])
        if not path.is_relative_to(root):
            continue
        try:
            path = safety.local(path)
            if not path.is_relative_to(root):
                raise ValueError("Outside selected root")
            safety.require_readonly(path)
            with safety.open_media(path) as handle:
                if sha256(handle) != item["sha256"]:
                    raise ValueError("Changed content. Rescan before detection.")
                return detect(exe, path, item["video"]["stream_index"], item["duration_us"])
        except (OSError, ValueError, cv2.error) as exc:
            failures.append(str(exc))
    raise ValueError(" | ".join(failures)[:1000])


def run(db, root, work, exe, force=False, workers=1):
    root, work = safety.validate(root, work)
    exe = safety.local(exe)
    if exe.name.lower() != "ffmpeg.exe" or exe.is_relative_to(root):
        raise ValueError("Expected trusted external FFmpeg")
    settings = profile(exe)
    stats = Counter()
    pending = []
    for item in library.snapshot(work)[0]:
        if item["kind"] != "Video" or not any(Path(l["absolute_path"]).is_relative_to(root)
                                               for l in item["locations"]):
            continue
        latest = item.get("detection", {})
        if not force and latest.get("status") == "complete" and latest.get("profile") == settings:
            stats["cached"] += 1
        else:
            pending.append(item)
    print(f"{len(pending)} videos pending, {stats['cached']} cached", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(analyze, root, exe, item):item for item in pending}
        for job in as_completed(jobs):
            item = jobs[job]
            try:
                frames, rows = job.result()
            except (ValueError, OSError, cv2.error) as exc:
                stats["failed"] += 1
                with db:
                    db.execute("""INSERT INTO scene_runs(asset_id,profile,status,error_message)
                                  VALUES(?,?,'failed',?)""", (item["id"], settings, str(exc)))
                print("Scene detection failed", item["id"], exc, flush=True)
                continue
            with db:
                run_id = db.execute("""INSERT INTO scene_runs(asset_id,profile,status,frame_count)
                                       VALUES(?,?,'complete',?)""", (item["id"],settings,frames)).lastrowid
                db.executemany("""INSERT INTO scenes(run_id,start_frame,start_us,end_us,preview)
                                  VALUES(?,?,?,?,?)""", [(run_id,*row) for row in rows])
            stats["analyzed"] += 1
            stats["scenes"] += len(rows)
            done = stats["analyzed"] + stats.get("failed", 0)
            print(f"{done}/{len(jobs)} - asset {item['id']} - {len(rows)} shots", flush=True)
    return stats
