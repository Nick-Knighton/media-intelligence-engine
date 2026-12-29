# Media Intelligence Engine roadmap

**Current milestone · V3.0 — Local shot selection**

The shared library can recommend source ranges for an editing brief and export
a JSON shot list. Media details keeps the suggested range visible and groups
the supporting evidence in collapsed sections.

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

## Validate before expanding the library

- Compare recommended ranges with manual selects, including moments missed between samples.
- Check wildlife suggestions against known species. Keep uncertain results separate from reviews.
- Test similar takes, camera aliases, offline drives and incremental refresh on a larger backup.
- Measure processing time, cache size and search latency before scaling up.

## Proposed next stages

Each milestone needs a separate review before implementation.

| Version | Proposed deliverable |
| --- | --- |
| 3.1 | Project memory, creative references, provider settings and usage or cost tracking |
| 3.2 | Long-form production using shared shots and project-specific story structure |
| 3.3 | Short-form production using the same library with vertical framing and pacing |
| 3.4 | DaVinci Resolve integration, timeline handoff and relinking by content identity |

Scene detection remains optional. Transcription is deferred until individual
speech clips need it. Review suggestions against sampled frames before scaling
to more folders. The pilot has not established species-level accuracy or
performance on walking, landscape or behind-the-scenes footage.

## Ongoing safety

Continue using a restricted Windows worker for every source-reading operation.
Dedicated production account setup remains outstanding. Keep the index, previews
and all private paths outside version control.
