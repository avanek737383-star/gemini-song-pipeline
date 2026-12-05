#!/usr/bin/env python3
import os
import sys
import glob
import math
import bisect
import wave
import subprocess
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
import mido
import librosa
import scipy.signal
from pathlib import Path
from score_lyrics import transcribe, inject
from score_timing_check import verify
CURRENT_CONFIG = {}
CURRENT_WORDS = []

# Data home for the venv, projects/ and output_videos/. Defaults to
# this script's own folder; SCORE_PIPELINE_HOME overrides it (the
# song-pipeline watcher sets it to ~/Swingin_Sheet_Music_Videos now
# that the scripts live in ~/Documents/Z4. Renders/Score/).
BASE_DIR = os.environ.get("SCORE_PIPELINE_HOME") or str(Path(__file__).resolve().parent)
VENV_BIN = os.path.join(BASE_DIR, "venv", "bin")
DEMUCS_BIN = os.path.join(VENV_BIN, "demucs")
BASIC_PITCH_BIN = os.path.join(VENV_BIN, "basic-pitch")
MSCORE_BIN = "/opt/homebrew/bin/mscore"
OUTPUT_DIR = os.path.join(BASE_DIR, "output_videos")
os.makedirs(OUTPUT_DIR, exist_ok=True)

LATIN_LYRICS = [
    "Audi", "famam", "illius,",
    "Solus", "in", "hostes", "ruit,", "et", "decimarit.",
    "Audi", "famam", "illius,",
    "Cucurrit", "quaeque", "tetigit", "destruens.",
    "Audi", "famam", "illius,",
    "Spes", "omnibus,", "mihi", "quoque.",
    "Terror", "omnibus,", "mihi", "quoque.",
    "Ille", "iuxta", "me.",
    "Memoriae", "proditum", "sit."
]

def run_cmd(cmd, desc):
    print(f"\n[STEP] {desc}...")
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if res.returncode != 0:
        print(f"Error in {desc}:\n{res.stdout}")
        raise RuntimeError(f"Command failed: {' '.join(cmd)}")
    return res.stdout

def detect_beat_grid(audio_path):
    print(f"[STEP] Detecting true tempo from {os.path.basename(audio_path)}...")
    y, sr = librosa.load(audio_path, sr=22050)
    duration = librosa.get_duration(y=y, sr=sr)
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
    raw_bpm = float(np.atleast_1d(tempo)[0])
    beat_times = librosa.frames_to_time(beats, sr=sr)

    bpm = raw_bpm
    while bpm < 75.0:
        bpm *= 2.0
    while bpm > 180.0:
        bpm /= 2.0
    if abs(bpm - round(bpm)) <= 0.75:
        bpm = float(round(bpm))

    print(f"✅ Primary BPM: {bpm:.1f} across {duration:.1f}s")
    return bpm, beat_times, duration

def transcribe_drums(drums_wav, out_midi_path, bpm):
    print(f"[STEP] Transcribing drums with multi-band transient detection from {drums_wav}...")
    y, sr = librosa.load(drums_wav, sr=22050)

    sos_kick = scipy.signal.butter(4, 150, "lp", fs=sr, output="sos")
    y_kick = scipy.signal.sosfilt(sos_kick, y)
    sos_snare = scipy.signal.butter(4, [200, 2500], "bp", fs=sr, output="sos")
    y_snare = scipy.signal.sosfilt(sos_snare, y)
    sos_hh = scipy.signal.butter(4, 4500, "hp", fs=sr, output="sos")
    y_hh = scipy.signal.sosfilt(sos_hh, y)

    kicks = librosa.onset.onset_detect(y=y_kick, sr=sr, hop_length=256, backtrack=True, units="time", delta=0.20)
    snares = librosa.onset.onset_detect(y=y_snare, sr=sr, hop_length=256, backtrack=True, units="time", delta=0.20)
    hhs = librosa.onset.onset_detect(y=y_hh, sr=sr, hop_length=256, backtrack=True, units="time", delta=0.15)

    events = []
    for t in kicks:
        events.append((float(t), 36, 100))
    for t in snares:
        events.append((float(t), 38, 90))
    for t in hhs:
        events.append((float(t), 42, 75))
    events.sort(key=lambda x: x[0])

    mid = mido.MidiFile(type=1, ticks_per_beat=220)
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage("track_name", name="Tempo Track", time=0))
    meta.append(mido.MetaMessage("set_tempo", tempo=int(round(60_000_000.0 / bpm)), time=0))
    meta.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, clocks_per_click=24, notated_32nd_notes_per_beat=8, time=0))
    mid.tracks.append(meta)

    dr_tr = mido.MidiTrack()
    dr_tr.append(mido.MetaMessage("track_name", name="Drums", time=0))

    ticks_per_sec = 220.0 * bpm / 60.0
    raw_msgs = []
    for (t, note, vel) in events:
        tick_on = int(round(t * ticks_per_sec))
        tick_off = tick_on + 30
        raw_msgs.append((tick_on, "note_on", note, vel))
        raw_msgs.append((tick_off, "note_off", note, 0))

    raw_msgs.sort(key=lambda x: (x[0], 0 if x[1] == "note_off" else 1))
    last_tick = 0
    for tick, mtype, note, vel in raw_msgs:
        dt = max(0, tick - last_tick)
        dr_tr.append(mido.Message(mtype, note=note, velocity=vel, channel=9, time=dt))
        last_tick = tick

    mid.tracks.append(dr_tr)
    mid.save(out_midi_path)
    print(f"✅ Transcribed drum MIDI ({len(raw_msgs)//2} hits) to {out_midi_path}")
    return len(raw_msgs) // 2

def get_note_count(midi_path):
    if not os.path.exists(midi_path):
        return 0
    try:
        mid = mido.MidiFile(midi_path)
        return sum(1 for tr in mid.tracks for m in tr if m.type == "note_on" and m.velocity > 0)
    except Exception:
        return 0

