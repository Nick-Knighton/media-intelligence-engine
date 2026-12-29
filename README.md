# Media Intelligence Engine

Windows V5.0 indexes local videos and photos by SHA-256 in SQLite. It reads metadata
with FFprobe. FFmpeg can generate one cached preview per asset. Local video tagging is an optional step after scanning.

Create a project under **Projects** to capture a brief and [style snapshot](style-guide.md), index references, and link footage by hash. See [project workflows](docs/projects.md).

Use **Search → Project catalog** to browse complete inventories and **Vertical reframing** in clip details to review 9:16 crops.

Read the [V5.0 operating guide](docs/operations.md) for the current presets, optional models, library controls, search, privacy and API setup.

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
Scanning and thumbnail creation do not run scene detection. Both operations work without a model.

## Media labels and filters

Videos are visible initially. Check Photos to include indexed JPEG, PNG, WebP
and TIFF files. Uncheck Videos to see only photos. After an upgrade, rerun a
restricted scan and the thumbnail command on folders with previously skipped
photos. Use the configured virtual environment for both. Previews respect EXIF
orientation. Sony ARW files with a TIFF raw subdirectory and embedded JPEG
are supported. Other camera RAW formats and HEIC are outside this release.
Insta360 INSV clips with supported MP4 streams use the first video stream
for preview. The engine does not stitch lenses or render a 360 panorama.

The browser derives labels from stored metadata without reopening originals.
Embedded camera make/model or GoPro handler tags take priority over folder
and filename hints. A place/camera/video or place/camera/photos hierarchy
can include camera nicknames. Location is a folder inference, never verified
GPS. Check the original path and camera evidence in the details view when a
folder layout is ambiguous. Orientation uses display rotation and pixel aspect
ratio. Square or unknown dimensions stay separate. Totals follow the filters.

## Correct a camera or filming location without reading media

Run `python -B edit_labels.py` in the project folder. Paste a recorded file path,
folder path or full SHA-256 from Inspect details. Review the number of matches.
A blank field keeps its current value. Type /reset in a field to remove that
override. Enter y to save, then use Refresh index in the browser.

For repeatable corrections, use one of the following commands.

```powershell
python -B edit_labels.py 'E:\Trips\Harbor\cam\one.mp4' --camera 'Action camera'
python -B edit_labels.py --folder 'E:\Trips\Harbor' --location 'Harbor'
```

Corrections apply to all copies of each selected hash. A folder edit is a
one-time selection of recorded assets, not a rule for future files. Corrections
survive new scans and relocations within this database. Preserve the database
if rebuilding from scratch. These changes do not advance the last-seen date.

## Revisit a folder or move to a different drive

A standard scan with the restricted identity rechecks paths and timestamps.
On the same NTFS volume, unchanged file IDs, sizes and modification times
allow a renamed clip to reuse the cached digest. A new volume or changed
identity requires hashing the candidate once to confirm its content. Use
--verify for fresh hashes even when file attributes match. Use --previews
during initial indexing to generate previews as new assets are identified.
The separate thumbnails command fills missing previews.

Inspect details shows the most recently observed path and a dated UTC
history. Complete scans mark unobserved paths inside that scope as missing.
Disconnected drives and other folders stay unverified. Multiple recorded
paths do not imply that multiple copies are currently online.

## Country and camera groups

The Location checklist starts with every country and place selected.
Check or uncheck a country to toggle its places together, or mix places
from different countries. A country is checked when all its places are
checked. A folder like France - Nov 2026 supplies the country. Unspecified
includes media recorded directly under the trip without a named place.
When a dated country folder is absent the country is Unknown. Location labels
are inferred from paths. The camera filter groups GoPro models under GoPro,
and media details retain the embedded model when available.

## V2.0 · Detect visual cuts

Install the detector in the project environment. Run detection under the same
restricted Windows identity used for scanning. The worker must have read-only
access to footage and permission to write to the workspace database.

```powershell
.\.venv\Scripts\python.exe -m pip install scenedetect==0.6.7.1 opencv-python-headless==5.1.0.95
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -B -m media_engine scenes 'E:\Test Clips'
```

Choose Scenes in the sidebar. Refresh index to see new results as the worker
finishes each video. Inspect details also shows scenes for an individual video.
Start and end times are relative to the first displayed video frame. The end
is exclusive. One scene means no internal cuts were detected. An abrupt camera
move can still look like a cut, and gradual transitions can be missed.

Only indexed videos in the requested folder are eligible. Photos are skipped.
The engine analyzes the first non-cover video stream, including for multi-lens
footage. Files are never split. Scene previews live in the private SQLite
database. Use --workers 2 to process two clips at once or --force for a new run.
Unchanged successful results are reused by content and detector configuration.
Run the ordinary scanner after moving or replacing media, and use scan --verify
for a full integrity check. Detection cache hits do not verify source files.

[Roadmap](docs/roadmap.md)

## V2.1–2.2 · Local video tagging pilot

The library can search stored descriptions, animals, activities, settings and
categories without Ollama running. Open Inspect details to compare unreviewed
suggestions with the sampled frames. Search matches words, not semantic similarity.
Treat species, counts and actions as hypotheses. Photos are indexed separately
and are never submitted by this video workflow.

1. Use the project environment with the dependencies in pyproject.toml.
   Under the restricted processing identity, run the following from the project root
   after indexing a folder. This verifies each uncached video and saves JPEGs to
   the workspace database. Scene detection is optional.

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -B -m media_engine sample 'E:\Test Clips'
```

2. Configure [vision] in private config.toml. Start the trusted local runtime
   with `python -B serve_vision.py` if it is not already running. This binds
   the loopback interface on port 11440 with cloud features disabled. If the
   model is missing, point OLLAMA_HOST at 127.0.0.1:11440 in another terminal
   and run the matching Ollama client's pull command for qwen3-vl:4b-instruct.
   Model download needs internet. Cached inference runs locally.

3. In another terminal use the following to process the **latest sample set
   for every sampled video in the active database**. The model receives only
   the sampled images and a fixed prompt. No source paths, filenames or sound
   are passed to the model. Refresh the browser after processing.

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -B -m media_engine.vision
```

