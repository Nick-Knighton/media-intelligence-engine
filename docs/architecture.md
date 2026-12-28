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