def classify_instruments(stem_subfolder, song_title, midi_dir, drum_hits):
    print(f"[STEP] Dynamically classifying instruments & timbre from stems...")
    title_lower = song_title.lower()
    
    stems_info = {}
    candidate_stems = ["bass.wav", "drums.wav", "guitar.wav", "other.wav", "piano.wav", "vocals.wav"]
    for s in candidate_stems:
        spath = os.path.join(stem_subfolder, s)
        if not os.path.exists(spath):
            continue
        try:
            y, sr = librosa.load(spath, sr=22050, duration=45.0)
            rms = float(np.sqrt(np.mean(y**2)))
            cent = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))
            flat = float(np.mean(librosa.feature.spectral_flatness(y=y)))
            stems_info[s] = {"rms": rms, "cent": cent, "flat": flat}
        except Exception as e:
            print(f"Warning analyzing {s}: {e}")
            stems_info[s] = {"rms": 0.0, "cent": 0.0, "flat": 0.0}

    active_parts = []
    is_metroid = "metroid" in title_lower or "brinstar" in title_lower
    is_lake_lapcat = "lake_lapcat" in title_lower or "bowser_s_fury" in title_lower or "plessie" in title_lower

    # 1. Vocals (Choir) - Exclude from Metroid Brinstar (which is instrumental)
    v_info = stems_info.get("vocals.wav", {})
    v_midi = os.path.join(midi_dir, "vocals_basic_pitch.mid")
    v_notes = get_note_count(v_midi)
    if not is_metroid and v_info.get("rms", 0) >= 0.015 and v_notes >= 20:
        is_lyric_track = ("destination" in title_lower or ("smash" in title_lower and "main" in title_lower and "theme" in title_lower and "instrumental" not in title_lower))
        active_parts.append({
            "key": "vocals",
            "stem": "vocals.wav",
            "name": "Choir / Vocals",
            "abbr": "Vo.",
            "program": 52,
            "midi": v_midi,
            "has_lyrics": is_lyric_track,
            "lyric_start_sec": 6.0 if "destination" in title_lower else 4.0
        })

    # 2. Other (Whistling for Lake Lapcat, Lead Synth for MK, Strings/Brass for Orchestral)
    o_info = stems_info.get("other.wav", {})
    o_midi = os.path.join(midi_dir, "other_basic_pitch.mid")
    o_notes = get_note_count(o_midi)
    if o_info.get("rms", 0) >= 0.012 and o_notes >= 10:
        if is_lake_lapcat:
            o_name = "Whistling & Melody"
            o_abbr = "Whistle"
            o_prog = 78 # GM Whistle
        elif o_info.get("flat", 0) > 0.008 or "rainbow" in title_lower:
            o_name = "Lead Synthesizer"
            o_abbr = "Synth"
            o_prog = 80 # Lead 1 Square
        elif o_info.get("cent", 0) > 2200 and "galaxy" not in title_lower:
            o_name = "Brass & Winds"
            o_abbr = "Brass"
            o_prog = 61
        else:
            o_name = "Violins & Strings"
            o_abbr = "Vln."
            o_prog = 48
        active_parts.append({
            "key": "other",
            "stem": "other.wav",
            "name": o_name,
            "abbr": o_abbr,
            "program": o_prog,
            "midi": o_midi,
            "has_lyrics": False
        })

    # 3. Guitar
    g_info = stems_info.get("guitar.wav", {})
    g_midi = os.path.join(midi_dir, "guitar_basic_pitch.mid")
    g_notes = get_note_count(g_midi)
    if g_info.get("rms", 0) >= 0.014 and g_notes >= 15:
        if g_info.get("flat", 0) > 0.015 or "rainbow" in title_lower or is_metroid:
            g_name = "Electric Guitar"
            g_abbr = "Gtr."
            g_prog = 29
        else:
            g_name = "Guitar"
            g_abbr = "Gtr."
            g_prog = 26
        active_parts.append({
            "key": "guitar",
            "stem": "guitar.wav",
            "name": g_name,
            "abbr": g_abbr,
            "program": g_prog,
            "midi": g_midi,
            "has_lyrics": False
        })

    # 4. Piano / Keyboards
    p_info = stems_info.get("piano.wav", {})
    p_midi = os.path.join(midi_dir, "piano_basic_pitch.mid")
    p_notes = get_note_count(p_midi)
    if p_info.get("rms", 0) >= 0.015 and p_notes >= 15:
        active_parts.append({
            "key": "piano",
            "stem": "piano.wav",
            "name": "Piano & Keyboards",
            "abbr": "Pno.",
            "program": 0,
            "midi": p_midi,
            "has_lyrics": False
        })

    # 5. Bass
    b_info = stems_info.get("bass.wav", {})
    b_midi = os.path.join(midi_dir, "bass_basic_pitch.mid")
    b_notes = get_note_count(b_midi)
    if b_info.get("rms", 0) >= 0.012 and b_notes >= 10:
        if (b_info.get("cent", 0) < 600 and b_info.get("flat", 0) > 0.005) or "rainbow" in title_lower or "underground" in title_lower:
            b_name = "Synth Bass"
            b_prog = 38
        else:
            b_name = "Bass"
            b_prog = 33
        active_parts.append({
            "key": "bass",
            "stem": "bass.wav",
            "name": b_name,
            "abbr": "Bass",
            "program": b_prog,
            "midi": b_midi,
            "has_lyrics": False
        })

    # 6. Drums / Percussion
    d_info = stems_info.get("drums.wav", {})
    d_midi = os.path.join(midi_dir, "drums_dyn.mid")
    if d_info.get("rms", 0) >= 0.014 and drum_hits >= 20:
        if d_info.get("cent", 0) < 1200 or "epic" in title_lower or "galaxy" in title_lower:
            d_name = "Timpani & Percussion"
            d_abbr = "Perc."
        else:
            d_name = "Drums & Percussion"
            d_abbr = "Dr."
        active_parts.append({
            "key": "drums",
            "stem": "drums.wav",
            "name": d_name,
            "abbr": d_abbr,
            "program": 0,
            "midi": d_midi,
            "is_drum": True,
            "has_lyrics": False
        })

    if len(active_parts) < 2:
        if not any(p["key"] == "other" for p in active_parts):
            active_parts.insert(0, {
                "key": "other", "stem": "other.wav", "name": "Melody", "abbr": "Mel.", "program": 80, "midi": o_midi, "has_lyrics": False
            })

    ch_idx = 0
    for idx, p in enumerate(active_parts, 1):
        p["id"] = f"P{idx}"
        if p.get("is_drum"):
            p["channel"] = 9
        else:
            p["channel"] = ch_idx if ch_idx != 9 else 10
            ch_idx += 1

    print(f"✅ Configured {len(active_parts)} dynamic parts:")
    for p in active_parts:
        print(f"   [{p['id']}] {p['name']} ({p['abbr']}) | MIDI: {os.path.basename(p['midi'])} (Ch {p['channel']})")

    return active_parts

