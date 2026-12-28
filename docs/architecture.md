# V1 architecture

The CLI validates configuration before opening the local SQLite database.
The scanner traverses folders in deterministic order, caches content by SHA-256
and commits results per file. FFprobe returns format and stream metadata.
Durations use microseconds. Stream timing fractions stay intact. Hashing
reads the entire file. FFprobe may inspect packets to identify streams.

A media_assets record has many media_streams and file_locations. Locations
use the volume serial exposed by Python and a volume-relative path. Volume
serials can collide, particularly on cloned disks. Use full verification
when reconnecting or changing drives. A location is a last observation,
not proof the file is online. No record is purged when a drive is absent.
scan_runs and scan_results retain prior observations after content changes.

file_locations.folder_hint stores the original parent folder hierarchy
relative to the drive. Treat it as a clue only. Different copies may have
different folder names. Embedded location tags remain in metadata_json
when available through FFprobe. V1 does no geocoding or GPS telemetry decoding.

## V1.1 through V1.3

Library reports group paths by asset and expose scan outcomes. One derived JPEG
per SHA-256 lives in the workspace. No schema migration is needed. Streamlit
opens SQLite read-only and displays at most twelve previews per page. It reads
the inventory and scan history into memory on refresh. Revisit SQL pagination
for large libraries.

## V1.5

Manual label overrides are associated with SHA-256 and have separate update
timestamps. The offline editor modifies only these fields in SQLite. The
browser remains read-only. Stored camera tags and folder evidence survive
overrides. scan_results supplies path history across drive-letter changes.
A complete scan reconciles paths only within its own root on the same volume.

## V2.0 · Local scene detection

The worker verifies the indexed SHA-256 under a Windows read lock and runs
FFmpeg with local file access only. It pipes one 320 × 180 BGR image for every
decoded presentation frame, retaining the aspect ratio with padding. Timing
comes from FFmpeg showinfo after normalizing the first PTS to zero and using
a microsecond time base. The detector never converts frame numbers to seconds
using a nominal FPS. The final boundary uses the last frame duration, with
the indexed duration as a fallback.

PySceneDetect AdaptiveDetector uses a two-frame window, adaptive threshold 3.0
and minimum content value 15.0. A time-based pass discards boundaries less than
500 ms from the previous boundary or stream end. Short clips still have one
scene. Each retained segment has a JPEG of its first frame. Results describe
candidate shot boundaries. They have no semantic or highlight scores.

scene_runs links each attempt to a content asset and stores the exact tool
versions and settings, status, frame count and UTC date. scenes stores the
start frame, inclusive start, exclusive end and preview. Each successful video
is committed atomically, so interrupted processing can resume. The browser loads
only the selected run's preview blobs. Existing V1 databases remain readable.

## V2.1–2.2 · Sampling and visual tags

The worker decodes the primary video stream without audio, sampling at
half-second intervals or more sparsely to cap candidates at about 240.
It compares neighboring 96 × 54 grayscale views, retaining 2, 3, 5 or 8
interval frames according to clip duration, plus up to two separated
visual-change peaks. Sample timestamps refer to the resampled time grid.
Camera movement and lighting changes can produce peaks. Brief events and
small animals can be missed.

sample_sets associates an asset with the sampling revision and tool versions.
samples stores ordered timestamps, selection reason, motion score and JPEG.
visual_analyses stores local structured output, elapsed time, model digest,
prompt, provider, runtime and settings. All three tables are workspace-only.
The browser joins the newest sample set with its latest analysis. Manual
camera and place metadata remain separate from generated suggestions.
