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
