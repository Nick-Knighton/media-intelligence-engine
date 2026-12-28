# Media Intelligence Engine roadmap

**Current milestone · V2.2 — Local visual tagging pilot**

The shared library now supports local sample-based descriptions and keyword search.
Only the approved media folder is processed. Each later milestone needs
a separate review before implementation.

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

## Proposed next stages

| Version | Decision and deliverable |
| --- | --- |
| 2.3 | Review, accept and correct suggested tags while preserving original model output |
| 2.4 | Evaluate SigLIP 2 for local text-to-image semantic search |
| 2.5 | Evaluate specialized wildlife identification on a manually verified set |
| 2.6 | Assess footage quality and usability for editing |
| 3.0 | Shared project memory, provider settings, usage reporting and creative references |
| 4.0 | Short-form production using the shared library |
| 5.0 | Long-form production using the same assets and analysis |
| 6.0 | DaVinci Resolve integration and production automation |

Scene detection remains optional. Transcription is deferred until individual
speech clips need it. Review suggestions against sampled frames before scaling
to more folders. The pilot has not established species-level accuracy or
performance on walking, landscape or behind-the-scenes footage.

## Ongoing safety

Continue using a restricted Windows worker for every source-reading operation.
Dedicated production account setup remains outstanding. Keep the index, previews
and all private paths outside version control.
