# Operating the standalone library · V3.8

## Processing

Install the dependencies in pyproject.toml in the project virtual environment.
Keep the project, model directory, NTFS workspace and original footage separate.
Use the existing Windows restricted worker for every source scan. See
[media safety](media-safety.md) before registering another directory.

Refresh index runs Standard on the first source of the active library.
Manage lets you register a folder without scanning it. Select folders in priority
order, choose a preset and start the batch. To reconnect a moved folder,
register the new path and scan it. Identical content reuses its SHA-256 identity.
Disconnecting a registered folder keeps cached records. A previous path may
still appear as last known until a complete scan of its original root.
Connected means the directory is visible from the browser process. The worker
independently verifies access and rejects writable footage.

* Basic performs inventory, thumbnails and silent previews.
* Standard adds representative frames, tags, visual search, animal-gated species,
  face-gated speech, quality measurements, shot notes and recommended ranges.
* Deep also runs wildlife observations and motion review. The latter uses the
  existing silent previews and cached full-length quality measurements.
* Individual stages reuse matching cached results. Run Standard before targeted
  stages so the required samples exist. Scene detection remains optional.

The queue runs one batch at a time. Stage estimates use elapsed time per item.
Pause and cancel are cooperative between items. A long decode or model call can
finish first. Scheduling uses local computer time and requires the server to
remain running. In Manage, resume an interrupted stage using the saved queue.
Delay and quiet settings apply to the current launch. Quiet limits selected CPU
thread pools, without imposing a system-wide limit. GPU utilization is shown
when the Windows NVIDIA utility is available. No service is installed.

Additional initialized workspaces are explicitly listed in config.toml.
The first is index zero. Each has independent sources, reviews and caches.
Use Manage to create SQLite backups while idle. Restore writes a fresh folder
below restored, leaving both live databases unchanged. Register its path as
another library to inspect it. Snapshots omit preview files, model weights,
and configuration. Preserve those separately and prepare restricted output
access before processing in a new workspace. Keep backups and exports private.

## Local models

Use the model layout in the README. Place these files alongside the SigLIP2
and BioCLIP2 directories under the configured model root. Verify the published
sizes and LFS hashes. Network is needed for initial downloads only.

* YuNet/face_detection_yunet_2023mar.onnx from
  [OpenCV YuNet](https://huggingface.co/opencv/face_detection_yunet/tree/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310).
* WhisperTiny contains config.json, model.bin, tokenizer.json and vocabulary.txt
  from [Systran Whisper Tiny](https://huggingface.co/Systran/faster-whisper-tiny/tree/d90ca5fe260221311c53c58e660288d3deb8d356).
* The optional offline map uses [Natural Earth land](https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_110m_land.geojson)
  saved as ne_110m_land.geojson directly under the model root.
  No GPS coordinates are sent to a tile service. Only recorded coordinates
  are plotted. Existing photos without cached coordinates may lack map results.

Manage shows installed local VL models, lets you compare a cached example,
and selects models for tags and shot notes. Wildlife boxes use the original
Qwen model. Additional instructions affect tags. Ollama token counts begin
with this version. There is no cloud connector or external spending. Keep the
dedicated Ollama service in local-only mode. Use compatible vision models.

## Interpreting results

Animal boxes are estimates on existing samples. Counts are per frame and capped
at four. Tracks associate nearby labels and may swap identities. Crop anchors
track the largest visible subject at four frames per second on up to 30 seconds
of padded preview. They stop across gaps or lost tracking. Coordinates refer to
the padded sample, with origin at top left. Map them to original pixels before
using them in an editor. No zoom, stabilization or rendered crops are applied.
Age, behavior, obstruction and camera gaze are tentative. Frame agreement counts
eligible samples supporting the species. The reference lacks gorilla subspecies.
Use personal notes to confirm one or more species from field evidence. Nearby
labels reflect prior user entries in the same folder location.

A face must be at least 45% of the sample height and 8% of its area in at least
two samples and a strict majority. Only then, with an audio stream, the worker
verifies the file and decodes mono audio into memory in 30-second chunks.
Local Whisper Tiny runs with voice activity detection. Only accepted speech
segments produce a talking-head tag. A face does not prove who is speaking.
Distant presenters and short appearances may be missed. No audio files, face
templates or speaker identities are stored. Transcript text is private.

Combined search prioritizes matching text, then ranks related frames. It
recognizes camera, orientation, location, talking head and minimum seconds.
Example images take precedence and stay in memory. Save the query text or use
collections and favorites for recurring selections. Rejected clips remain
indexed. Use More filters to see them. Shot selection excludes rejected clips.

## Retrieval API v1

The API is off by default. Run it from the project root only when needed.
Generate an ephemeral secret in a trusted PowerShell session. Share the
environment variable with the intended local client only. Never commit it.

```powershell
$env:PYTHONPATH = 'src'
$env:MIE_API_TOKEN = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
$env:MIE_LIBRARY = '0'
.\.venv\Scripts\python.exe -B -m media_engine.api
```

Stop with Ctrl+C. Use the Authorization header with Bearer followed by the
token. The server accepts local non-browser clients at http://127.0.0.1:8765.
Requests with an Origin header are rejected. Do not expose or forward this port.

| Endpoint | Result |
| --- | --- |
| GET /v1/health | Version and read-only status |
| POST /v1/search | Indexed records with hashes, filenames, tags, ratings and suggestions |
| GET /v1/assets/{sha256} | Single asset including observations and any transcript |
| POST /v1/shots | Suggested source ranges in microseconds with an exclusive end |

Example JSON request for shots

```json
{"query":"resting in foliage","animal":"gorilla","seconds":4,"limit":5,"variety":true}
```

Optional filters include camera, location, orientation, minimum_seconds,
collection, favorites and talking_head. Set vertical to prefer vertical crops.
The API returns up to 50 records per call. It never accepts filesystem paths,
streams source media, initiates scans or changes reviews. Treat outputs as
sensitive. Resolve source references by hash in the consuming project.
