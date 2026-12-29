"""Read the inventory without touching any recorded media paths."""
import json
import re
import sqlite3
import os
from contextlib import closing
from pathlib import Path

from media_engine import safety, labels


def workspace(index=None):
    from .management import folder
    return folder(index)


def _database(work):
    path = safety.local(work / "database" / "media.db")
    if path.stat().st_nlink != 1:
        raise ValueError("Linked database")
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def sample_list(work, sample_id):
    with closing(_database(work)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("""
            SELECT timestamp_us,reason,motion,jpeg FROM samples
            WHERE sample_id=? ORDER BY timestamp_us""", (sample_id,))]


def shot_list(work, run_id):
    with closing(_database(work)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("""
            SELECT start_frame,start_us,end_us,preview FROM scenes
            WHERE run_id=? ORDER BY start_frame""", (run_id,))]


def snapshot(work):
    with closing(_database(work)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        has_labels = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='label_overrides'").fetchone()
        corrections = {row["sha256"]: dict(row) for row in db.execute(
            "SELECT * FROM label_overrides")} if has_labels else {}
        assets = {}
        for row in db.execute("""
            SELECT a.id,a.sha256,a.size_bytes,a.duration_us,a.creation_time,a.format_name,
                   a.ffprobe_version,a.indexed_at,
                   json_extract(a.metadata_json,'$.format.tags') AS tags,l.absolute_path,l.folder_hint,l.last_seen_at,l.status,l.first_seen_at
            FROM file_locations l JOIN media_assets a ON a.id=l.asset_id
            ORDER BY l.last_seen_at DESC,l.id DESC"""):
            data = dict(row)
            location = {k: data.pop(k) for k in ("absolute_path","folder_hint","last_seen_at","status","first_seen_at")}
            item = assets.setdefault(row["id"], dict(
                data, locations=[], streams=[], history=[],
                correction=corrections.get(data["sha256"], {})))
            item["locations"].append(location)
        for row in db.execute("""
            SELECT asset_id,observed_path,min(processed_at) first_seen,max(processed_at) last_seen
            FROM scan_results WHERE asset_id IS NOT NULL
            GROUP BY asset_id,observed_path ORDER BY last_seen DESC,max(id) DESC"""):
            if row["asset_id"] in assets:
                assets[row["asset_id"]]["history"].append(dict(row))
        for item in assets.values():
            # Use observation order to break ties within the same UTC second.
            rank = {h["observed_path"]: i for i,h in enumerate(item["history"])}
            item["locations"].sort(key=lambda loc: rank.get(loc["absolute_path"], len(rank)))
            # Missing paths remain in history. Retain one last-known path if all are offline.
            visible = [l for l in item["locations"] if l["status"] != "not_seen"]
            item["locations"] = visible or item["locations"][:1]
        for row in db.execute("""
            SELECT asset_id,stream_index,stream_type,codec_name,width,height,avg_frame_rate,
                   sample_rate,channels,metadata_json FROM media_streams ORDER BY stream_index"""):
            if row["asset_id"] not in assets:
                continue
            stream = dict(row)
            info = json.loads(stream.pop("metadata_json"))
            item = assets[row["asset_id"]]
            if stream["stream_type"]=="video":
                stream["pix_fmt"]=info.get("pix_fmt")
                stream["sar"]=info.get("sample_aspect_ratio","1:1")
            if "alpha" in info:
                stream["alpha"]=info["alpha"]
            item["streams"].append(stream)
            if stream["stream_type"] in ("video", "photo") and "video" not in item and not info.get("disposition", {}).get("attached_pic"):
                item["video"] = stream
                labels.enrich(item, info, json.loads(item.pop("tags") or "{}"))
        for item in assets.values():
            if "kind" not in item:
                labels.enrich(item, {}, {})
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scene_runs'").fetchone():
            for row in db.execute("""
                SELECT r.*, (SELECT count(*) FROM scenes WHERE run_id=r.id) AS shots
                FROM scene_runs r JOIN (
                    SELECT asset_id, max(id) latest FROM scene_runs GROUP BY asset_id
                ) last ON last.latest=r.id"""):
                if row["asset_id"] in assets:
                    assets[row["asset_id"]]["detection"] = dict(row)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sample_sets'").fetchone():
            active=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='active_analysis'").fetchone()
            chosen = ("COALESCE((SELECT analysis_id FROM active_analysis WHERE sample_id=s.id),"
                      "(SELECT max(id) FROM visual_analyses WHERE sample_id=s.id))" if active else
                      "(SELECT max(id) FROM visual_analyses WHERE sample_id=s.id)")
            for row in db.execute(f"""
                SELECT s.asset_id,s.id sample_id,v.created_at,v.profile,v.result_json,v.elapsed_ms
                FROM sample_sets s LEFT JOIN visual_analyses v ON v.id={chosen}
                ORDER BY s.id"""):
                if row["asset_id"] in assets:
                    entry = dict(row)
                    entry["result"] = json.loads(entry.pop("result_json") or "{}")
                    assets[row["asset_id"]]["visual"] = entry
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='speech_runs'").fetchone():
            from .speech import PROFILE
            lookup={a["visual"]["sample_id"]:a for a in assets.values() if a.get("visual")}
            for sid,data in db.execute("SELECT sample_id,data FROM speech_runs WHERE profile=?",(PROFILE,)):
                if sid in lookup:
                    lookup[sid]["speech"]=json.loads(data)
        runs = [dict(r, results=[]) for r in db.execute("SELECT * FROM scan_runs ORDER BY id DESC")]
        by_id = {r["id"]:r for r in runs}
        for row in db.execute("""SELECT scan_id,observed_path,result,error_message,processed_at
                                 FROM scan_results ORDER BY id DESC"""):
            by_id[row["scan_id"]]["results"].append(dict(row))
    items=list(assets.values())
    if os.getenv("MIE_JOB"):
        root=Path(os.environ["MIE_ROOT"])
        items=[a for a in items if any(Path(l["absolute_path"]).is_relative_to(root)
               and l.get("status")!="not_seen" for l in a["locations"])]
    return items,runs


def matches(item, query):
    from .catalog import current
    result = current(item)
    words = [v if isinstance(v, str) else " ".join(v) for v in result.values()]
    if item.get("edit") and not item.get("review"):
        notes = item["edit"]["notes"]
        words.extend(v for v in notes.values() if isinstance(v,str))
        words.extend(m["action"] for m in notes["observations"])
    info=item.get("personal",{})
    words.extend([info.get("notes",""),*info.get("species",[]),*info.get("collections",[]),*info.get("tags",[])])
    if item.get("speech",{}).get("talking_head"):
        words.append("talking head")
        words.extend(s["text"] for s in item["speech"]["segments"])
    for frame in item.get("field",{}).get("samples",[]):
        for subject in frame["subjects"]:
            words.extend(subject[k] for k in ("behavior","gaze","visibility","age"))
    text = " ".join([*words, item["sha256"], item["format_name"] or "",
                     item["kind"], item["orientation"],
                     *(l[k] for l in item["locations"] for k in ("absolute_path", "camera", "country", "place", "embedded_camera")),
                     *(s["codec_name"] or "" for s in item["streams"])]).casefold()
    return all(term in text for term in query.casefold().split())


def movie(work, digest):
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid digest")
    try:
        path = safety.local(work / "thumbnails" / (digest + ".mp4"))
        if path.stat().st_nlink != 1 or path.stat().st_size > 20000000:
            raise ValueError("Unsafe preview")
        data = path.read_bytes()
        return data if data[4:8] == b"ftyp" else None
    except FileNotFoundError:
        return None


def thumbnail(work, digest):
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Invalid digest")
    path = work / "thumbnails" / (digest + ".jpg")
    try:
        actual = safety.local(path)
        if actual.stat().st_nlink != 1 or actual.stat().st_size > 4000000:
            raise ValueError("Unsafe thumbnail")
        data = actual.read_bytes()
        return data if data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9") else None
    except FileNotFoundError:
        return None