The model digest, runtime, prompt and settings identify cached analyses.
Completed clips remain available after interruption. Run the same command to
resume. Explicit regeneration in Media details calls the local model.

## Refreshing from the library

Set the fixed source folder under [refresh] in private config.toml. With no
source configured, Refresh index only reloads the inventory. With a source,
it starts the Best preset with photo ratings, motion, wildlife and vertical framing for the active workspace. The Windows worker
uses a low-integrity token for scanning, generating previews, sampling, measuring quality and selectively transcribing talking heads.
The database and thumbnails output folders must be prepared for that worker.
Never loosen permissions on footage. Tagging and visual search use only
cached material. Start the local model service before refreshing.

The bar measures stages and items, not estimated time. The scan reports a
running count as folders are discovered. The sidebar shows the workspace
name, inventory filename and last scan timestamp in UTC. Keep the server
running until the job completes. Retry after fixing a failed stage to reuse
cached work. A single server shares the active job across sessions.

## V2.3–2.5 · Review, visual search and wildlife

Install project dependencies in the browser environment with
`python -m pip install -e .`. Use the parent of the configured Ollama model
directory for the following sibling folders. Download the pinned files from
Hugging Face once and verify the published sizes and LFS hashes.

* SigLIP2 — google/siglip2-base-patch16-224 at 75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2.
  Include model.safetensors, tokenizer.model, tokenizer.json and JSON configs.
* BioCLIP2 — imageomics/bioclip-2 at 2957b322090f9cb17ae72c71981c7218a28d81e0.
  Include open_clip_model.safetensors and open_clip_config.json. Place
  txt_emb_species.npy and txt_emb_species.json from the embeddings folder of
  imageomics/TreeOfLife-200M at 5f2dc493b3dc0e544438a04038ab15faa646b749 here too.

After tagging, run the following in the project environment.

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -B -m media_engine.intelligence
```

This uses cached samples or a thumbnail. Rebuild after sampling or editing
Animals. Cached results resume by content hash, sample set and model revision.
Visual similarity ranks each item by its best frame. Keywords use the reviewed
description and tags. Browse locally and open Inspect details to approve, edit,
regenerate or reset. Add shared tags changes only the selected items.
Back up catalog.sqlite with the workspace while closed. It contains reviews and
derived results. Reset removes the saved review and reveals the original tags.
The browser leaves the inventory read-only.

BioCLIP runs only for animal-tagged items on samples where the animal prompt
outranks background and people prompts. This heuristic can miss small animals
or admit false positives. A photo can show a tentative match from a single eligible preview.
A video suggestion requires at least two votes and a strict
majority of selected frames. Frame votes are not confidence estimates. Species
labels cannot resolve gorilla subspecies. Check field notes before adding tags.

For optional silent previews run the same restricted worker as for thumbnails
with the preview command. Each MP4 covers up to the first 30 seconds and stays
under the workspace thumbnails folder. The browser never opens source media.

## V2.6–3.0 · Selecting shots

Use Refresh index with the local model service running. The final three Standard steps
measure quality, write shot notes and combine the evidence into candidate ranges.
The first quality pass verifies SHA-256 and decodes each full video under the
restricted identity. The browser still reads cached media only. No external inference or editing software is required. The face-gated audio stage uses the local models listed in the operating guide.

In Library, open Inspect details to see a suggested four-second range (shorter
for very short clips). Open Shot notes & framing for the longer description,
composition, setting, movement, mood, energy, use and 9:16 crop suggestion.
Moments & quality gives the timestamp of each sampled observation alongside
the estimated range and technical flags. Source times are relative to clip start.
The silent preview still covers only the first 30 seconds.

In Shot selection, filter by camera, animal, location or orientation. Describe
a scene or leave the search blank for technical and editorial ranking. Under
Selection options set 1–60 seconds per shot, a maximum count and whether to
prefer vertical crops or avoid similar takes. Each result includes a sample.
Similar takes compares normalized mean SigLIP vectors to the group leader
at a cosine threshold of 0.92. It suggests the take with the strongest technical
score in its recommended window. Similar appearance does not establish that
two videos show the same event. The separate Duplicates view uses file hashes.

Save shot list downloads local JSON. The Python interface uses library.snapshot,
catalog.attach and editing.attach followed by editing.shortlist and editing.manifest.
The manifest contains filenames, hashes, tags, action, framing, crop suitability,
quality warnings and source microsecond times with exclusive end. Resolve hashes
against the current workspace before using the list. Keep exports private.
No files are cut and no Resolve timeline is created.

### Interpreting suggestions

* The model sees sparse, chronological cached samples. Observations can miss
  short actions and misinterpret motion. Check the suggested range before use.
* The quality worker measures edge variance, near-black/white pixel share and
  changes in median tracked motion at six samples per second on reduced images.
  Uniform textures, intentional motion, moving subjects and dark scenes can
  trigger misleading flags. The engine favors stable windows around observations.
* Text retrieval ranks observed frames with SigLIP and uses quality and interest
  as secondary evidence. A pilot cutoff of 0.05 and a gap of at most 0.055 from
  the leading visual score suppress weak matches. Scores are not probabilities.
* Quality runs live in the inventory. Shot notes, vectors and ranges live in
  catalog.sqlite alongside separate human reviews. Cached results are versioned.
  Increment the corresponding revision when changing model prompts or algorithms.