def assemble_dynamic_score_midi(active_parts, beat_times, bpm, out_midi_path):
    print(f"[STEP] Assembling master MIDI aligned to tempo {bpm:.1f} BPM...")
    ticks_per_beat = 220
    ticks_per_sec = ticks_per_beat * bpm / 60.0

    merged = mido.MidiFile(type=1, ticks_per_beat=ticks_per_beat)
    meta_tr = mido.MidiTrack()
    meta_tr.append(mido.MetaMessage("track_name", name="Tempo Track", time=0))
    meta_tr.append(mido.MetaMessage("set_tempo", tempo=int(round(60_000_000.0 / bpm)), time=0))
    meta_tr.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, clocks_per_click=24, notated_32nd_notes_per_beat=8, time=0))

    # Keep constant tempo matching new_tick calculation so MIDI duration aligns 1:1 with audio
    merged.tracks.append(meta_tr)

    for part in active_parts:
        src_mid_path = part["midi"]
        tr = mido.MidiTrack()
        tr.append(mido.MetaMessage("track_name", name=part["name"], time=0))
        if not part.get("is_drum"):
            tr.append(mido.Message("program_change", program=part["program"], channel=part["channel"], time=0))

        if not os.path.exists(src_mid_path):
            continue

        src_mid = mido.MidiFile(src_mid_path)
        abs_events = []
        
        if part.get("is_drum"):
            curr_tick = 0
            for track in src_mid.tracks:
                curr_tick = 0
                for msg in track:
                    curr_tick += msg.time
                    if msg.type in ["note_on", "note_off"]:
                        abs_events.append((curr_tick, msg.type, msg.note, msg.velocity))
        else:
            curr_tick = 0
            for track in src_mid.tracks:
                curr_tick = 0
                for msg in track:
                    curr_tick += msg.time
                    if msg.type in ["note_on", "note_off"]:
                        t_sec = curr_tick / 440.0
                        new_tick = int(round(t_sec * ticks_per_sec))
                        abs_events.append((new_tick, msg.type, msg.note, msg.velocity))

        # Quantize note timing before import so MuseScore preserves the supplied
        # tempo/meter rather than treating transcription jitter as free performance.
        grid = ticks_per_beat // 4
        pending = {}
        quantized = []
        for tick, kind, note, velocity in sorted(abs_events):
            tick = int(round(tick / grid)) * grid
            if kind == "note_on" and velocity > 0:
                pending[note] = (tick, velocity)
            elif note in pending:
                onset, vel = pending.pop(note)
                end = max(tick, onset + grid)
                quantized.extend([(onset, "note_on", note, vel), (end, "note_off", note, 0)])
        abs_events = quantized
        abs_events.sort(key=lambda x: (x[0], 0 if x[1] == "note_off" else 1))
        last_t = 0
        for new_tick, mtype, note, vel in abs_events:
            dt = max(0, new_tick - last_t)
            tr.append(mido.Message(mtype, note=note, velocity=vel, channel=part["channel"], time=dt))
            last_t = new_tick

        merged.tracks.append(tr)

    merged.save(out_midi_path)
    print(f"✅ Saved clean master MIDI: {out_midi_path} (duration {merged.length:.2f}s)")
    return merged.length

def get_musicxml_total_quarters(root):
    part = root.find("part")
    if part is None:
        return 0.0
    divs = 10080.0
    beats = 4
    beat_type = 4
    total_q = 0.0
    for m in part.findall("measure"):
        d_el = m.find(".//divisions")
        if d_el is not None:
            divs = float(d_el.text)
        t_el = m.find(".//time")
        if t_el is not None:
            b = t_el.find("beats")
            bt = t_el.find("beat-type")
            if b is not None and bt is not None:
                beats = int(b.text)
                beat_type = int(bt.text)
        cur_q = 0.0
        max_q = 0.0
        for el in m:
            if el.tag == "note":
                if el.find("chord") is None:
                    dur_el = el.find("duration")
                    if dur_el is not None:
                        cur_q += float(dur_el.text) / divs
                        if cur_q > max_q:
                            max_q = cur_q
            elif el.tag == "forward":
                dur_el = el.find("duration")
                if dur_el is not None:
                    cur_q += float(dur_el.text) / divs
                    if cur_q > max_q:
                        max_q = cur_q
            elif el.tag == "backup":
                dur_el = el.find("duration")
                if dur_el is not None:
                    cur_q -= float(dur_el.text) / divs
        ts_q = beats * (4.0 / beat_type)
        total_q += max_q if max_q > 0 else ts_q
    return total_q

