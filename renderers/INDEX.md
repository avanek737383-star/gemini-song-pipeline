# Z4. Renders — Index

**The one canonical home for every standalone music-video renderer script
on this Mac.** Created December 4, 2026 by consolidating renderers that
were scattered across Antigravity scratch folders, the AI Video Tools
library, and the Swingin score-pipeline install. If a renderer isn't here,
it isn't a standalone renderer — see "Left in place" at the bottom.

Rules of the house:

- New or improved renderers land **here**, organized by render type.
- The Gemini song pipeline's watcher
  (`~/Documents/AI Projects/AI-Video-Tools/song-pipeline/watch_songs.py`)
  invokes the EDM and Score renderers **from this folder**.
- Generated videos never live here — outputs go to their project folders
  (e.g. `~/Documents/Z2. Output Videos/EDM` and `.../Jazz+Other`).

## Shared runtime

The visualizers (EDM-NCS, LoFi, Piano, Triple-Vision, Windows95-Country)
run on the shared venv **`~/.ncs_visualizer_env`** (Python 3.14; numpy,
PyCairo, Pillow) and encode with ffmpeg `h264_videotoolbox`:

```
~/.ncs_visualizer_env/bin/python <renderer>.py --help
```

The Score pipeline uses its own venv in its data home (see Score below).

---

## EDM-NCS/ — NCS-style circular-spectrum visualizer

Circular spectrum ring pulsing to the music, circular center album art,
synthesized gradient backdrop, floating particles, title/artist text.
Six color themes. Used for the "(NCS Visualizer)" YouTube videos.

| File | What it is |
|---|---|
| `render_ncs_video.py` | **The canonical renderer** (the one the song-pipeline watcher runs). Full CLI: `--audio --output --title --artist --center-art --bg --theme --fps`. |
| `render_ncs_video_shine_through.py` | Variant tuned for the track "Shine Through" (defaults baked in). |
| `render_ncs_video_focus_glow.py` | Variant tuned for the track "Focus Glow" (defaults baked in). |
| `render_ncs_video_static_bg.py` | Variant with a static background image and an expanded 8-theme set. |

