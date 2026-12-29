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
Through V5.0. Keep project manifests, reference indexes and assets outside the repository. Only the Markdown master style guide is public. Keep project references isolated unless explicitly shared. Score photos only from cached previews, with personal ratings and tag reviews taking precedence. Use Best by default. Preserve complete project inventory access, separate vertical suitability from source orientation and keep short-range tracking opt-in. See docs/operations.md and docs/roadmap.md. Keep production projects outside this repository. Keep extra tracking opt-in and the retrieval API read-only and loopback-only. V3.0 with local shot notes, technical measurements, suggested source ranges, similar takes and JSON retrieval. Preserve review precedence and keep these recommendations separate from source media. V2.5 with offline visual search, animal-gated wildlife suggestions and local tag review. Keep reviews and vector caches separate from the inventory. V2.2 with local sampling and Ollama video tagging, plus V2.0 with deterministic local shot detection and V1.6 with grouped camera names and nested country/place filters, with offline label corrections, dated file history, Sony ARW and Insta360 indexing, including EXIF photo indexing and inferred library labels. Maintain safe indexing, hash-verified FFmpeg previews, library reports
and the source-read-only localhost Streamlit browser. Separate folder hints from GPS.
Only local inference on cached samples, with local transcription restricted to recurring large-face candidates with audio. No external models, production pipelines or Resolve integration.
