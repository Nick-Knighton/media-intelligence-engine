# Media Intelligence Engine roadmap

**Current milestone · V2.0 — Local scene detection**

The shared library now covers discovery through visual shot boundaries.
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

## Proposed next stages

| Version | Decision and deliverable |
| --- | --- |
| 2.1 | Review detection on different cameras. Choose a local Whisper model for timestamped transcription and a way to skip clips without speech. |
| 2.2 | Visual descriptions and tags. Decide which frames may leave the PC and set a cost ceiling before any provider calls. Include continuous takes in the sampling plan. |
| 2.3 | Semantic search across shots, transcripts and visual descriptions |
| 3.0 | Shared project memory, provider settings, usage reporting and creative references |
| 4.0 | Short-form production using the shared library |
| 5.0 | Long-form production using the same assets and analysis |
| 6.0 | DaVinci Resolve integration and production automation |

V2.0 detects visual transitions, not highlights. A single long shot may contain
several interesting moments. Review some continuous takes and clips with cuts
before deciding how to sample them for visual analysis. No transcription,
AI provider calls, editing, or timeline export are enabled in V2.0.

## Ongoing safety

Continue using a restricted Windows worker for every source-reading operation.
Dedicated production account setup remains outstanding. Keep the index, previews
and all private paths outside version control.
