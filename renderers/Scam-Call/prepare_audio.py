import os, json, wave, subprocess, re, difflib
import numpy as np

PROJ = "/Users/avanek/Documents/Media Projects/Scam-Defense-Video-2026-12-01"
WORK = f"{PROJ}/work"
TIMELINE_DIR = f"{WORK}/timelines"
os.makedirs(TIMELINE_DIR, exist_ok=True)

FFMPEG = "/opt/homebrew/bin/ffmpeg"
WHISPER = "/opt/homebrew/bin/whisper-cli"
WHISPER_MODEL = "/Users/avanek/.cache/whisper/ggml-base.en.bin"

SOURCES = {
    "call1": f"{PROJ}/8057589348_call1_11-42AM_Dorothy.wav",
    "call2": f"{PROJ}/8057589348_call2_11-44AM_Evelyn.wav",
    "walter": f"{PROJ}/source_audio/blooper_walter_scam.wav",
    "harold": f"{PROJ}/source_audio/blooper_harold_1100.wav",
}

SHOT_0 = "/Users/avanek/.gemini/antigravity-cli/brain/f278e07f-7441-4d74-9973-0a0083b7e3fd/.user_uploaded/uploaded_media_0_1796161695436.jpg"
SHOT_7 = "/Users/avanek/.gemini/antigravity-cli/brain/f278e07f-7441-4d74-9973-0a0083b7e3fd/.user_uploaded/uploaded_media_7_1796161695436.jpg"

