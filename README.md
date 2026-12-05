# Gemini Song Pipeline — archive snapshot

Clean snapshot of the song-generation pipeline code, pushed December 5, 2026.
The source of truth remains the originals on Andrew's Mac; this archive does
not replace them.

## Layout

- `watcher/` — `watch_songs.py`, the event-driven watcher that notices new
  Gemini-generated songs landing in the intake folder and routes copies to the
  right renderer (EDM tracks to the EDM renderer, everything else to the score
  renderer). Its own README is included. Original home:
  `~/Documents/AI Projects/AI-Video-Tools/song-pipeline/`.
- `move_to_drive.py` — the offload step: copies finished videos to the Google
  Drive output folders and trashes the local copy only after an exact
  byte-size verification via the Drive API. Original home:
  `~/Documents/Media Projects/Gemini-Song-Pipeline/`.
- `renderers/` — the Z4. Renders library (original home `~/Documents/Z4.
  Renders/`): EDM-NCS visualizers, LoFi, Piano, Triple-Vision,
  Windows95-Country, Scam-Call, and the Score pipeline (Demucs/Basic Pitch/
  MuseScore engraving chain), plus its `INDEX.md` map. The hex strings in
  `INDEX.md` are SHA-256 checksums of the renderer scripts.

## Excluded from this snapshot

- All logs (`logs/`, watcher drain logs), all live state files
  (`state.json`, `offload_state.json`, `offload_verified.json`,
  `watcher.lock`) — the pipeline's running memory stays on the Mac.
- All generated media: songs, stems, MIDI/MusicXML project data, and rendered
  videos, plus every per-project output folder. Only renderer code is here.
- Virtual environments and `__pycache__/`.
- One dated hand backup (`process_song_pipeline.py.bak-*`).
- The Score pipeline's data home (projects/stems/outputs under
  `~/Swingin_Sheet_Music_Videos`) is not part of this archive.

A secrets audit found no credentials or keys in the code. One phone number
appears in the Scam-Call renderers: it belongs to a scam caller and is the
subject of those videos, so it was left as-is.