def format_dynamic_musicxml(raw_xml_path, out_xml_path, song_stem, active_parts, bpm, target_duration=None):
    print(f"[STEP] Formatting Widescreen 16:9 MusicXML (1 System per Page & Clean Lyrics)...")
    tree = ET.parse(raw_xml_path)
    root = tree.getroot()

    # Calibrate MusicXML tempo to actual audio/MIDI duration so MuseScore .mpos/.spos never drifts or truncates early
    effective_bpm = bpm
    if target_duration and target_duration > 0:
        total_q = get_musicxml_total_quarters(root)
        if total_q > 0:
            effective_bpm = (total_q * 60.0) / target_duration
            for snd in root.findall(".//sound[@tempo]"):
                snd.set("tempo", f"{effective_bpm:.4f}")
            for pm in root.findall(".//metronome/per-minute"):
                pm.text = str(int(round(effective_bpm)))
            print(f"✅ Calibrated score tempo: {effective_bpm:.2f} BPM ({total_q:.1f} quarters / {target_duration:.2f}s)")

    # Clean existing work and header elements so MuseScore does NOT print duplicate titles
    for w in list(root.findall("work")):
        root.remove(w)
    for ident in list(root.findall("identification")):
        root.remove(ident)
    for cr in list(root.findall("credit")):
        root.remove(cr)

    # Instrument labels in score-part
    part_labels = {p["id"]: (p["name"], p["abbr"]) for p in active_parts}
    part_list = root.find("part-list")
    if part_list is not None:
        for p in part_list.findall("score-part"):
            pid = p.get("id")
            if pid in part_labels:
                name_el = p.find("part-name")
                if name_el is None:
                    name_el = ET.SubElement(p, "part-name")
                name_el.text = part_labels[pid][0]

                abbr_el = p.find("part-abbreviation")
                if abbr_el is None:
                    abbr_el = ET.SubElement(p, "part-abbreviation")
                abbr_el.text = part_labels[pid][1]

    # Scaling calibrated for 1 system per 16:9 widescreen page
    num_p = len(active_parts)
    if num_p <= 2:
        mm_val = "4.2"
    elif num_p == 3:
        mm_val = "3.6"
    elif num_p == 4:
        mm_val = "3.2"
    elif num_p == 5:
        mm_val = "2.8"
    else:
        mm_val = "2.5"

    defaults = root.find("defaults")
    if defaults is None:
        defaults = ET.SubElement(root, "defaults")
    scaling = defaults.find("scaling")
    if scaling is None:
        scaling = ET.SubElement(defaults, "scaling")
    mm = scaling.find("millimeters")
    if mm is None:
        mm = ET.SubElement(scaling, "millimeters")
    mm.text = mm_val

    # Exact 16:9 Landscape: 2133 x 1200 tenths
    layout = defaults.find("page-layout")
    if layout is None:
        layout = ET.SubElement(defaults, "page-layout")
    pw = layout.find("page-width")
    if pw is None:
        pw = ET.SubElement(layout, "page-width")
    pw.text = "2133"
    ph = layout.find("page-height")
    if ph is None:
        ph = ET.SubElement(layout, "page-height")
    ph.text = "1200"

    for margins in list(layout.findall("page-margins")):
        layout.remove(margins)
    even_m = ET.SubElement(layout, "page-margins", type="both")
    for side, val in [("left-margin", "50"), ("right-margin", "50"), ("top-margin", "65"), ("bottom-margin", "45")]:
        el = ET.SubElement(even_m, side)
        el.text = val

    # Force 1 system per page: break every 4 measures
    for measure in root.findall(".//measure"):
        for pr in list(measure.findall("print")):
            if "new-page" in pr.attrib:
                del pr.attrib["new-page"]
            if "new-system" in pr.attrib:
                del pr.attrib["new-system"]

    parts = root.findall("part")
    if parts:
        primary_part = parts[0]
        p_measures = primary_part.findall("measure")
        for i, m in enumerate(p_measures):
            if i > 0 and i % (2 if CURRENT_WORDS else 4) == 0:
                pr = m.find("print")
                if pr is None:
                    pr = ET.Element("print")
                    m.insert(0, pr)
                pr.set("new-page", "yes")

    # Inject Latin choir lyrics for vocal parts (with strict entrance & division-accurate spacing)
    for part in active_parts:
        if part.get("has_lyrics"):
            pid = part["id"]
            start_sec = part.get("lyric_start_sec", 5.5)
            part_elem = root.find(f".//part[@id='{pid}']")
            if part_elem is not None:
                divs_elem = root.find(".//divisions")
                divisions = float(divs_elem.text) if divs_elem is not None else 5040.0
                sec_per_beat = 60.0 / effective_bpm if effective_bpm > 0 else 0.5

                lyric_idx = 0
                last_note_beat = -10.0
                curr_beat = 0.0

                for measure in part_elem.findall("measure"):
                    for note in measure.findall("note"):
                        dur_elem = note.find("duration")
                        dur = float(dur_elem.text) if dur_elem is not None else divisions
                        n_beats = dur / divisions

                        pitch = note.find("pitch")
                        rest = note.find("rest")
                        chord = note.find("chord")

                        if pitch is not None and rest is None and chord is None:
                            t_sec = curr_beat * sec_per_beat
                            if t_sec >= start_sec and (curr_beat - last_note_beat) >= 2.0 and n_beats >= 0.75:
                                text_val = LATIN_LYRICS[lyric_idx % len(LATIN_LYRICS)]
                                lyric_el = ET.SubElement(note, "lyric")
                                lyric_el.set("number", "1")
                                syl = ET.SubElement(lyric_el, "syllabic")
                                syl.text = "single"
                                txt = ET.SubElement(lyric_el, "text")
                                txt.text = text_val
                                lyric_idx += 1
                                last_note_beat = curr_beat

                        if chord is None:
                            curr_beat += n_beats

                print(f"✅ Injected {lyric_idx} cleanly spaced Latin choir lyrics into {part['name']} ({pid})")

    tree.write(out_xml_path, encoding="UTF-8", xml_declaration=True)
    print(f"✅ Formatted 16:9 MusicXML (1 system/page, scaling {mm_val}mm): {out_xml_path}")

def get_melody_map(xml_path, active_parts):
    tree_xml = ET.parse(xml_path)
    parts = {p.get('id'): p for p in tree_xml.getroot().findall('part')}
    step_to_semitone = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
    part_ids = [p["id"] for p in active_parts if not p.get("is_drum")]
    if not part_ids:
        part_ids = [active_parts[0]["id"]]

    def get_melody_for_measure(m_idx):
        scores = {}
        for pid in part_ids:
            if pid not in parts or len(parts[pid].findall('measure')) <= m_idx:
                scores[pid] = 0
                continue
            m = parts[pid].findall('measure')[m_idx]
            notes = []
            for n in m.findall('note'):
                if n.find('rest') is not None:
                    continue
                p = n.find('pitch')
                if p is not None:
                    step = p.find('step').text
                    octave = int(p.find('octave').text)
                    alter = int(p.find('alter').text) if p.find('alter') is not None else 0
                    notes.append(12 * (octave + 1) + step_to_semitone[step] + alter)
            if notes:
                lead_boost = 6 if pid == part_ids[0] else 0
                bass_penalty = -20 if len(active_parts) > 2 and pid == active_parts[-2]["id"] else 0
                scores[pid] = max(notes) + lead_boost + bass_penalty + min(len(notes), 8)
            else:
                scores[pid] = 0
        return max(scores, key=scores.get) if max(scores.values()) > 0 else part_ids[0]

    num_measures = len(parts[part_ids[0]].findall('measure')) if part_ids and part_ids[0] in parts else 0
    return [get_melody_for_measure(i) for i in range(num_measures)]

