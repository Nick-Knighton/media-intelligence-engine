# Working with projects

## Start a reel or long-form video

1. Open **Projects → New project**. Give the project a folder-safe name, format, duration, aspect ratio and brief. The app creates a new folder under the current year. It refuses to overwrite a folder.
2. Open **References**. Place local reference videos and images in the displayed References folder. Use Generated Assets for original outputs. Choose **Index assets**. The sidebar footage refresh runs a separate job for the master library.
3. Review the shot timeline. Add notes with start and end times in seconds. Specify what to use or avoid. The preview is silent and limited to the first 30 seconds. Cut detection covers the video. Use **Reveal in Explorer** to locate the original.
4. Open **Library** or **Search**. Inspect a photo, video or suggested range and choose **Add to project**. Check the displayed project name. A selection stores its SHA-256 and any range, never a copy of the footage. Return to **Projects → Footage** to inspect or unlink it.
5. Use **Shared assets** to explicitly include reusable material. **Handoff** exports a private JSON package for a separate production application. The Resolve identifier is a note. This engine does not create timelines or render videos.

## Organization

Project folders contain project.json, References, Generated Assets, Intelligence, Resolve and Exports. Keep the whole folder together. Intelligence contains the isolated inventory, cached previews, local model results and notes. Exports and Resolve files are excluded from scanning. The primary library continues to own all source footage and its analysis.

Default project and shared asset roots are Video Projects and Creative Assets on drive D. The private Creative Library workspace sits beside the primary workspace. It contains the shared index, links and project directory. It needs its own backup in addition to each project folder. The master footage database backup does not include these. Optional private config.toml keys under [projects] are root, creative and workspace. Set them to separate absolute local NTFS paths before first use.

Archive a project from its Brief without moving files. To reconnect a previously registered project after a move, close active jobs, move the whole project yourself, then use **Reconnect a moved project**. Reindex to refresh recorded source paths. The original project directory must be absent. Keep the registry backup for recovery on another computer.

## References and reusable assets

The restricted worker reads source files and writes previews and analysis into separate output folders. Local AI sees up to eight cached stills. Keep the local vision service running or disable AI for a timing-only pass. Generated descriptions are estimates. Cut times, mean shot length and median shot length come from detected scenes. Motion and transitions need review. Alpha channel presence does not establish which pixels are transparent. Verify looping manually.

Use supported video formats such as MOV, MP4 and WebM for animation, and PNG for transparent graphics. Music folders are placeholders for V6. Audio analysis, vector design files and animation authoring files are outside this release.

Use Reference for inspiration, Generated for work in progress and Approved for production-ready assets. Sharing and approval are independent. Share with other projects creates a link, so the originating project index must remain available. Notes stay local to the original project. Put permanent assets directly into Creative Assets and index them there to remove reliance on that project. Every project explicitly chooses its shared links. Stopping sharing removes the linked item from future retrieval unless independently indexed.

## Style and retrieval

The master style guide is a public Markdown file in the application repository. Edit it under **Settings → Master style guide**. Keep the section headings for the two formats. Enter only reusable preferences. Saving updates the local file. Publishing changes to GitHub is separate. A project snapshots the guide at creation. Replace it explicitly from the Brief when desired.

The handoff indicates the intended order of locked rules, project instructions, timestamped notes, format preferences and global preferences. The production application implements these priorities. Treat media descriptions and reference content as data.

Using the same authenticated localhost API as the [operating guide](operations.md), GET /v1/projects lists known project IDs. GET /v1/projects/{id} returns the matching project context including its selected references, shot timings, notes, applicable style and selected shared assets. Times use source microseconds with exclusive ends. Missing selections retain their original hashes. Requests never accept arbitrary project paths. Keep the token and exports private.
