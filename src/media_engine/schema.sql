CREATE TABLE IF NOT EXISTS media_assets (
 id INTEGER PRIMARY KEY, sha256 TEXT UNIQUE NOT NULL CHECK(length(sha256)=64),
 size_bytes INTEGER NOT NULL, format_name TEXT, duration_us INTEGER, bit_rate INTEGER,
 creation_time TEXT, ffprobe_version TEXT NOT NULL, metadata_json TEXT NOT NULL,
 indexed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS file_locations (
 id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL REFERENCES media_assets,
 volume_id TEXT NOT NULL, relative_path TEXT NOT NULL, absolute_path TEXT NOT NULL,
 folder_hint TEXT NOT NULL, file_id TEXT NOT NULL, modified_ns INTEGER NOT NULL,
 first_seen_at TEXT DEFAULT CURRENT_TIMESTAMP, last_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
 status TEXT NOT NULL DEFAULT 'available', UNIQUE(volume_id,relative_path)
);
CREATE TABLE IF NOT EXISTS media_streams (
 id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL REFERENCES media_assets,
 stream_index INTEGER NOT NULL, stream_type TEXT, codec_name TEXT, width INTEGER,
 height INTEGER, avg_frame_rate TEXT, time_base TEXT, sample_rate INTEGER,
 channels INTEGER, metadata_json TEXT NOT NULL, UNIQUE(asset_id,stream_index)
);
CREATE TABLE IF NOT EXISTS scan_runs (
 id INTEGER PRIMARY KEY, source_root TEXT NOT NULL, scan_mode TEXT NOT NULL,
 started_at TEXT DEFAULT CURRENT_TIMESTAMP, completed_at TEXT, status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scan_results (
 id INTEGER PRIMARY KEY, scan_id INTEGER NOT NULL REFERENCES scan_runs,
 location_id INTEGER REFERENCES file_locations, asset_id INTEGER REFERENCES media_assets,
 observed_path TEXT NOT NULL, result TEXT NOT NULL, error_message TEXT,
 processed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS results_scan ON scan_results(scan_id);
CREATE INDEX IF NOT EXISTS locations_asset ON file_locations(asset_id);
PRAGMA user_version=1;
CREATE TABLE IF NOT EXISTS label_overrides (
 sha256 TEXT PRIMARY KEY REFERENCES media_assets(sha256),
 camera TEXT, place TEXT, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS results_asset_path ON scan_results(asset_id,observed_path);
CREATE INDEX IF NOT EXISTS locations_file ON file_locations(volume_id,file_id,modified_ns);
CREATE TABLE IF NOT EXISTS scene_runs (
 id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL REFERENCES media_assets,
 profile TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('complete','failed')),
 frame_count INTEGER, error_message TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS scene_runs_asset ON scene_runs(asset_id,status,id);
CREATE TABLE IF NOT EXISTS scenes (
 run_id INTEGER NOT NULL REFERENCES scene_runs,
 start_frame INTEGER NOT NULL, start_us INTEGER NOT NULL CHECK(start_us>=0),
 end_us INTEGER NOT NULL CHECK(end_us>start_us), preview BLOB NOT NULL,
 PRIMARY KEY(run_id,start_frame)
);
CREATE TABLE IF NOT EXISTS sample_sets (
 id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL REFERENCES media_assets,
 profile TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(asset_id,profile)
);
CREATE TABLE IF NOT EXISTS samples (
 sample_id INTEGER NOT NULL REFERENCES sample_sets, timestamp_us INTEGER NOT NULL,
 reason TEXT NOT NULL, motion REAL NOT NULL, jpeg BLOB NOT NULL,
 PRIMARY KEY(sample_id,timestamp_us)
);
CREATE TABLE IF NOT EXISTS visual_analyses (
 id INTEGER PRIMARY KEY, sample_id INTEGER NOT NULL REFERENCES sample_sets,
 profile TEXT NOT NULL, result_json TEXT NOT NULL, elapsed_ms INTEGER NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(sample_id,profile)
);