def process_song(audio_path, out_dir=None):
    filename = os.path.basename(audio_path)
    song_stem = os.path.splitext(filename)[0]
    safe_name = song_stem.replace(" ", "_").replace("'", "").replace(",", "")
    print(f"\n{'='*80}\nProcessing: {song_stem} ({audio_path})\nSafe Name: {safe_name}\n{'='*80}")

    song_work_dir = str(Path(out_dir) / "_work" / safe_name) if out_dir else os.path.join(BASE_DIR, "projects", safe_name)
    os.makedirs(song_work_dir, exist_ok=True)

    # 1. Stem separation with Demucs
    stems_dir = os.path.join(song_work_dir, "stems")
    stem_subfolder = os.path.join(stems_dir, "htdemucs_6s", song_stem)
    required_stems = ["bass.wav", "drums.wav", "guitar.wav", "other.wav", "piano.wav", "vocals.wav"]
    all_stems_exist = all(os.path.exists(os.path.join(stem_subfolder, s)) for s in required_stems)

    if not all_stems_exist:
        demucs_cmd = [DEMUCS_BIN, "-d", "mps", "-n", "htdemucs_6s", "-o", stems_dir, audio_path]
        run_cmd(demucs_cmd, f"Separating audio stems with Demucs (MPS)")
    else:
        print(f"✅ Stems already exist in {stem_subfolder}")

    # 2. Detect True BPM & Beat Grid
    bpm, beat_times, duration = detect_beat_grid(audio_path)

    # 3. Transcribe Melodic Stems to MIDI with Basic Pitch (CoreML)
    midi_dir = os.path.join(song_work_dir, "midi")
    os.makedirs(midi_dir, exist_ok=True)
    melodic_stems = ["bass.wav", "guitar.wav", "other.wav", "piano.wav", "vocals.wav"]
    needed_wavs = []
    for s_wav in melodic_stems:
        s_path = os.path.join(stem_subfolder, s_wav)
        s_base = os.path.splitext(s_wav)[0]
        expected_mid = os.path.join(midi_dir, f"{s_base}_basic_pitch.mid")
        if not os.path.exists(expected_mid):
            needed_wavs.append(s_path)

    if needed_wavs:
        bp_cmd = [BASIC_PITCH_BIN, "--model-serialization", "coreml", midi_dir] + needed_wavs + ["--save-midi"]
        run_cmd(bp_cmd, f"Transcribing melodic stems to MIDI with Basic Pitch (CoreML)")
    else:
        print(f"✅ Melodic MIDI files already exist in {midi_dir}")

    # Transcribe drums using multi-band onset detector with true BPM
    drums_wav = os.path.join(stem_subfolder, "drums.wav")
    drum_midi_path = os.path.join(midi_dir, "drums_dyn.mid")
    drum_hits = transcribe_drums(drums_wav, drum_midi_path, bpm)

    global CURRENT_WORDS
    lower_title = song_stem.lower()
    legacy_latin = "destination" in lower_title or ("smash" in lower_title and "main" in lower_title and "theme" in lower_title and "instrumental" not in lower_title)
    CURRENT_WORDS = [] if legacy_latin else transcribe(os.path.join(stem_subfolder, "vocals.wav"), Path(song_work_dir)/"lyrics")

    # 4. Classify Instruments & Active Parts
    active_parts = classify_instruments(stem_subfolder, song_stem, midi_dir, drum_hits)

    for p in active_parts:
        p["has_lyrics"] = legacy_latin and p.get("has_lyrics", False)
        if p["key"] == "vocals":
            p["name"] = "Vocals"; p["abbr"] = "Vo."
        if p["key"] == "other":
            p["name"] = "Additional Melody"; p["abbr"] = "Mel."
    if CURRENT_WORDS and not any(p["key"] == "vocals" for p in active_parts):
        active_parts.insert(0, dict(key="vocals", stem="vocals.wav", name="Vocals", abbr="Vo.", program=52, midi=os.path.join(midi_dir,"vocals_basic_pitch.mid"), has_lyrics=False))
    for idx, p in enumerate(active_parts):
        p["id"] = f"P{idx+1}"
        p["channel"] = 9 if p.get("is_drum") else idx if idx < 9 else idx+1

    # 5. Assemble Clean Master MIDI
    dyn_mid_path = os.path.join(song_work_dir, f"{safe_name}_dyn_ensemble.mid")
    midi_duration = assemble_dynamic_score_midi(active_parts, beat_times, bpm, dyn_mid_path)
    target_duration = midi_duration if (midi_duration > 0 and (duration - midi_duration) > 1.5) else duration

    # 6. Generate Raw MusicXML with MuseScore
    dyn_raw_xml_path = os.path.join(song_work_dir, f"{safe_name}_dyn_raw.musicxml")
    mscore_xml_cmd = [MSCORE_BIN, "-M", str(Path(__file__).with_name("midi-import.xml")), "-o", dyn_raw_xml_path, dyn_mid_path]
    run_cmd(mscore_xml_cmd, "Exporting raw MusicXML from master MIDI")

    raw_root = ET.parse(dyn_raw_xml_path).getroot()
    target_duration = get_musicxml_total_quarters(raw_root) * 60.0 / bpm

    # 7. Format MusicXML for 16:9 Widescreen (1 System per Page)
    dyn_freeflow_xml_path = os.path.join(song_work_dir, f"{safe_name}_dyn_freeflow.musicxml")
    format_dynamic_musicxml(dyn_raw_xml_path, dyn_freeflow_xml_path, song_stem, active_parts, bpm, target_duration=target_duration)

    tree = ET.parse(dyn_freeflow_xml_path)
    tempo = tree.getroot().find(".//sound[@tempo]")
    effective = float(tempo.get("tempo")) if tempo is not None else bpm
    inject(dyn_freeflow_xml_path, active_parts, CURRENT_WORDS, effective)
    import json
    Path(song_work_dir, "parts.json").write_text(json.dumps(active_parts, indent=2))

    playback_midi = os.path.join(song_work_dir, "score-playback.mid")
    run_cmd([MSCORE_BIN, "-o", playback_midi, dyn_freeflow_xml_path], "Verifying engraved note timing")
    verify(dyn_mid_path, playback_midi, os.path.join(song_work_dir, "timing-check.json"))

    # 8. Render Sheet Music Pages and Position Data with MuseScore (16:9 Widescreen at 150 DPI)
    page_prefix = os.path.join(song_work_dir, "dyn_page.png")
    mpos_path = os.path.join(song_work_dir, "dyn.mpos")
    spos_path = os.path.join(song_work_dir, "dyn.spos")

    for stale_page in Path(song_work_dir).glob("dyn_page-*.png"):
        stale_page.unlink()
    render_cmd = [MSCORE_BIN, "-r", "150", "-o", page_prefix, dyn_freeflow_xml_path]
    run_cmd(render_cmd, "Rendering 16:9 widescreen score pages with MuseScore (150 DPI)")
    run_cmd([MSCORE_BIN, "-o", mpos_path, dyn_freeflow_xml_path], "Exporting measure positions (.mpos)")
    run_cmd([MSCORE_BIN, "-o", spos_path, dyn_freeflow_xml_path], "Exporting segment positions (.spos)")

    # 9. Render Final Master Video
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        out_video_path = os.path.join(out_dir, f"{safe_name}_Score_Master.mp4")
    else:
        out_video_path = os.path.join(OUTPUT_DIR, f"{safe_name}_Score_Master.mp4")

    render_video(audio_path, dyn_freeflow_xml_path, mpos_path, spos_path, song_work_dir, stem_subfolder, out_video_path, active_parts, safe_name, target_duration=target_duration)
    return out_video_path

