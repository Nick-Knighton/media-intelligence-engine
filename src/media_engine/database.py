import json
import sqlite3
from pathlib import Path


def connect(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA temp_store=MEMORY")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
        raise ValueError("Unsupported database version")
    db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8-sig"))
    return db


def insert_asset(db, digest, size, version, data):
    fmt = data["format"]
    asset = db.execute("""
        INSERT INTO media_assets(sha256,size_bytes,format_name,duration_us,bit_rate,
            creation_time,ffprobe_version,metadata_json) VALUES(?,?,?,?,?,?,?,?)""",
        (digest, size, fmt.get("format_name"), fmt.get("duration_us"), fmt.get("bit_rate"),
         fmt.get("tags", {}).get("creation_time"), version, json.dumps(data))).lastrowid
    for stream in data["streams"]:
        fields = "index codec_type codec_name width height avg_frame_rate time_base sample_rate channels"
        db.execute("""
            INSERT INTO media_streams(asset_id,stream_index,stream_type,codec_name,
              width,height,avg_frame_rate,time_base,sample_rate,channels,metadata_json)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (asset, *(stream.get(k) for k in fields.split()), json.dumps(stream)))
    return asset


def register(db, key, path, asset, stat):
    return db.execute("""
        INSERT INTO file_locations(volume_id,relative_path,absolute_path,folder_hint,
            asset_id,file_id,modified_ns) VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(volume_id,relative_path) DO UPDATE SET
            first_seen_at=CASE WHEN asset_id=excluded.asset_id AND absolute_path=excluded.absolute_path
                               THEN first_seen_at ELSE CURRENT_TIMESTAMP END,
            absolute_path=excluded.absolute_path,folder_hint=excluded.folder_hint,
            asset_id=excluded.asset_id,file_id=excluded.file_id,modified_ns=excluded.modified_ns,
            last_seen_at=CURRENT_TIMESTAMP,status='available' RETURNING id""",
        (*key, str(path), str(path.parent.relative_to(path.anchor)), asset,
         str(stat.st_ino), stat.st_mtime_ns)).fetchone()[0]
