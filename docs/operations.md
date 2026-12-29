# Operating the standalone library · V5.0

## Navigation

- **Library** opens the grid. Enable Photos and sort by Top rated to see stills.
- **Search** combines keywords and visual similarity. Use the mode menu for Project catalog, Shot selection, Scenes or Duplicates.
- **Scan history** includes a Processing and settings toggle for presets, folders, backups and models.
- **Projects** manages portable reference libraries and shot selections. **Creative assets** browses shared material. See [project workflows](projects.md).
- **Settings → Libraries → Create a new media library** takes a name and source folder. It creates a separate index under the original workspace’s libraries directory and registers it in the original catalog. The restricted worker gets low-integrity output directories for its database and previews. No source permissions change. Use Refresh index to begin. A selector appears for multiple libraries.

## Correcting species

Click the species under a filename in Media Details for quick edits. Alternatively, open Ratings and collections and search Confirmed species for an existing name.
The current AI suggestion appears first when available. Select a match or type a new
name and press Enter. Remove any incorrect names, then choose Save changes.
You can confirm several species even when the model missed the animal entirely.
Clearing all entries restores the model result. Saving unrelated notes leaves
unselected suggestions unconfirmed.

## Photo suggestions

Best and Photos only use the local vision model on cached photo previews. A suggestion includes tags, description, an editorial use, stars and a short reason. Preview resolution limits judgments about sharpness. Both presets run the wildlife check on animal-tagged photos. A single eligible preview can produce a suggested species. Inconclusive means no usable match passed the checks. Photos skip video-specific timing, motion and speech analysis. Missing previews require Basic or Best first.

The displayed rating drives minimum rating filters, sorting and exports. Your selection overrides the AI suggestion. Clearing the stars explicitly marks the item unrated. The original AI suggestion remains visible. Project clients can send `{"kind":"Photo","minimum_rating":4}` to /v1/catalog for highly rated cutaways. Use /v1/shots for timed video ranges.

## Processing

Install the dependencies in pyproject.toml in the project virtual environment.
Keep the project, model directory, NTFS workspace and original footage separate.
Use the existing Windows restricted worker for every source scan. See
[media safety](media-safety.md) before registering another directory.

Refresh index runs Best on the first source of the active library.
Processing and settings lets you register a folder without scanning it. Select folders in priority
order, choose a preset and start the batch. To reconnect a moved folder,
register the new path and scan it. Identical content reuses its SHA-256 identity.
Disconnecting a registered folder keeps cached records. A previous path may
still appear as last known until a complete scan of its original root.
Connected means the directory is visible from the browser process. The worker
independently verifies access and rejects writable footage.

* Best runs Deep plus photo scoring and 9:16 composition. Cut detection and short-range moving crops remain manual.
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
remain running. In Processing and settings, resume an interrupted stage using the saved queue.
Delay and quiet settings apply to the current launch. Quiet limits selected CPU
thread pools, without imposing a system-wide limit. GPU utilization is shown
when the Windows NVIDIA utility is available. No service is installed.

Additional initialized workspaces are explicitly listed in config.toml.
The first is index zero. Each has independent sources, reviews and caches.
Use Processing and settings to create SQLite backups while idle. Restore writes a fresh folder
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

Processing and settings shows installed local VL models, lets you compare a cached example,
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
collection, favorites and talking_head. Set vertical to true on /v1/shots to require a usable 9:16 range.
Search and catalog pages return up to 50 records per call. It never accepts filesystem paths,
streams source media, initiates scans or changes reviews. Treat outputs as
sensitive. Resolve source references by hash in the consuming project.

## Project catalog

Choose **Project catalog** and use the library filters. Photos start hidden.
Open **Inventory & overview** to name and save a compact JSON inventory of every
match. Switch between original and portrait contact sheets. Use **Compare details**
for a selection or **Find similar footage** for alternatives. Treat exports as private.
An inventory is a snapshot. Use the full SHA-256 to retrieve updated details.

| Authenticated POST | Request and result |
| --- | --- |
| /v1/overview | Counts, dates and duration across matches |
| /v1/catalog | Hash-ordered compact records with count, revision and next_offset |
| /v1/inventory | Optional title and all matching compact records in one response |
| /v1/batch | Array named ids with 1–25 hashes, ordered details and missing IDs |
| /v1/contact-sheet | Same ids, optional portrait boolean, returns JPEG |
| /v1/similar/{sha256} | Filtered visual neighbors excluding the reference |

For all indexed videos including rejected takes, send
`{"kind":"Video","include_rejected":true,"limit":25}` to /v1/catalog.
Omit kind to include photos. For all gorilla matches use the animal filter
and leave query empty to avoid semantic ranking thresholds. Send next_offset
as offset with the same filters and revision until next_offset is null.
HTTP 409 means membership changed. Restart the walk. Metadata edits alone
do not change the membership revision. Prefer pages for large libraries.

## Reviewing vertical framing

**9:16 suitability** is independent of shooting orientation. Basic estimates
reuse shot notes and available subject positions. After Standard, optionally run
**Processing and settings → Vertical composition** to compare crops on cached non-vertical video
samples for the selected folders. Local image embeddings rank compositions.
The local vision model checks the preferred crop against the original sample.
A face or an intact action may work even when the body extends beyond the frame.
Only analysis data is cached. Repeating the same pass skips completed comparisons.

Excellent indicates native 9:16 or consistently strong fixed framing. Good
allows small adjustments or a manually approved fixed crop. Trackable suggests
a moving crop. Partial means some moments may work. Poor and Unknown are excluded
from vertical shot requests. Use the suitability array to filter catalog ratings.
Suggested windows are estimates between samples. Check movement throughout a take.

Open **Inspect details → Vertical reframing** and compare samples. Approval
applies one position to the clip by content hash. Rejection affects vertical
selection only. Reset restores estimates. Each decision clears the last motion path.
For an optional moving crop, track around the selected sample or inspect a
suggested shot of up to ten seconds. The restricted worker verifies the source
hash and tracks image features at 24 Hz in memory. Background motion can cause
drift. An incomplete path indicates lost coverage. Only the latest path is saved.
No vertical movie is rendered.

Asset details include reframing and any saved path. Times are source microseconds
with exclusive ends. Rectangles are normalized display x, y, width, height
after rotation. Path pairs contain time and position from 0 to 1 across available
crop travel, left to right or top to bottom. A path is an optional alternative
to the fixed crop. Check its range, seed position and completeness before use.