def render_video(master_audio, xml_path, mpos_path, spos_path, song_work_dir, stem_subfolder, out_video_path, active_parts, safe_name="Master", target_duration=None):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", master_audio]
    duration = float(subprocess.check_output(cmd).decode().strip())
    print(f"\n[VIDEO RENDER] Clean 16:9 Widescreen Master Score ({len(active_parts)} Parts) Aligned Video (Duration: {duration:.2f}s)...")

    melody_map = get_melody_map(xml_path, active_parts)
    print(f"Computed melody mapping for {len(melody_map)} measures.")

    page_imgs = []
    page_idx = 1
    while True:
        p_path = os.path.join(song_work_dir, f"dyn_page-{page_idx}.png")
        if not os.path.exists(p_path):
            break
        page_imgs.append(Image.open(p_path).convert("RGBA"))
        page_idx += 1
    print(f"Loaded {len(page_imgs)} widescreen score pages.")

    VW, VH = 1920, 1080
    FPS = 30
    total_frames = int(duration * FPS)
    orig_pw, orig_ph = page_imgs[0].size

    scale_x = VW / orig_pw
    scale_y = VH / orig_ph

    song_stem = os.path.splitext(os.path.basename(master_audio))[0]
    display_title = song_stem.replace('_', ' ').replace('-', '–')
    display_sub = CURRENT_CONFIG.get("genre", "Full Score")

    font_size = 36
    try:
        font_title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", font_size)
        font_sub = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 20)
    except Exception:
        font_title = font_sub = ImageFont.load_default()

    d_temp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bbox_t = d_temp.textbbox((0, 0), display_title, font=font_title)
    while (bbox_t[2] - bbox_t[0]) > 1200 and font_size > 18:
        font_size -= 2
        try:
            font_title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", font_size)
        except Exception:
            break
        bbox_t = d_temp.textbbox((0, 0), display_title, font=font_title)

    print(f"Pre-scaling pristine 16:9 pages to exact 1920x1080 full frame (Title font {font_size}pt)...")
    clean_pages = []
    for p_idx, p_img in enumerate(page_imgs):
        p_copy = p_img.copy()
        
        if p_idx > 0:
            draw_raw = ImageDraw.Draw(p_copy)
            draw_raw.rectangle([(0, 0), (orig_pw, int(orig_ph * 0.085))], fill=(255, 255, 255, 255))
        
        scaled = p_copy.resize((VW, VH), Image.Resampling.LANCZOS)
        
        # On Page 1 ONLY: draw the title and subtitle cleanly positioned above the staves
        if p_idx == 0:
            draw_scaled = ImageDraw.Draw(scaled)
            bbox_t = draw_scaled.textbbox((0, 0), display_title, font=font_title)
            t_w = bbox_t[2] - bbox_t[0]
            draw_scaled.text(((VW - t_w) // 2, 22), display_title, fill=(20, 20, 20, 255), font=font_title)

            bbox_s = draw_scaled.textbbox((0, 0), display_sub, font=font_sub)
            s_w = bbox_s[2] - bbox_s[0]
            draw_scaled.text((VW - s_w - 60, 32), display_sub, fill=(90, 90, 90, 255), font=font_sub)

        clean_pages.append(scaled)

    tree_m = ET.parse(mpos_path)
    root_m = tree_m.getroot()
    elements = root_m.find("elements").findall("element")
    events = root_m.find("events").findall("event")

    print("Snapping measure boundaries...")
    measure_list = []
    for p_idx in range(len(clean_pages)):
        p_els = [(i, el) for i, el in enumerate(elements) if int(el.get("page")) == p_idx]
        if not p_els:
            continue

        raw_y = float(p_els[0][1].get("y")) / 96.0
        raw_sy = float(p_els[0][1].get("sy")) / 96.0

        for idx, (m_i, el) in enumerate(p_els):
            raw_x = float(el.get("x")) / 96.0
            raw_sx = float(el.get("sx")) / 96.0

            pos = int(events[m_i].get("position"))
            if m_i + 1 < len(events):
                next_pos = int(events[m_i+1].get("position"))
            elif m_i > 0:
                next_pos = pos + (pos - int(events[m_i-1].get("position")))
            else:
                next_pos = pos + 1100

            measure_list.append({
                "idx": m_i,
                "page": p_idx,
                "start_pos": pos,
                "end_pos": next_pos,
                "x": raw_x * scale_x,
                "sx": raw_sx * scale_x,
                "y": raw_y * scale_y,
                "sy": raw_sy * scale_y,
                "mel": melody_map[m_i] if m_i < len(melody_map) else active_parts[0]["id"]
            })

    max_pos = measure_list[-1]["end_pos"] if measure_list else 1000
    score_duration_sec = target_duration if (target_duration and target_duration > 0) else duration
    time_scale = (max_pos / 1000.0) / score_duration_sec if score_duration_sec > 0 else 1.0
    print(f"Successfully snapped {len(measure_list)} measures. Max position: {max_pos} (time_scale={time_scale:.4f})")

    num_parts = len(active_parts)
    part_rel = {}
    has_drums = any(p.get("is_drum") for p in active_parts)
    if has_drums and num_parts > 1:
        drum_h = 0.09
        mel_h = (1.0 - drum_h) / (num_parts - 1)
        for i, p in enumerate(active_parts):
            pid = p["id"]
            if i == num_parts - 1:
                part_rel[pid] = (1.0 - drum_h, 1.0)
            else:
                part_rel[pid] = (i * mel_h, (i + 1) * mel_h)
    else:
        h = 1.0 / num_parts
        for i, p in enumerate(active_parts):
            part_rel[p["id"]] = (i * h, (i + 1) * h)

    tree_s = ET.parse(spos_path)
    root_s = tree_s.getroot()
    s_elements = {int(el.get("id")): el for el in root_s.find("elements").findall("element")}
    s_events = root_s.find("events").findall("event")

    page_segments = {}
    for ev in s_events:
        elid = int(ev.get("elid"))
        el = s_elements.get(elid)
        if el is None:
            continue
        p_idx = int(el.get("page"))
        pos = int(ev.get("position"))
        raw_x = float(el.get("x")) / 96.0
        raw_sx = float(el.get("sx")) / 96.0

        note_center_x = raw_x + raw_sx * 0.5
        vid_x = note_center_x * scale_x
        page_segments.setdefault(p_idx, []).append((pos, vid_x))

    page_time_bounds = {}
    for p_idx in range(len(clean_pages)):
        p_measures = [m for m in measure_list if m["page"] == p_idx]
        if p_measures:
            p_start_pos = p_measures[0]["start_pos"]
            p_end_pos = p_measures[-1]["end_pos"]
            page_time_bounds[p_idx] = {
                "start_t": (p_start_pos / 1000.0) / time_scale,
                "end_t": (p_end_pos / 1000.0) / time_scale,
                "measures": p_measures
            }
            barline_x = p_measures[-1]["x"] + p_measures[-1]["sx"]
            if p_idx in page_segments and len(page_segments[p_idx]) > 0:
                first_t, first_x = page_segments[p_idx][0]
                if first_t > p_start_pos:
                    page_segments[p_idx].insert(0, (p_start_pos, p_measures[0]["x"]))
                last_t, last_x = page_segments[p_idx][-1]
                if p_end_pos > last_t:
                    page_segments[p_idx].append((p_end_pos, barline_x))
            else:
                page_segments[p_idx] = [
                    (p_start_pos, p_measures[0]["x"]),
                    (p_end_pos, barline_x)
                ]

    def get_cursor_x_for_page(p_idx, pos_ms):
        pts = page_segments.get(p_idx)
        if not pts:
            return 0.0
        if pos_ms <= pts[0][0]:
            return pts[0][1]
        if pos_ms >= pts[-1][0]:
            return pts[-1][1]
        times = [pt[0] for pt in pts]
        idx = bisect.bisect_right(times, pos_ms) - 1
        t0, x0 = pts[idx]
        t1, x1 = pts[idx + 1]
        prog = (pos_ms - t0) / max(1.0, t1 - t0)
        return x0 + prog * (x1 - x0)

    audio_data = {}
    for p in active_parts:
        pid = p["id"]
        wpath = os.path.join(stem_subfolder, p["stem"])
        if os.path.exists(wpath):
            try:
                w = wave.open(wpath, "rb")
                sr = w.getframerate()
                ch = w.getnchannels()
                raw = w.readframes(w.getnframes())
                arr = np.frombuffer(raw, dtype=np.int16).reshape(-1, ch).astype(np.float32).mean(axis=1)
                audio_data[pid] = (arr, sr)
            except Exception as e:
                print(f"Warning reading {wpath}: {e}")

    mel_pids = [p["id"] for p in active_parts if not p.get("is_drum")]
    def get_best_part_segment(t0_ms, t1_ms, fallback="P1"):
        if not audio_data or not mel_pids:
            return fallback
        t0, t1 = t0_ms / 1000.0, t1_ms / 1000.0
        scores = {}
        for pid in mel_pids:
            if pid not in audio_data:
                continue
            arr, sr = audio_data[pid]
            i0 = max(0, int(t0 * sr))
            i1 = min(len(arr), int(t1 * sr))
            if i1 > i0:
                seg = arr[i0:i1]
                rms = np.sqrt(np.mean(seg**2))
                weight = 1.2 if pid == mel_pids[0] else 1.0
                scores[pid] = rms * weight
            else:
                scores[pid] = 0.0
        if scores and max(scores.values()) > 100.0:
            return max(scores, key=scores.get)
        return fallback

    print("Computing melody splices across all measures...")
    spliced_count = 0
    for m in measure_list:
        m_dur = m["end_pos"] - m["start_pos"]
        beat_dur = m_dur / 4.0
        m["splices"] = []

        sub_parts = []
        for b in range(4):
            s_t0 = m["start_pos"] + b * beat_dur
            s_t1 = s_t0 + beat_dur
            mel_part = get_best_part_segment(s_t0 / time_scale, s_t1 / time_scale, fallback=m["mel"])
            sub_parts.append(mel_part)

        if len(set(sub_parts)) > 1:
            spliced_count += 1

        slices = []
        cur_p = sub_parts[0]
        cur_b0 = 0
        for b in range(1, 4):
            if sub_parts[b] != cur_p:
                slices.append((cur_b0, b, cur_p))
                cur_p = sub_parts[b]
                cur_b0 = b
        slices.append((cur_b0, 4, cur_p))

        for (b0, b1, part) in slices:
            s_t0 = m["start_pos"] + b0 * beat_dur
            s_t1 = m["start_pos"] + b1 * beat_dur
            if b0 == 0:
                bx0 = m["x"]
            else:
                bx0 = get_cursor_x_for_page(m["page"], s_t0)
            if b1 == 4:
                bx1 = m["x"] + m["sx"]
            else:
                bx1 = get_cursor_x_for_page(m["page"], s_t1)
            
            bx0 = max(m["x"], min(m["x"] + m["sx"], bx0))
            bx1 = max(bx0 + 5.0, min(m["x"] + m["sx"], bx1))
            m["splices"].append((bx0, bx1, part, s_t0, s_t1))

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{VW}x{VH}",
        "-pix_fmt", "bgr24",
        "-r", str(FPS),
        "-i", "-",
        "-i", master_audio,
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "h264_videotoolbox",
        "-b:v", "8000k",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "256k",
        "-shortest",
        out_video_path
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    SYNC_OFFSET_MS = 65.0
    PAGE_TURN_DURATION = 0.35
    print(f"Beginning frame generation: {total_frames} frames (sync offset {SYNC_OFFSET_MS}ms)...")

    for frame_idx in range(total_frames):
        t = frame_idx / FPS
        curr_pos = ((t * 1000.0) + SYNC_OFFSET_MS) * time_scale

        active_m = measure_list[0]
        for m in measure_list:
            if m["start_pos"] <= curr_pos < m["end_pos"]:
                active_m = m
                break
            elif curr_pos >= m["end_pos"]:
                active_m = m

        curr_page = min(active_m["page"], len(clean_pages) - 1)
        next_page = min(curr_page + 1, len(clean_pages) - 1)

        p_bounds = page_time_bounds.get(curr_page)
        in_page_turn = False
        turn_progress = 0.0

        if p_bounds and next_page > curr_page:
            time_until_page_end = p_bounds["end_t"] - t
            if 0 <= time_until_page_end <= PAGE_TURN_DURATION:
                in_page_turn = True
                tau = 1.0 - (time_until_page_end / PAGE_TURN_DURATION)
                turn_progress = 0.5 * (1.0 - math.cos(math.pi * tau))

        frame = Image.new("RGBA", (VW, VH), (255, 255, 255, 255))

        if in_page_turn:
            slide_dist = 180
            p_out = clean_pages[curr_page].copy()
            out_alpha = int(255 * (1.0 - turn_progress))
            p_out.putalpha(out_alpha)
            out_x = -int(turn_progress * slide_dist)
            frame.paste(p_out, (out_x, 0), p_out)

            p_in = clean_pages[next_page].copy()
            in_alpha = int(255 * turn_progress)
            p_in.putalpha(in_alpha)
            in_x = int((1.0 - turn_progress) * slide_dist)
            frame.paste(p_in, (in_x, 0), p_in)
        else:
            frame.paste(clean_pages[curr_page], (0, 0))

        # Dynamic melody darkening with mid-measure splices
        draw_f = ImageDraw.Draw(frame)
        for (sbx0, sbx1, mel_part, s_t0, s_t1) in active_m["splices"]:
            if not (s_t0 <= curr_pos < s_t1 or (s_t1 >= active_m["end_pos"] and curr_pos >= s_t1)):
                continue

            if mel_part not in part_rel:
                continue

            py0 = int(active_m["y"] + part_rel[mel_part][0] * active_m["sy"])
            py1 = int(active_m["y"] + part_rel[mel_part][1] * active_m["sy"])
            cur_bx0 = sbx0
            cur_bx1 = sbx1
            if in_page_turn:
                cur_bx0 += -int(turn_progress * 180)
                cur_bx1 += -int(turn_progress * 180)

            box = (int(cur_bx0), py0, int(cur_bx1), py1)
            if box[2] > box[0] and box[3] > box[1]:
                draw_f.rectangle(box, outline=(215, 165, 0), width=3)

        # Giant Unified Arrow Assembly - note-accurate segment position
        cursor_x = get_cursor_x_for_page(curr_page, curr_pos)
        if in_page_turn:
            cursor_x += -int(turn_progress * 180)

        bar_top = max(10, active_m["y"] - 12)
        bar_bot = min(VH - 10, active_m["y"] + active_m["sy"] + 12)

        overlay = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)

        ov_draw.line([(cursor_x, bar_top), (cursor_x, bar_bot)], fill=(255, 45, 45, 230), width=4)
        ov_draw.line([(cursor_x - 1, bar_top), (cursor_x - 1, bar_bot)], fill=(255, 90, 90, 110), width=2)
        ov_draw.line([(cursor_x + 1, bar_top), (cursor_x + 1, bar_bot)], fill=(255, 90, 90, 110), width=2)

        arr_w = 28
        arr_h = 20
        p1_t = (cursor_x, bar_top + 10)
        p2_t = (cursor_x - arr_w // 2, bar_top - arr_h)
        p3_t = (cursor_x + arr_w // 2, bar_top - arr_h)
        ov_draw.polygon([p1_t, p2_t, p3_t], fill=(255, 35, 35, 255), outline=(255, 255, 255, 255))

        p1_b = (cursor_x, bar_bot - 10)
        p2_b = (cursor_x - arr_w // 2, bar_bot + arr_h)
        p3_b = (cursor_x + arr_w // 2, bar_bot + arr_h)
        ov_draw.polygon([p1_b, p2_b, p3_b], fill=(40, 210, 255, 255), outline=(255, 255, 255, 255))

        frame = Image.alpha_composite(frame, overlay)

        rgb_frame = frame.convert("RGB")
        bgr_bytes = np.array(rgb_frame)[:, :, ::-1].tobytes()
        proc.stdin.write(bgr_bytes)

        if frame_idx % 400 == 0:
            print(f"[{safe_name}] {frame_idx}/{total_frames} frames ({(frame_idx/total_frames)*100:.1f}%)")

    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"Video encoder failed: {proc.returncode}")
    print(f"✅ Finished: {out_video_path}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Process songs into sheet music videos.")
    parser.add_argument("audios", nargs="*", help="Audio files to process")
    parser.add_argument("-o", "--out-dir", default=None, help="Output directory for score videos")
    parser.add_argument("--genre", default="Full Score", help="Subtitle displayed on the score")
    args = parser.parse_args()

    CURRENT_CONFIG["genre"] = args.genre
    if args.audios:
        for audio in args.audios:
            process_song(os.path.abspath(audio), out_dir=args.out_dir)
    else:
        parser.print_help()
