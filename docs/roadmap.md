# Media Intelligence Engine roadmap

**Current milestone · V4.0 — Photo intelligence and simplified navigation**

This repository owns the library, analysis, organization and read-only
retrieval contract. Long-form and short-form production belong in separate
projects. Each can own briefs, creative references, memory and editing decisions.
See the [operating guide](operations.md) for setup and limits.

## Delivered

| Version | Capability |
| --- | --- |
| 1.0 | Windows read-only ingestion, SHA-256, FFprobe and SQLite |
| 1.1 | Inventory, duplicate locations, integrity and scan reports |
| 1.2 | Content-addressed previews in the separate workspace |
| 1.3 | Local Streamlit browser and search |
| 1.4 | Photos, camera, orientation and location labels |
| 1.5 | Path history, offline corrections, Sony ARW and Insta360 INSV |
| 1.6–1.6.1 | Camera groups and one country and place checklist |
| 2.0 | Local PySceneDetect analysis, timestamped shot previews and reusable results |
| 2.1 | Representative frames and optional motion peaks for continuous shots |
| 2.2 | Local Qwen3-VL 4B Instruct descriptions, searchable tags and sampled-frame inspection |
| 2.3 | Tag and description review, corrections, reset and shared tags |
| 2.4 | Offline visual similarity search across sampled frames and photo previews |
| 2.5 | Animal filter, tentative BioCLIP 2 species on cards, silent previews and refresh progress |
| 2.6 | Detailed shot notes, composition, camera movement, mood and vertical crop estimates |
| 2.7 | Full-length sampling for edge detail, exposure clipping and motion consistency |
| 2.8 | Suggested in/out points around observed actions with quality warnings |
| 2.9 | Similar take groups, technical recommendations and a diversity option |
| 3.0 | Brief-based shot selection, duration and crop preferences, reusable JSON shot lists |
| 3.1 | Registered folders and configured libraries, offline browsing, storage summaries, verified database snapshots and restore to a new copy |
| 3.2 | Ordered background batches, presets, delayed start, checkpoint recovery, pause, cancel, retry and resource monitoring |
| 3.3 | Local vision model selection and comparison, tagging instructions, usage accounting and a zero external spending policy |
| 3.4 | Optional wildlife boxes, counts, approximate tracks, behavior, gaze, age and visibility. Human-confirmed species and place-based sighting hints |
| 3.5 | Optional crop anchors, focus and obstruction warnings, motion intervals and slow-motion estimates |
| 3.6 | Combined search, local example images, saved queries, collections, favorites, ratings, notes, date and offline GPS browsing |
| 3.7 | Recurring large-face gate, local speech detection, talking-head tag and timestamped transcription |
| 3.8 | Authenticated read-only localhost search, asset details and shot selection API |
| 3.9 | Complete filtered inventories, stable catalog pages, batch details, contact sheets and visually similar alternatives |
| 3.10 | 9:16 candidate ranges, optional local crop comparisons, manual framing review and short-range motion paths |

## V4.0 · Delivered

- Local photo descriptions, tags, suggested editorial uses and 1–5 star recommendations. Personal ratings take precedence.
- Best processing by default, with targeted presets for fast updates.
- Four sidebar destinations, isolated library creation and a selector when more than one library exists.

## V5.0 · Planned

- Reference videos with time-coded notes on what the editor likes about pacing, transitions, sound and composition. Keep references separate from production footage.
- Graphic assets and animations with descriptions of purpose, movement, transparency and loop behavior. Support searches such as “rotating arrow prompting viewers to rotate a phone”.
- A dedicated library chooser with names, summaries and recent work. Keep collections, reviews and project searches scoped to the selected library.

## Outstanding production validation

- Validate human-reviewed selects, talking heads and wildlife examples across different cameras, landscapes and lighting. Measure missed subjects and false positives.
- Benchmark a large multi-drive backup, disconnect and reconnect drives, and test interruption and restore. Document storage and indexing budgets.
- Exercise the API from an independent project. Freeze versioned response schemas and verify media relinking by hash after a drive move.
- Harden the installer, model checks, startup, migrations, diagnostics, permissions and scheduled backups. Verify a dedicated read-only production identity.
- Review long-video tracking accuracy and whether additional processing is worth its cost. Keep expensive passes optional.

Production, editing, rendering and Resolve integration remain outside this repository.
Scene detection is optional. General ambient audio analysis is out of scope.

## Ongoing safety

Continue using a restricted Windows worker for every source-reading operation.
Dedicated production account setup remains outstanding. Keep the index, previews
and all private paths outside version control.