Provenance: built by AGY (Antigravity) in a scratch folder and used for
four real videos ("Chasing the First Light", "Midsummer Peak", "Sunlight
on the Floor", "Toward the Zenith") before landing in the AI Video Tools
library on Dec 4, 2026, then here the same day. Three byte-identical
scratch duplicates of the canonical file were verified by hash and
trashed during the consolidation; the three variants above have unique
hashes and are kept as separate files on purpose.

Run:

```
~/.ncs_visualizer_env/bin/python "EDM-NCS/render_ncs_video.py" \
  --audio song.mp3 --output out.mp4 --title "Title" --artist "Artist" \
  --center-art cover.jpg --theme aurora
```

## LoFi/ — `render_lofi_video.py`

Waveform-style lofi visualizer (default title "Midnight Pages"). Full
CLI; **`--bg` (background image) is required**. Originally an Antigravity
scratch script.

## Piano/ — `render_piano_video.py`

Piano-focused visualizer (default title "Quiet Focus"). Full CLI.
Originally an Antigravity scratch script.

## Triple-Vision/ — `render_triple_vision.py`

NCS-style visualizer built for the track "Triple Vision". **No CLI** —
the `AUDIO` / `OUTPUT` / `COVER` constants at the top of the file are
edited per run (they originally pointed at files in `~/Downloads`).
Originally an Antigravity scratch script.

## Windows95-Country/ — `render_windows95_country.py`

Windows 95-themed visualizer for the track "Good Ol' Windows 95".
**No CLI** — paths/titles are constants at the top of the file.
Originally an Antigravity scratch script.

## Score/ — the sheet-music score pipeline (canonical scripts)

The full score-video pipeline: Demucs stem separation → Basic Pitch
transcription → MuseScore engraving → timing verification (≥99% of note
starts within 80 ms) → rendered score video with synced lyrics.

Entry point:

```
process_song_pipeline.py --genre "Jazz" -o <output_dir> <song_file>
```

**Data home:** the scripts are canonical here, but the pipeline's data
stays in **`~/Swingin_Sheet_Music_Videos`** — the venv, `projects/`,
`stems/`, `midi/`, `output_videos/`, and all song working files. The
scripts find it through the **`SCORE_PIPELINE_HOME`** environment
variable; when unset, `process_song_pipeline.py` defaults to its own
folder. The song-pipeline watcher sets
`SCORE_PIPELINE_HOME=~/Swingin_Sheet_Music_Videos` and runs the pipeline
with the data home's venv python. Run by hand the same way:

```
cd ~/Swingin_Sheet_Music_Videos
SCORE_PIPELINE_HOME=~/Swingin_Sheet_Music_Videos \
  ~/Swingin_Sheet_Music_Videos/venv/bin/python \
  "~/Documents/Z4. Renders/Score/process_song_pipeline.py" \
  --genre "Jazz" -o <output_dir> <song_file>
```

**Sibling file requirement:** `midi-import.xml` must sit next to
`process_song_pipeline.py` — the pipeline passes it to MuseScore for
MIDI-import quantization settings. It is in this folder; don't separate
them. (Its absence caused timing-verification failures during the move;
with it present, the Z4 copy passes the same gates as the old install.)

Hard-coded paths: the pipeline originally hard-coded
`BASE_DIR = "/Users/avanek/Swingin_Sheet_Music_Videos"` and ~20 sibling
scripts referenced the install path. All were rewritten on Dec 4, 2026
to derive paths from `SCORE_PIPELINE_HOME` or the script's own location.
Pristine pre-fix originals are backed up in
`~/score-pipeline-backup-2026-12-04/`.

**Known pre-existing bug — FIXED Dec 4, 2026** (not caused by the move —
reproduced with the unpatched original): single-part transcriptions
crashed in `get_melody_map` with an IndexError (`active_parts[-2]` was
evaluated before its length guard in `process_song_pipeline.py`).
The fix evaluates the guard first (`len(active_parts) > 2 and
pid == active_parts[-2]["id"]`), so a single-part song gets no bass
penalty instead of crashing; multi-part output is unchanged (verified
identical on 2/3/4-part cases plus an end-to-end watcher smoke render).
Pre-fix file: `process_song_pipeline.py.bak-2026-12-04-melodyfix`
alongside the script in Score/.

## Scam-Call/ — reference code (not a live pipeline)

`prepare_audio.py` and `render_videos.py` from the scam-call video work.
This is **reference / shared-core code**, kept for reuse — it is not
wired into any live pipeline. It lived in the AI Video Tools library
under `edm-pulse-renderer/reference/` until Dec 4, 2026.

---

## Left in place (deliberately not moved)

- **Session job scripts** in the Antigravity scratch folders
  (`render_edm_batch.py`, `batch_render.py`, `run_all_visualizers.py`,
  `run_focus_visualizers.py`, `run_batch.py`, `run_jazz_pipeline.py`):
  spent one-off job lists hard-coded to finished batches, not reusable
  renderers.
- **`~/ai-music-generator/render_visualizer_v5.py`** and
  **`render_video_album.py`**: one-offs hard-coded to the VX5600-Accolade
  Downloads album project (same class as `build_full_videos.py` and
  `render_and_merge.py` there) — they belong to that project, not to the
  shared renderer set.
- **Score pipeline data home** (`~/Swingin_Sheet_Music_Videos`): venv,
  project data, stems, MIDI, outputs, and working files stay put; only
  the scripts moved (see Score above). Its own `PIPELINE_NOTES.txt` and
  `YouTube_Upload_Kit.md` copies also stay there as working docs.

## Hash manifest (SHA-256, as consolidated Dec 4, 2026)

```
5724ebc193e9d70804845b2bb4eb69dcb9d0680af930051eb225044eedef785a  EDM-NCS/render_ncs_video.py
2e5c00d399e0a91b8c369b11652f772434f65c3a2cb5824c5b6f643137bc3aa6  EDM-NCS/render_ncs_video_focus_glow.py
9d3f6a9810e202c71f62868d310538ee48ce9ca3588491fa097f66348f3f3dfe  EDM-NCS/render_ncs_video_shine_through.py
d4abf32b438efb428caef4852646461f844c238027bb9db84646d05d71cb66b8  EDM-NCS/render_ncs_video_static_bg.py
3987af425e6332c9f96aa30aa00626e5563b4643d1adc9995a7e5a80084b5c0c  LoFi/render_lofi_video.py
2ca63af77f0632e08b0ce67fd33f62abf6fde007cc1b8696ee707b588f7eb5aa  Piano/render_piano_video.py
230786174c3c1f570f2ec90b89ce73662fb85ab52e63b0570b91e6961f4c5d1a  Triple-Vision/render_triple_vision.py
22df02aa84cde07c4f1971e9fbecbc507175c1299f9f7f28be08e2de67de41dd  Windows95-Country/render_windows95_country.py
9ee064d7c5a65a8d060433ade23257170cf4a84e0c4c4ed406ba32817a9d17d9  Scam-Call/prepare_audio.py
28a99f28a398940dd55aa6bd97b111c04896eeaa7c4dfe294777b775831a4aaa  Scam-Call/render_videos.py
b63ff937717e91c12d1bc8ebf0456b3d7c129e3b34cf7e203266291f1ea9b085  Score/create_instrumental_midi.py
cb6ea5d72ea6d545ac3dfa35a7d5e17341433a938c17eba30abb56721847143b  Score/create_widescreen_score.py
121b8243a94fad9d0e7f43f55bd89ca8a7141ddddef8038b484eebcbe7bf5525  Score/edit_compact_musicxml.py
b47114ffa75dfee0248ad88561da0bddc64857d24d4dd7871d241e5c3e3de173  Score/edit_musicxml.py
9b640ceabe25eb332e770bfe807ed0cb0657c1b56af3ad45e130e4f06543dfef  Score/process_song_pipeline.py
30d5de739f6d3819c44806005df5a6a4c4407588ee9471585c420d9c03e0a8a6  Score/render_all_parts.py
54dfbb9a143d67861679c8094018465146f5439b0602dde9fcfbfb4b35bee3fb  Score/render_compact_master.py
f795b2fb7e300db1a852db69486ef449d2d6381c0789f68e216eca526e8bc256  Score/render_ensemble_video.py
0b2a878ee0871ac338a4a6e42359c47411ce0d5e0002d84221e387d1790e393f  Score/render_final_clean_master.py
022eaaa855614a8a7d15e54ff9e5569548421b9a82868b6e7077d2c255831e80  Score/render_part_video.py
4327a78158670ba88df6dbe818b1f07fd2ab92246ba74996945fdfaead73bb05  Score/render_widescreen_master.py
628c6345b7eb30d6699f5a4ee5b4eb9baa12dd7dc916a1f66653ec56b416c0a6  Score/run_batch_all_jazz.py
f9d898b5a501739a554b1bfe96d8759b2a9ba4ac1eb2282acc8b7a3ca012a46e  Score/run_batch_in_house.py
a13436cba8faed38ca81c1094b02c3a198dc218904ddf9439a7a448bf7668a4d  Score/score_lyrics.py
eae8cd098e3d0a13287eaafb367b026ebf36a43530633f0c3299bd14d16dd1ee  Score/score_timing_check.py
c0c47ea353ff40a36ae219a71992bae76ec538d2a3ec8106f9a0d64d18e72acf  Score/test_ensemble_frame.py
17ed8d3fb6e5cd408d73d243d2413e8ff223813c3b0470e31528aadae96a0835  Score/test_flow_frame.py
97d0850766b96106a2621fe32cb16bb640a41d1676d0190bca85b3acb0ea2b4d  Score/test_frame.py
bbaed6ed76a246a606ee27f94f35b5e829fea885b65d43793918904fd62cd35f  Score/test_render_frame.py
cbc4c20f3bf30cff12dc06bfd686f9ef19cb823d9b38f9898c105d8c080f3858  Score/test_slide_frame.py
c3b970cc7b5702672daa94bdc5492433c64c31eaf1402cece439d6d0117e42b8  Score/test_strip_breaks.py
3f495eafcec7ceb895e52b6152ea17130bad0320d8f2da0150126f84c531c639  Score/test_trim_frame.py
fec0d66cf95072e961663e9b66967401f25b66bd86f6f8a055609f09ac06dca6  Score/test_trimmed_arrow.py
6f5f79522259053411cf0e7df232ef075b1bcc228643131c68506dffcac224cb  Score/PIPELINE_NOTES.txt
fc80a5f080fc3f49667c52c2875aad624911a7d58977b3d45a0f13f41dab9f9e  Score/midi-import.xml
```
