# Media safety

## Windows access boundary

Use a dedicated nonadministrator account. An administrator must provision it
outside the scanner. Grant read and execute on the application and tools,
read and traverse on source storage, and Modify only on the dedicated output
workspace. Check inherited grants, ownership, group rights and the containing
directory's Delete child permission. A new standard user may still inherit
Modify via Authenticated Users. A read-only file attribute is insufficient.
Do not change source permissions as part of installation.

Verify effective access on a disposable copy first. Confirm files can be read
and that writes, renames and deletion fail on disposable fixtures under the
same identity. Never run such attempts against footage. Do not use a source
whose permissions cannot be guaranteed. Retain independent backups.

## Runtime checks

The scanner checks NTFS paths and Windows access masks before reading media.
It refuses writable roots and records unsafe children as errors. It skips
reparse points and keeps a read-only handle that denies write and delete
sharing while hashing and probing. FFprobe runs directly with a local file
protocol allowlist. No shell is involved.

Use trusted, stable directories. Do not allow others to swap paths, modify
config, replace tools, or create links in the workspace during scanning.
Path checks are not isolation against a malicious concurrent process.
Keep the workspace private, outside synced folders and separate from all
footage, including drives outside the current scan. Do not use mapped or
substituted drives. The engine never changes ACLs or elevates itself.

## Previews and browsing

Only restricted processing commands may decode a frame. It verifies source
rights and content, captures FFmpeg output through a pipe and creates new files
exclusively. Grant the restricted worker access to the workspace thumbnails
directory. Keep these private just like the database. The browser launches
separately and never requests a path from a recorded drive.

The restricted scanner may generate previews during first indexing with
--previews, using the locked input and digest just calculated. The offline
label editor interprets paths only as strings stored in the database.

Scene detection runs under the same restricted identity and verifies content
before decoding. FFmpeg streams downscaled frames into memory. The only stored
outputs are local database records with timestamps, settings and JPEG previews.
The browser never invokes media processing.

The sampling worker runs under the restricted source identity. The visual
tagger reads only cached frames from the active SQLite workspace. Its HTTP
client connects directly to 127.0.0.1:11440 without proxy or redirect handling.
Use the dedicated cloud-disabled Ollama server on this port. Other local
processes can also reach loopback services. The browser is read-only.
Keep model storage separate from originals and the repository.
