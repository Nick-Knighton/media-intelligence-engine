import subprocess
from collections import Counter
from decimal import InvalidOperation
from pathlib import PureWindowsPath

from . import database, metadata, photos, safety
from .hashing import sha256

EXTENSIONS = set(".insv .mp4 .mov .mkv .avi .mts .m2ts .mxf .webm .mpg .mpeg .wmv .m4v".split())


def signature(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def inspect(db, path, exe, version, verify, previews=None):
    with safety.open_media(path) as handle:
        before = path.stat()
        key = str(before.st_dev), str(path.relative_to(path.anchor))
        old = db.execute("""
            SELECT l.*,a.size_bytes,a.sha256 FROM file_locations l JOIN media_assets a
            ON a.id=l.asset_id WHERE volume_id=? AND relative_path=?""", key).fetchone()
        cached = old and old["status"] == "available" and not verify and old["file_id"] == str(before.st_ino) and (
            old["size_bytes"], old["modified_ns"]) == (before.st_size, before.st_mtime_ns)
        # A rename on the same NTFS volume preserves the file reference.
        moved = []
        if not cached and not verify and before.st_ino and before.st_dev:
            moved = db.execute("""
                SELECT a.sha256 FROM file_locations l JOIN media_assets a ON a.id=l.asset_id
                WHERE l.volume_id=? AND l.file_id=? AND l.modified_ns=? AND a.size_bytes=?
                AND l.status='available' GROUP BY a.sha256""",
                (key[0], str(before.st_ino), before.st_mtime_ns, before.st_size)).fetchall()
        if cached:
            digest = old["sha256"]
        elif len(moved) == 1:
            digest = moved[0]["sha256"]
        else:
            digest = sha256(handle)
        known = db.execute("SELECT id FROM media_assets WHERE sha256=?", (digest,)).fetchone()
        data = None
        if not known:
            if path.suffix.lower() in photos.EXTENSIONS:
                reader = photos.arw if path.suffix.lower() == ".arw" else photos.inspect
                version, data = reader(handle)
            else:
                data = metadata.probe(exe, path)
        if previews and not known:
            from .thumbnails import extract
            try:
                target = previews / (digest + ".jpg")
                if not target.exists():
                    if path.suffix.lower() in photos.EXTENSIONS:
                        jpeg = reader(handle, preview=True)
                    else:
                        stream = next(s for s in data["streams"] if s.get("codec_type") == "video"
                                      and not s.get("disposition", {}).get("attached_pic"))
                        jpeg = extract(exe.with_name("ffmpeg.exe"), path, stream["index"],
                                       data["format"]["duration_us"])
                    with target.open("xb") as output:
                        output.write(jpeg)
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                print("Preview failed", path, exc)
        if signature(before) != signature(path.stat()):
            return "changed_during_scan", None, None
        asset = known[0] if known else database.insert_asset(db, digest, before.st_size, version, data)
        location = database.register(db, key, path, asset, before)
        if old:
            result = "unchanged" if old["sha256"] == digest else "changed"
        else:
            result = "duplicate" if known else "indexed"
        return result, location, asset


def mark_unseen(db, root, run):
    # Only a complete enumeration can establish absence inside this exact scope.
    volume = str(root.stat().st_dev)
    candidates = db.execute("""
        SELECT id,absolute_path FROM file_locations WHERE volume_id=? AND status='available'
        AND id NOT IN (SELECT location_id FROM scan_results
                       WHERE scan_id=? AND location_id IS NOT NULL)""", (volume, run)).fetchall()
    db.executemany("UPDATE file_locations SET status='not_seen' WHERE id=?",
                   [(r["id"],) for r in candidates if PureWindowsPath(r["absolute_path"]).is_relative_to(root)])


def scan(db, root, exe, verify=False, previews=None):
    safety.require_readonly(root)
    version = metadata.execute(exe, "-version").splitlines()[0]
    with db:
        run = db.execute("INSERT INTO scan_runs(source_root,scan_mode,status) VALUES(?,?,'running')",
                         (str(root), "verify" if verify else "standard")).lastrowid
    counts = Counter()

    def record(path, result, location=None, asset=None, error=None):
        with db:
            db.execute("""INSERT INTO scan_results(scan_id,observed_path,result,location_id,
                       asset_id,error_message) VALUES(?,?,?,?,?,?)""",
                       (run, str(path), result, location, asset, error))
        counts[result] += 1
        from .jobs import checkpoint
        checkpoint(sum(counts.values()), 0)

    pending = [root]
    status = "failed"
    try:
        while pending:
            directory = pending.pop()
            try:
                safety.require_readonly(directory)
                entries = sorted(directory.iterdir())
            except OSError as exc:
                record(directory, "inaccessible", error=str(exc))
                continue
            for path in entries:
                try:
                    if safety.linked(path):
                        record(path, "skipped_link")
                    elif path.is_dir():
                        pending.append(path)
                    elif path.suffix.lower() not in EXTENSIONS | photos.EXTENSIONS or not path.is_file():
                        record(path, "unsupported")
                    else:
                        safety.require_readonly(path)
                        with db:
                            record(path, *inspect(db, path, exe, version, verify, previews))
                except PermissionError as exc:
                    record(path, "permission_denied", error=str(exc))
                except (OSError, ValueError, KeyError, InvalidOperation, subprocess.TimeoutExpired) as exc:
                    record(path, "probe_failed", error=str(exc))
        status = "partial" if counts.keys() - {"indexed", "unchanged", "duplicate", "changed",
                                               "unsupported", "skipped_link"} else "complete"
        if status == "complete" and not counts["skipped_link"]:
            with db:
                mark_unseen(db, root, run)
        return status, dict(counts)
    finally:
        with db:
            db.execute("UPDATE scan_runs SET completed_at=CURRENT_TIMESTAMP,status=? WHERE id=?",
                       (status, run))
