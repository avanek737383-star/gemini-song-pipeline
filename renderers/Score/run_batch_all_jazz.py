#!/usr/bin/env python3
import os
import sys
import glob
import time
from process_song_pipeline import process_song

SONGS_DIR = "/Users/avanek/Downloads/Songs_To_Process"
EDM_LIST = [
    "Borrowed_Daylight",
    "High_Noon_Horizon",
    "Midnight_Clockwork",
    "Midnight_Gambit",
    "Turning_Toward_the_Sun"
]

all_mp3s = sorted(glob.glob(os.path.join(SONGS_DIR, "*.mp3")))
jazz_songs = [f for f in all_mp3s if not any(edm in f for edm in EDM_LIST)]

print(f"Total jazz songs identified: {len(jazz_songs)}")
for idx, s in enumerate(jazz_songs, 1):
    print(f" {idx:2d}. {os.path.basename(s)}")

for idx, song_path in enumerate(jazz_songs, 1):
    song_name = os.path.basename(song_path)
    safe_name = os.path.splitext(song_name)[0].replace(" ", "_").replace("'", "").replace(",", "")
    out_master = os.path.join(SONGS_DIR, f"{safe_name}_Score_Master.mp4")

    # If it is Brass_Heels_And_Midnight_Air and was just rendered in the last 15 minutes, skip
    if safe_name == "Brass_Heels_And_Midnight_Air" and os.path.exists(out_master):
        age_s = time.time() - os.path.getmtime(out_master)
        if age_s < 900:
            print(f"\n⏩ [{idx}/{len(jazz_songs)}] {song_name} already freshly generated {age_s:.1f}s ago. Skipping.")
            continue

    t0 = time.time()
    print(f"\n{'='*75}\n[{idx}/{len(jazz_songs)}] STARTING: {song_name}\n{'='*75}")
    try:
        process_song(song_path)
        elapsed = time.time() - t0
        print(f"✅ COMPLETED [{idx}/{len(jazz_songs)}] {song_name} in {elapsed:.1f}s")
    except Exception as e:
        print(f"❌ ERROR processing {song_name}: {e}")
        raise e

print("\n🎉 ALL 13 JAZZ SONGS SUCCESSFULLY PROCESSED AND RENDERED!")
