# Media Intelligence Engine

Windows V1 indexes local video files by SHA-256 in SQLite. It reads metadata
with FFprobe. It makes no AI calls and produces no previews or media exports.

## Setup

Use Python 3.11+ and a trusted Windows FFmpeg distribution containing FFprobe.
No runtime pip dependencies are required. From the repository root in PowerShell,
create a virtual environment with `python -m venv .venv`. Copy
`config.example.toml` to `config.toml` and set absolute paths for an existing,
dedicated local NTFS workspace and ffprobe.exe. Keep this config private.

Read [media safety](docs/media-safety.md) before running. Use a restricted
Windows identity with read-only access to the entire input tree. Writable
sources cause a permission error. Use a backup for initial testing.

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -B -m media_engine scan 'E:\Test Clips'
.\.venv\Scripts\python.exe -B -m media_engine scan 'E:\Test Clips' --verify
```

Standard scans reuse hashes when volume, relative path, file ID, byte count
and modification time match. Use --verify for full hashing. Both modes reuse
metadata for known content. A partial scan returns exit code 1. Inspect
scan_results in the workspace's database/media.db for per-file outcomes.
This local database contains private paths and potentially GPS data.

## Tests

Run from the project directory with the same PYTHONPATH and a configured
workspace. Tests need ffmpeg.exe alongside ffprobe.exe. They create disposable
fixtures under the workspace and use an in-memory database.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

See [architecture](docs/architecture.md) and [roadmap](docs/roadmap.md).
