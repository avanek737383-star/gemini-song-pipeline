#!/usr/bin/env python3
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process_song_pipeline import process_song

MUSIC_DIR = "/Users/avanek/Documents/Mac Music/in-house music"
OUT_DIR = os.path.join(MUSIC_DIR, "video_out")
os.makedirs(OUT_DIR, exist_ok=True)

all_entries = sorted(os.listdir(MUSIC_DIR))
audio_extensions = {".mp3", ".opus", ".m4a", ".wav", ".flac", ".ogg", ".aac"}

songs_to_process = []
excluded_songs = []

for entry in all_entries:
    full_path = os.path.join(MUSIC_DIR, entry)
    if not os.path.isfile(full_path):
        continue
    ext = os.path.splitext(entry)[1].lower()
    if ext not in audio_extensions:
        continue

    # Exclusions:
    # 1. Any Lensko ones
    if "lensko" in entry.lower():
        excluded_songs.append((entry, "Lensko track"))
        continue

    # 2. The PictoChat Extended one
    if "pictochat" in entry.lower().replace(" ", "") and "extended" in entry.lower():
        excluded_songs.append((entry, "PictoChat Extended track"))
        continue

    songs_to_process.append(full_path)

print("=" * 80)
print(f"BATCH IN-HOUSE MUSIC PIPELINE RUNNER (DYNAMIC INSTRUMENT & TRUE BPM MODE)")
print(f"Source Folder:      {MUSIC_DIR}")
print(f"Destination Folder: {OUT_DIR}")
print(f"Total songs to process: {len(songs_to_process)}")
print("=" * 80)

print("\nSongs to be processed:")
for idx, s in enumerate(songs_to_process, 1):
    print(f"  {idx:2d}. {os.path.basename(s)}")

print("\nExcluded files:")
for s, reason in excluded_songs:
    print(f"  - {s} ({reason})")

print("\n" + "=" * 80)

for idx, song_path in enumerate(songs_to_process, 1):
    song_name = os.path.basename(song_path)
    song_stem = os.path.splitext(song_name)[0]
    safe_name = song_stem.replace(" ", "_").replace("'", "").replace(",", "")
    out_video = os.path.join(OUT_DIR, f"{safe_name}_Score_Master.mp4")

    if os.path.exists(out_video) and os.path.getmtime(out_video) > 1795610000:
        print(f"⏩ ALREADY RENDERED IN CURRENT RUN [{idx}/{len(songs_to_process)}] {song_name} (skipping)")
        continue

    t0 = time.time()
    print(f"\n{'='*80}\n[{idx}/{len(songs_to_process)}] STARTING DYNAMIC SCORE GENERATION: {song_name}\n{'='*80}")
    try:
        process_song(song_path, out_dir=OUT_DIR)
        elapsed = time.time() - t0
        print(f"✅ COMPLETED [{idx}/{len(songs_to_process)}] {song_name} in {elapsed:.1f}s")
    except Exception as e:
        print(f"❌ ERROR processing {song_name}: {e}")
        raise e

print("\n" + "=" * 80)
print(f"🎉 ALL {len(songs_to_process)} IN-HOUSE SONGS PROCESSED AND SAVED TO {OUT_DIR}!")
print("=" * 80)
