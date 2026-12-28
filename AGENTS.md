# Media Intelligence Engine
Build one reusable local index for long-form and short-form production.
Work one approved milestone at a time. Discuss significant architectural changes,
new dependencies and scope expansions first. Prefer deterministic Python and
cached results. Document behavior and run tests. Preserve user work.

## Nonnegotiable media protections
- Never write, move, rename, truncate, delete or change permissions on source media.
- Require Windows-enforced read-only access for scanning, including subprocesses.
  Fail closed on unsafe paths. Keep all output in a separate approved workspace.
- Use only disposable generated fixtures for permission tests. Never attempt a
  destructive operation on personal media, including backup copies.
- Never commit media, databases, logs, personal paths, local config or secrets.
  Obtain explicit approval before sending media or metadata anywhere or incurring costs.

## Current scope
V1 only. Discover video files, hash SHA-256, inspect metadata with local FFprobe,
and record results in SQLite. Separate content and locations. Keep folder hints
distinct from camera metadata. Track extractor versions. Future model analyses
must record provider and version. No agents, AI calls, frames, scene detection,
transcription, browser, production pipeline or Resolve integration in V1.
