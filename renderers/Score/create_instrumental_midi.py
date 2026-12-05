import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import mido

# True instrumental parts (NO vocals)
parts = [
    ("Brass & Winds", f"{_DATA_HOME}/midi/other_basic_pitch.mid", 0, 61), # Brass
    ("Guitar", f"{_DATA_HOME}/midi/guitar_basic_pitch.mid", 1, 26),     # Electric Jazz Guitar
    ("Piano", f"{_DATA_HOME}/midi/piano_basic_pitch.mid", 2, 0),       # Acoustic Grand Piano
    ("Bass", f"{_DATA_HOME}/midi/bass_basic_pitch.mid", 3, 33)         # Electric Bass
]

merged = mido.MidiFile(type=1, ticks_per_beat=220)

meta_tr = mido.MidiTrack()
meta_tr.append(mido.MetaMessage("track_name", name="Tempo Track", time=0))
meta_tr.append(mido.MetaMessage("set_tempo", tempo=500000, time=0)) # 120 BPM
merged.tracks.append(meta_tr)

for name, path, channel, program in parts:
    src_mid = mido.MidiFile(path)
    new_tr = mido.MidiTrack()
    new_tr.append(mido.MetaMessage("track_name", name=name, time=0))
    new_tr.append(mido.Message("program_change", program=program, channel=channel, time=0))
    
    for tr in src_mid.tracks:
        for msg in tr:
            if not msg.is_meta:
                new_msg = msg.copy(channel=channel)
                new_tr.append(new_msg)
    merged.tracks.append(new_tr)

merged.save(f"{_DATA_HOME}/ensemble_no_vocals.mid")
print(f"Saved {_DATA_HOME}/ensemble_no_vocals.mid with 4 instrumental tracks")
