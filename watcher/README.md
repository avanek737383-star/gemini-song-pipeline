# Song Pipeline — landing-triggered processing for Gemini songs

Created December 4, 2026. The automation half of Andrew's Gemini song
workflow: songs generated with Gemini (gemini.google.com) land in the
Temp folder, and the moment each file finishes landing it is routed to
the right renderer in this library — no manual "process it later" step.

## The layout (Andrew's real folders — do not invent others)

```
/Users/avanek/Documents/Z2. Output Videos/
├─ Temp/         landing zone — raw generated songs arrive here
├─ EDM/          finished EDM pulse videos
└─ Jazz+Other/   finished score videos (+ the score pipeline's _work/)
```

## ⚠ The filename-prefix convention (the driver AND Andrew follow this)

Files in Temp have no route subfolders, so **the filename prefix is the
routing signal**:

| File in Temp | Route | Result |
|---|---|---|
| `EDM__<name>.<ext>` | EDM pulse renderer | video in `Z2/EDM/` |
| `SCORE__<name>.<ext>` | score-renderer pipeline | video in `Z2/Jazz+Other/` |
| anything else | **unknown — logged once, skipped, untouched** | — |

The watcher never guesses a route for an unprefixed file.

Optional sidecars in Temp, named after the full song filename stem
(e.g. for `EDM__My Song.mp3`, the stem is `EDM__My Song`):

- `<stem>.jpg` / `.jpeg` / `.png` — album art; used as the EDM
  visualizer's center art (a backdrop is synthesized from it).
- `<stem>.genre` — one line of text (e.g. `Country`); used as the score
  subtitle on the score route. Without it, the pipeline default
  ("Full Score") is used.

## Non-destructive by design

**Files in Temp are never moved, renamed, or deleted by the watcher.**
Andrew moves the raw files out himself later (to ONEFIVE, after editing
album art). The watcher processes a *copy* in its staging area and
records each finished file in `state.json` (name + size + mtime), so
restarts never reprocess a song. A file that changes in Temp (different
size/mtime) counts as new.

## What runs where

- **Score route** calls the score pipeline's canonical scripts —
  `/Users/avanek/Documents/Z4. Renders/Score/process_song_pipeline.py`
  (moved there Dec 4, 2026) — with the data home's own venv, the data
  home (`~/Swingin_Sheet_Music_Videos`) as working directory, and
  `SCORE_PIPELINE_HOME` pointing at it; output directed at
  `Z2/Jazz+Other/`. The venv, projects, stems, and outputs stay in the
  data home; only the scripts moved.
- **EDM route** calls
  `/Users/avanek/Documents/Z4. Renders/EDM-NCS/render_ncs_video.py` (the
  NCS visualizer recovered from an AGY session; canonical home is
  Z4. Renders since Dec 4, 2026) with the shared venv
  `~/.ncs_visualizer_env`, output to `Z2/EDM/<name>.mp4`.
- Files are processed **one at a time**, only after their size is stable
  across several polls (a half-finished download is never picked up).
- Pipeline failures are logged with the output tail and marked in state
  (no automatic retry loop).

## Support files

Per the library rule — *no generated media in this library* — this
folder holds only the watcher script and this README. The watcher's own
bookkeeping lives in its support home:

```
~/Documents/Media Projects/Gemini-Song-Pipeline/
├─ logs/runs.jsonl   one JSON record per event (arrival, route,
│                    pipeline start/result, output paths)
├─ state.json        processed-file registry (restart dedupe)
├─ staging/          scratch copies being processed (emptied after runs)
└─ watcher.lock      single-instance lock while running
```

## Start / stop

```
~/.ncs_visualizer_env/bin/python3 \
  "$HOME/Documents/AI Projects/AI-Video-Tools/song-pipeline/watch_songs.py"
```

- Foreground process: **Ctrl-C stops it.** No daemon; nothing keeps
  running after it exits.
- One-shot mode (process whatever is waiting, then exit): add `--once`.
- Always-on operation (launchd etc.) is intentionally **not** wired up
  yet — a separate step, with Andrew's go-ahead.

## Status

- Dec 4, 2026: built and smoke-tested end-to-end with 8-second clips —
  score route produced a finished score video in `Jazz+Other/`, EDM
  route produced a finished visualizer video in `EDM/`, an unprefixed
  file was logged + skipped, Temp originals untouched, and a restart
  (`--once`) reprocessed nothing. The generation half (driving
  gemini.google.com and saving downloads into Temp with the prefixes
  above) is the next step.
