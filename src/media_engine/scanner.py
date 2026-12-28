import subprocess
from collections import Counter
from decimal import InvalidOperation

from . import database, metadata, photos, safety
from .hashing import sha256

EXTENSIONS = set(".mp4 .mov .mkv .avi .mts .m2ts .mxf .webm .mpg .mpeg .wmv .m4v".split())


def signature(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def inspect(db, path, exe, version, verify):
    with safety.open_media(path) as handle:
        before = path.stat()
        key = str(before.st_dev), str(path.relative_to(path.anchor))
        old = db.execute("""
            SELECT l.*,a.size_bytes,a.sha256 FROM file_locations l JOIN media_assets a
            ON a.id=l.asset_id WHERE volume_id=? AND relative_path=?""", key).fetchone()
        cached = old and not verify and old["file_id"] == str(before.st_ino) and (
            old["size_bytes"], old["modified_ns"]) == (before.st_size, before.st_mtime_ns)
        digest = old["sha256"] if cached else sha256(handle)
        known = db.execute("SELECT id FROM media_assets WHERE sha256=?", (digest,)).fetchone()
        data = None
        if not known:
            if path.suffix.lower() in photos.EXTENSIONS:
                version, data = photos.inspect(handle)
            else:
                data = metadata.probe(exe, path)
        if signature(before) != signature(path.stat()):
            return "changed_during_scan", None, None
        asset = known[0] if known else database.insert_asset(db, digest, before.st_size, version, data)
        location = database.register(db, key, path, asset, before)
        if old:
            result = "unchanged" if old["sha256"] == digest else "changed"
        else:
            result = "duplicate" if known else "indexed"
        return result, location, asset


def scan(db, root, exe, verify=False):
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
                            record(path, *inspect(db, path, exe, version, verify))
                except PermissionError as exc:
                    record(path, "permission_denied", error=str(exc))
                except (OSError, ValueError, KeyError, InvalidOperation, subprocess.TimeoutExpired) as exc:
                    record(path, "probe_failed", error=str(exc))
        status = "partial" if counts.keys() - {"indexed", "unchanged", "duplicate", "changed",
                                               "unsupported", "skipped_link"} else "complete"
        return status, dict(counts)
    finally:
        with db:
            db.execute("UPDATE scan_runs SET completed_at=CURRENT_TIMESTAMP,status=? WHERE id=?",
                       (status, run))
