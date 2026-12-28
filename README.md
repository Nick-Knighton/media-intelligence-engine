# Media Intelligence Engine

Windows V1.4 indexes local videos and photos by SHA-256 in SQLite. It reads metadata
with FFprobe. FFmpeg can generate one cached preview per asset. No AI is used.

## Setup

Use Python 3.11+ and a trusted Windows FFmpeg distribution containing FFprobe.
Use the project virtual environment for scanning, previews and browsing. Install Pillow and Streamlit before the first scan. From the repository root in PowerShell,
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

## Library, thumbnails and scan history

Install the browser dependency once using
` .\.venv\Scripts\python.exe -m pip install streamlit==1.69.0 Pillow==13.0.0 `.
Run `python -B browse.py` and open http://127.0.0.1:8501 on this computer.
Ctrl+C stops a foreground server. The launcher disables usage statistics and
binds only to loopback. Other users of the same PC can access the running UI.
The browser reads SQLite and previews from the workspace only. Search matches
literal words in paths, hashes, formats and codecs. Filters use recorded
metadata. Counts represent the last indexed locations, including offline ones.
Inspect a clip for stream details, paths, folder hints and SHA-256.
Use Scan history to check changed files and errors from each scan.

After scanning, run this from the same **restricted** processing account with
the same PYTHONPATH. FFmpeg must be beside FFprobe.

```powershell
.\.venv\Scripts\python.exe -B -m media_engine thumbnails 'E:\Test Clips'
```

The command processes only indexed files under the chosen root. It checks the
original SHA-256 before decoding. For videos it tries a frame one quarter into the clip
or five seconds in, whichever comes first. The first frame is a fallback.
Previews use thumbnails/<sha256>.jpg inside the workspace. Existing valid
previews are reused across copies without rereading footage. Missing previews
do not prevent browsing. Refresh the index in the sidebar after changes.
No scene segmentation, speech recognition or visual analysis is performed.

## Media labels and filters

Videos are visible initially. Check Photos to include indexed JPEG, PNG, WebP
and TIFF files. Uncheck Videos to see only photos. After an upgrade, rerun a
restricted scan and the thumbnail command on folders with previously skipped
photos. Use the configured virtual environment for both. Previews respect EXIF
orientation. HEIC and camera raw formats are outside this release.

The browser derives labels from stored metadata without reopening originals.
Embedded camera make/model or GoPro handler tags take priority over folder
and filename hints. A place/camera/video or place/camera/photos hierarchy
can include camera nicknames. Location is a folder inference, never verified
GPS. Check the original path and camera evidence in the details view when a
folder layout is ambiguous. Orientation uses display rotation and pixel aspect
ratio. Square or unknown dimensions stay separate. Totals follow the filters.