def load_stereo_wav(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        n = w.getnframes()
        raw = np.frombuffer(w.readframes(n), dtype=np.int16).reshape(-1, ch).astype(np.float64)
    return sr, raw

def rms_intervals(samples, sr, thresh=230, min_gap=0.45, pad=0.14):
    hop = int(sr * 0.02)
    active = []
    for i in range(0, len(samples) - hop + 1, hop):
        r = float(np.sqrt(np.mean(samples[i:i+hop] ** 2)))
        if r >= thresh:
            active.append((i / sr, (i + hop) / sr))
    if not active:
        return []
    merged = [list(active[0])]
    for s, e in active[1:]:
        if s - merged[-1][1] <= min_gap:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    dur = len(samples) / sr
    out = []
    for s, e in merged:
        if e - s >= 0.14:
            out.append((max(0.0, s - pad), min(dur, e + pad)))
    return out

def merge_union_intervals(ivs_a, ivs_b, max_gap=1.05):
    combined = sorted([(s, e) for s, e in ivs_a] + [(s, e) for s, e in ivs_b], key=lambda x: x[0])
    if not combined:
        return []
    blocks = [[combined[0][0], combined[0][1]]]
    for s, e in combined[1:]:
        if s - blocks[-1][1] <= max_gap:
            blocks[-1][1] = max(blocks[-1][1], e)
        else:
            blocks.append([s, e])
    return [(round(s, 3), round(e, 3)) for s, e in blocks]

def extract_segment_whisper_words(src_wav, ch, start_s, end_s, tag):
    dur = max(0.08, end_s - start_s)
    seg_wav = f"{WORK}/{tag}_c{ch}.wav"
    fade_out = max(0.0, dur - 0.02)
    af = f"pan=mono|c0=c{ch},afade=t=in:ss=0:d=0.02,afade=t=out:st={fade_out:.3f}:d=0.02"
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-ss", f"{start_s:.3f}", "-t", f"{dur:.3f}", "-i", src_wav, "-af", af, "-ar", "16000", seg_wav],
        check=True
    )
    out_base = f"{WORK}/{tag}_c{ch}"
    subprocess.run(
        [WHISPER, "-m", WHISPER_MODEL, "-f", seg_wav, "-ml", "1", "-ojf", "-of", out_base, "-np", "-nt"],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    with open(out_base + ".json") as f:
        data = json.load(f)
    tokens = []
    for item in data.get("transcription", []):
        txt = item.get("text", "")
        clean_chk = txt.strip().replace("[", "").replace("]", "")
        if not clean_chk or "BLANK_AUDIO" in clean_chk.upper() or txt.strip().startswith("[") or txt.strip().startswith("("):
            continue
        t0 = item["offsets"]["from"] / 1000.0
        t1 = item["offsets"]["to"] / 1000.0
        if re.match(r"^[,.;:!?'\")\]\-]+$", txt.strip()) and tokens:
            tokens[-1]["word"] += txt.strip()
            tokens[-1]["end"] = max(tokens[-1]["end"], min(dur, t1))
        elif tokens and not txt.startswith(" "):
            tokens[-1]["word"] += txt.strip()
            tokens[-1]["end"] = max(tokens[-1]["end"], min(dur, t1))
        else:
            tokens.append({"word": txt.strip(), "start": max(0.0, t0), "end": max(t0 + 0.06, min(dur, t1))})
    return tokens, seg_wav, dur

def align_hint_words(whisper_tokens, hint_text, seg_dur):
    """Sequence-align ground-truth words onto Whisper per-word timestamps so pauses never drift."""
    if not hint_text:
        return whisper_tokens
    hint_words = hint_text.strip().split()
    if not hint_words:
        return whisper_tokens
    if not whisper_tokens:
        step = seg_dur / len(hint_words)
        return [{"word": hw, "start": i * step, "end": (i + 1) * step} for i, hw in enumerate(hint_words)]

    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    wn = [norm(w["word"]) for w in whisper_tokens]
    hn = [norm(w) for w in hint_words]

    sm = difflib.SequenceMatcher(None, wn, hn)
    aligned = [None] * len(hint_words)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                wt = whisper_tokens[i1 + k]
                aligned[j1 + k] = {"word": hint_words[j1 + k], "start": wt["start"], "end": wt["end"]}
        elif tag == "replace":
            t_start = whisper_tokens[i1]["start"]
            t_end = whisper_tokens[i2 - 1]["end"]
            span = max(0.15, t_end - t_start)
            sub_words = hint_words[j1:j2]
            tot = sum(max(2, len(w)) for w in sub_words)
            cur = t_start
            for k, hw in enumerate(sub_words):
                wd = span * (max(2, len(hw)) / tot)
                aligned[j1 + k] = {"word": hw, "start": cur, "end": min(seg_dur, cur + wd)}
                cur += wd

    # Fill any inserted words locally between nearest anchors
    for j in range(len(aligned)):
        if aligned[j] is None:
            # find contiguous None span [j..j_end)
            j_end = j
            while j_end < len(aligned) and aligned[j_end] is None:
                j_end += 1
            t_left = aligned[j - 1]["end"] if j > 0 else whisper_tokens[0]["start"]
            t_right = aligned[j_end]["start"] if j_end < len(aligned) else whisper_tokens[-1]["end"]
            span = max(0.12 * (j_end - j), t_right - t_left)
            if t_right <= t_left:
                t_left = max(0.0, t_right - span)
            step = span / (j_end - j)
            for k in range(j, j_end):
                aligned[k] = {"word": hint_words[k], "start": t_left + (k - j) * step, "end": t_left + (k - j + 1) * step}

    # Ensure strictly monotonic non-overlapping starts/ends
    for i in range(1, len(aligned)):
        if aligned[i]["start"] < aligned[i - 1]["end"]:
            mid = (aligned[i]["start"] + aligned[i - 1]["end"]) / 2.0
            aligned[i - 1]["end"] = max(aligned[i - 1]["start"] + 0.04, mid)
            aligned[i]["start"] = aligned[i - 1]["end"]
            if aligned[i]["end"] <= aligned[i]["start"]:
                aligned[i]["end"] = min(seg_dur, aligned[i]["start"] + 0.08)
    return aligned

def synthesize_tada_chime(sr=44100):
    """Synthesize a bright, nostalgic Win95-style 'Ta-Da!' major-chord fanfare."""
    dur = 1.45
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    sig = np.zeros_like(t)

    def add_tone(start_s, len_s, freqs, amp=0.22):
        i0 = int(start_s * sr)
        n = int(len_s * sr)
        if i0 + n > len(t):
            n = len(t) - i0
        tt = np.linspace(0, n / sr, n, endpoint=False)
        env = np.minimum(1.0, tt / 0.012) * np.exp(-tt * (4.5 if len_s < 0.25 else 2.2))
        wave_sum = np.zeros_like(tt)
        for f in freqs:
            # Bright brass/synth harmonics + subtle chorus detune
            wave_sum += (
                0.60 * np.sin(2 * np.pi * f * tt)
                + 0.22 * np.sin(2 * np.pi * f * 2 * tt)
                + 0.12 * np.sin(2 * np.pi * f * 3 * tt)
                + 0.15 * np.sin(2 * np.pi * (f * 1.003) * tt)
            )
        sig[i0:i0 + n] += (wave_sum / max(1, len(freqs))) * env * amp

    # "Ta-" (G5 pickup) -> "-Da!" (C5-E5-G5-C6 bright major fanfare)
    add_tone(0.02, 0.14, [783.99], amp=0.35)
    add_tone(0.17, 1.25, [523.25, 659.25, 783.99, 1046.50], amp=0.55)
    stereo = np.stack([sig * 0.92, sig * 0.92], axis=1) * 28000.0
    return stereo

def assemble_stereo_timeline(timeline_items, out_wav_path, total_dur, fade_out_sec=1.1):
    sr = 44100
    total_samples = int(np.ceil(total_dur * sr))
    buf = np.zeros((total_samples, 2), dtype=np.float64)

    for idx, it in enumerate(timeline_items):
        if it["type"] == "audio":
            src = it["src_wav"]
            ss = it["src_start"]
            dur = it["src_end"] - it["src_start"]
            tmp = f"{WORK}/tmp_slice_{os.path.basename(out_wav_path)}_{idx}.wav"
            fade_out = max(0.0, dur - 0.03)
            af = (
                f"afade=t=in:ss=0:d=0.02,afade=t=out:st={fade_out:.3f}:d=0.03,"
                f"highpass=f=120,lowpass=f=3800,"
                f"pan=stereo|c0=0.80*c0+0.35*c1|c1=0.35*c0+0.80*c1"
            )
            subprocess.run(
                [FFMPEG, "-y", "-v", "error", "-ss", f"{ss:.3f}", "-t", f"{dur:.3f}", "-i", src, "-af", af, "-ar", str(sr), tmp],
                check=True
            )
            with wave.open(tmp, "rb") as w:
                s_raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, 2).astype(np.float64)
            pos = int(round(it["start"] * sr))
            end_pos = min(total_samples, pos + len(s_raw))
            buf[pos:end_pos] += s_raw[:end_pos - pos]
            os.remove(tmp)
        elif it["type"] == "card" and it.get("sfx") == "tada":
            tada = synthesize_tada_chime(sr)
            pos = int(round((it["start"] + 0.08) * sr))
            end_pos = min(total_samples, pos + len(tada))
            buf[pos:end_pos] += tada[:end_pos - pos] * 0.45

    peak = float(np.max(np.abs(buf)))
    if peak > 0:
        gain = min(3.2, 26000.0 / peak)
        buf = np.clip(buf * gain, -32767, 32767)

    # Apply smooth audio fade-out at the end of the video
    if fade_out_sec > 0:
        n_fade = min(total_samples, int(round(fade_out_sec * sr)))
        ramp = np.linspace(1.0, 0.0, n_fade)[:, None]
        buf[-n_fade:] *= ramp

    with wave.open(out_wav_path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(buf.astype(np.int16).tobytes())
    return total_samples / sr

def compute_channel_envelopes(timeline_items, total_dur, fps=30):
    n_frames = int(np.ceil(total_dur * fps))
    env0 = np.zeros(n_frames, dtype=np.float32)
    env1 = np.zeros(n_frames, dtype=np.float32)
    cache = {}
    for it in timeline_items:
        if it["type"] != "audio":
            continue
        p = it["src_wav"]
        if p not in cache:
            cache[p] = load_stereo_wav(p)
        sr, data = cache[p]
        ss_i = int(it["src_start"] * sr)
        ee_i = int(it["src_end"] * sr)
        seg = data[ss_i:ee_i]
        seg_dur = len(seg) / sr
        f_start = max(0, int(it["start"] * fps))
        f_end = min(n_frames, int(np.ceil((it["start"] + seg_dur) * fps)))
        for f in range(f_start, f_end):
            t_rel = (f / fps) - it["start"]
            i0 = max(0, int(t_rel * sr))
            i1 = min(len(seg), i0 + int(sr / fps))
            if i1 > i0:
                r0 = float(np.sqrt(np.mean(seg[i0:i1, 0] ** 2))) / 6500.0
                r1 = float(np.sqrt(np.mean(seg[i0:i1, 1] ** 2))) / 6500.0
                env0[f] = max(env0[f], min(1.0, r0))
                env1[f] = max(env1[f], min(1.0, r1))
    return env0.tolist(), env1.tolist()

def build_call_subtitles(source_key, src_start, src_end, timeline_offset, persona_name, tag, hint_turns=None):
    sr, data = load_stereo_wav(SOURCES[source_key])
    i0, i1 = int(src_start * sr), int(src_end * sr)
    sub = data[i0:i1]
    c0_ivs = rms_intervals(sub[:, 0], sr, thresh=260, min_gap=0.75, pad=0.10)
    c1_ivs = rms_intervals(sub[:, 1], sr, thresh=260, min_gap=0.75, pad=0.10)
    events = []
    for ch, ivs, speaker in [(0, c0_ivs, "SCAMMER"), (1, c1_ivs, persona_name.upper())]:
        merged_ivs = []
        for a, b in ivs:
            abs_a, abs_b = src_start + a, src_start + b
            h_idx = None
            if hint_turns:
                mid = (abs_a + abs_b) / 2.0
                for hi, (h_ch, ha, hb, _) in enumerate(hint_turns):
                    if h_ch == ch and ha <= mid <= hb:
                        h_idx = hi
                        break
                if h_idx is None:
                    continue
            if merged_ivs and h_idx is not None and merged_ivs[-1][2] == h_idx:
                merged_ivs[-1][1] = b
            else:
                merged_ivs.append([a, b, h_idx])
        for k, (a, b, h_idx) in enumerate(merged_ivs):
            abs_a = src_start + a
            abs_b = src_start + b
            tokens, _, dur = extract_segment_whisper_words(SOURCES[source_key], ch, abs_a, abs_b, f"{tag}_{k}")
            matched_hint = hint_turns[h_idx][3] if (hint_turns and h_idx is not None) else None
            if not tokens and not matched_hint:
                continue
            words = align_hint_words(tokens, matched_hint, dur) if matched_hint else tokens
            if not words:
                continue
            events.append({
                "speaker": speaker,
                "channel": ch,
                "start": round(timeline_offset + a, 3),
                "end": round(timeline_offset + b, 3),
                "words": [
                    {
                        "word": w["word"],
                        "start": round(timeline_offset + a + w["start"], 3),
                        "end": round(timeline_offset + a + w["end"], 3),
                    }
                    for w in words
                ],
            })
    events.sort(key=lambda x: x["start"])
    return events

CALL1_HINTS = [
    (0, 1.4, 7.0, "Thank you for calling customer service. You're talking to James. I'll help you."),
    (1, 8.3, 10.6, "Hmm... let me see here."),
    (1, 12.2, 15.5, "Could you explain how this refund works?"),
    (0, 17.7, 21.0, "Refund—you're calling for a refund?"),
    (1, 22.3, 24.7, "Hmm... let me see here."),
    (1, 25.1, 29.0, "The refund is for an App Store transaction."),
    (1, 39.2, 40.7, "Hello?"),
    (0, 48.5, 50.5, "Yes, I'm listening."),
    (1, 51.9, 54.3, "Hmm... let me see here."),
    (1, 54.7, 61.6, "I'm still trying to understand the refund message I received. Could you explain what happened?"),
]

CALL2_HINTS = [
    (0, 1.2, 6.2, "Thank you for calling Apple customer support. How can I help you today?"),
    (1, 8.0, 11.0, "Could you explain how this refund works?"),
    (0, 13.2, 14.6, "I'm sorry."),
    (1, 16.2, 18.3, "Hmm... let me see here."),
    (1, 19.6, 23.5, "No refund was issued for the message you received."),
    (0, 26.4, 32.5, "Okay, how can I help you, ma'am? What message did you receive?"),
    (1, 33.5, 36.6, "Could you explain how this refund works?"),
    (0, 40.0, 41.4, "I'm sorry."),
    (1, 42.7, 44.8, "Hmm... let me see here."),
    (1, 46.2, 53.7, "I'm still trying to understand the refund message I received. Could you explain what happens next?"),
    (0, 59.0, 63.4, "Okay... what message did you receive?"),
    (1, 64.7, 66.8, "Hmm... let me see here."),
    (1, 68.3, 74.7, "Could you say that another way? I want to understand the refund message I received."),
    (0, 77.7, 81.1, "Yes, what message did you receive, ma'am?"),
    (0, 81.2, 83.5, "Let me help you out with that."),
    (1, 85.0, 87.2, "Hmm... let me see here."),
    (1, 87.7, 94.1, "Could you say that another way? I want to understand the refund message I received."),
    (0, 97.7, 100.3, "What message did you receive, ma'am?"),
    (1, 101.8, 103.9, "Hmm... let me see here."),
    (0, 103.9, 104.8, "Hello?"),
    (1, 105.6, 107.1, "Hello?"),
    (0, 106.2, 111.5, "Help me out with the message. Yes, help me out with the message, please."),
    (1, 113.0, 115.1, "Hmm... let me see here."),
    (1, 115.8, 122.2, "Could you say that another way? I want to understand the refund message I received."),
    (0, 130.1, 131.2, "Recording."),
    (1, 132.6, 134.8, "Hmm... let me see here."),
    (1, 135.6, 142.0, "Could you say that another way? I want to understand the refund message I received."),
    (1, 152.7, 155.1, "Hello? Are you still there?"),
]

BLOOPER_HINTS = {
    "walter": [
        (0, 5.2, 11.7, "Hi, thank you for calling back. This is Leslie."),
        (1, 8.8, 10.5, "Hmm, let me..."),
        (1, 12.9, 15.0, "Hmm... let me see here."),
        (1, 15.5, 25.74, "I received a message about a property purchase scam claiming documents were misplaced and urging immediate action. What's your concern?"),
    ],
    "harold": [
        (0, 0.0, 2.7, "Hi, thanks for calling us back. This is May."),
        (1, 4.4, 6.6, "Hmm... let me see here."),
        (1, 8.2, 17.91, "You received a message about a property purchase with a $1,100 processing fee. Can you clarify the next step?"),
    ],
}

def make_condensed_blocks(source_key, max_silence=1.0, min_block_dur=0.55):
    sr, data = load_stereo_wav(SOURCES[source_key])
    ivs0 = rms_intervals(data[:, 0], sr, thresh=240, min_gap=0.50, pad=0.14)
    ivs1 = rms_intervals(data[:, 1], sr, thresh=240, min_gap=0.50, pad=0.14)
    blocks = merge_union_intervals(ivs0, ivs1, max_gap=max_silence)
    return [(a, b) for (a, b) in blocks if (b - a) >= min_block_dur]

# ==============================================================================
# VIDEO 1: 185s Apple Support Call + Dorothy Warm-Up + Win95 Ta-Da INACTIVE Outro
# ==============================================================================
def build_video1():
    timeline, subs = [], []
    t = 0.0
    timeline.append({"type": "card", "kind": "title", "start": t, "end": t + 3.2,
                     "title": "I KEPT FAKE APPLE SUPPORT TALKING FOR 3 MINUTES",
                     "subtitle": "Target: +1-805-758-9348  •  Before Their Number Shut Down"})
    t += 3.2

    c1_blocks = make_condensed_blocks("call1", max_silence=1.05, min_block_dur=0.55)
    for b_idx, (a, b) in enumerate(c1_blocks):
        dur = b - a
        timeline.append({
            "type": "audio", "source": "call1", "src_wav": SOURCES["call1"],
            "src_start": a, "src_end": b, "start": t, "end": t + dur,
            "persona": "Dorothy • Flo (UK)", "round": "ROUND 1 • WARM-UP (63s CALL)",
            "phone": "+1-805-758-9348", "real_clock_start": a
        })
        subs.extend(build_call_subtitles("call1", a, b, t, "Dorothy (AI)", f"v1_c1_{b_idx}", CALL1_HINTS))
        t += dur + 0.35
    t += 0.35  # Clean breath after Dorothy finishes Round 1

    timeline.append({"type": "card", "kind": "intermission", "start": t, "end": t + 2.3,
                     "title": "2 MINUTES LATER... ROUND 2",
                     "subtitle": "Evelyn Calls Back — And Traps Fake Apple Support for 3 Minutes"})
    t += 2.3

    c2_blocks = make_condensed_blocks("call2", max_silence=1.05, min_block_dur=0.55)
    for b_idx, (a, b) in enumerate(c2_blocks):
        dur = b - a
        timeline.append({
            "type": "audio", "source": "call2", "src_wav": SOURCES["call2"],
            "src_start": a, "src_end": b, "start": t, "end": t + dur,
            "persona": "Evelyn • Sandy (US)", "round": "ROUND 2 • HOME RUN (185s CALL)",
            "phone": "+1-805-758-9348", "real_clock_start": a
        })
        subs.extend(build_call_subtitles("call2", a, b, t, "Evelyn (AI)", f"v1_c2_{b_idx}", CALL2_HINTS))
        t += dur + 0.32
    t += 0.30

    timeline.append({
        "type": "card", "kind": "outro_inactive", "sfx": "tada", "start": t, "end": t + 5.2,
        "title": "NUMBER SHUT DOWN LATER THAT DAY",
        "subtitle": "+1-805-758-9348 • Apple Pay Refund • MOVED TO INACTIVE BIN",
        "screenshot": SHOT_0,
        "crop": [625, 492, 1176, 932]
    })
    t += 5.2

    wav_out = f"{WORK}/v1_master.wav"
    total_dur = assemble_stereo_timeline(timeline, wav_out, t, fade_out_sec=1.2)
    env0, env1 = compute_channel_envelopes(timeline, total_dur)
    with open(f"{TIMELINE_DIR}/v1.json", "w") as f:
        json.dump({"duration": total_dur, "fade_out": 1.2, "timeline": timeline, "subtitles": subs, "env0": env0, "env1": env1, "master_wav": wav_out}, f)
    print(f"V1 prepared: {total_dur:.2f}s, {len(subs)} subtitle turns")

# ==============================================================================
# VIDEO 2: Bloopers + Live Patch ONLY (no stale Apple call, Live Transcript crops only!)
# ==============================================================================
def build_video2():
    timeline, subs = [], []
    t = 0.0
    timeline.append({"type": "card", "kind": "title", "start": t, "end": t + 3.0,
                     "title": "WHEN MY AI ACCIDENTALLY ROASTED THE SCAMMERS",
                     "subtitle": "Today's Funniest AI Fails... And the Live Patch That Fixed Them"})
    t += 3.0

    # Walter (actual Leslie greeting 5.2->11.6 + Walter fail 12.9->25.74) + cropped Live Transcript ONLY
    for b_idx, (a, b) in enumerate([(5.2, 11.6), (12.9, 25.74)]):
        dur = b - a
        timeline.append({
            "type": "audio", "source": "walter", "src_wav": SOURCES["walter"],
            "src_start": a, "src_end": b, "start": t, "end": t + dur,
            "persona": "Walter • Eddy (UK)", "round": "FAIL #1 • LITERALLY SAID 'SCAM'",
            "phone": "REDACTED", "screenshot": SHOT_0, "crop": [24, 240, 1152, 468], "real_clock_start": a
        })
        subs.extend(build_call_subtitles("walter", a, b, t, "Walter (AI)", f"v2_w_{b_idx}", BLOOPER_HINTS["walter"]))
        t += dur + 0.30
    t += 0.25

    # Harold (100% un-cutoff audio!)
    for b_idx, (a, b) in enumerate([(0.0, 2.65), (4.45, 6.50), (8.25, 17.91)]):
        dur = b - a
        timeline.append({
            "type": "audio", "source": "harold", "src_wav": SOURCES["harold"],
            "src_start": a, "src_end": b, "start": t, "end": t + dur,
            "persona": "Harold • Reed (US)", "round": "FAIL #2 • INVENTED A '$1,100 FEE'",
            "phone": "REDACTED", "real_clock_start": a
        })
        subs.extend(build_call_subtitles("harold", a, b, t, "Harold (AI)", f"v2_h_{b_idx}", BLOOPER_HINTS["harold"]))
        t += dur + 0.28
    t += 0.25

    # Frank visual-only cropped Live Transcript card (no cut-off audio!)
    timeline.append({
        "type": "card", "kind": "transcript_showcase", "start": t, "end": t + 4.0,
        "title": "FAIL #3 • 'SCAMMERS' + 'ESCROW ACCOUNT' (14s HANGUP)",
        "subtitle": "Princess immediately hung up after Frank read the case label literally",
        "screenshot": SHOT_7, "crop": [54, 328, 1280, 560]
    })
    t += 4.0

    # Live Patch Card with vector checkmarks + fade out
    timeline.append({
        "type": "card", "kind": "patch", "sfx": "tada", "start": t, "end": t + 5.0,
        "title": "THE LIVE PATCH SHIPPED TODAY",
        "bullets": [
            "Stripped 'scam', 'scammers', 'fraud', 'fake' & Reddit tags from prompts",
            "Blocked invented $ fees, escrow/jail claims & 'You received' slips",
            "Added dial-tone detection + 15s caller silence auto-hangup",
            "Added one-shot carousel swipes & desktop-synced call counts"
        ]
    })
    t += 5.0

    wav_out = f"{WORK}/v2_master.wav"
    total_dur = assemble_stereo_timeline(timeline, wav_out, t, fade_out_sec=1.1)
    env0, env1 = compute_channel_envelopes(timeline, total_dur)
    with open(f"{TIMELINE_DIR}/v2.json", "w") as f:
        json.dump({"duration": total_dur, "fade_out": 1.1, "timeline": timeline, "subtitles": subs, "env0": env0, "env1": env1, "master_wav": wav_out}, f)
    print(f"V2 prepared: {total_dur:.2f}s, {len(subs)} subtitle turns")

# ==============================================================================
# VIDEO 3: Shorts / TikTok (1080x1920) — Tight Sync + Evelyn "Hello?" + Fade Out
# ==============================================================================
def build_video3():
    timeline, subs = [], []
    t = 0.0
    shorts_clips = [
        (1.45, 6.02, "HOOK • FAKE APPLE SUPPORT"),
        (8.10, 10.95, "HOOK • EVELYN ENTERS"),
        (59.30, 63.20, "LOOP 1 / 4 • SCAMMER ASKS"),
        (68.40, 74.60, "LOOP 1 / 4 • 'SAY THAT ANOTHER WAY?'"),
        (77.95, 83.35, "LOOP 2 / 4 • SCAMMER GETTING FRUSTRATED"),
        (87.80, 94.00, "LOOP 2 / 4 • 'SAY THAT ANOTHER WAY?'"),
        (97.85, 100.20, "LOOP 3 / 4 • BEGGING FOR THE MESSAGE"),
        (105.75, 111.30, "LOOP 3 / 4 • 'HELP ME OUT PLEASE'"),
        (115.95, 122.15, "LOOP 3 / 4 • 'SAY THAT ANOTHER WAY?'"),
        (130.20, 131.10, "LOOP 4 / 4 • 'RECORDING.'"),
        (135.70, 141.90, "LOOP 4 / 4 • STILL CALM AS A CUCUMBER"),
    ]
    for b_idx, (a, b, badge) in enumerate(shorts_clips):
        dur = b - a
        timeline.append({
            "type": "audio", "source": "call2", "src_wav": SOURCES["call2"],
            "src_start": a, "src_end": b, "start": t, "end": t + dur,
            "persona": "Evelyn (AI)", "round": badge,
            "phone": "+1-805-758-9348", "real_clock_start": a
        })
        subs.extend(build_call_subtitles("call2", a, b, t, "Evelyn (AI)", f"v3_sh_{b_idx}", CALL2_HINTS))
        t += dur + 0.22
    t += 0.90  # Clean room for end fade-out

    wav_out = f"{WORK}/v3_master.wav"
    total_dur = assemble_stereo_timeline(timeline, wav_out, t, fade_out_sec=1.0)
    env0, env1 = compute_channel_envelopes(timeline, total_dur)
    with open(f"{TIMELINE_DIR}/v3.json", "w") as f:
        json.dump({"duration": total_dur, "fade_out": 1.0, "timeline": timeline, "subtitles": subs, "env0": env0, "env1": env1, "master_wav": wav_out}, f)
    print(f"V3 prepared: {total_dur:.2f}s, {len(subs)} subtitle turns")

if __name__ == "__main__":
    build_video1()
    build_video2()
    build_video3()
