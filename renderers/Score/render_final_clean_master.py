import os
import sys
import math
import subprocess
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image, ImageDraw, ImageOps

def get_melody_map(xml_path):
    tree_xml = ET.parse(xml_path)
    parts = {p.get('id'): p for p in tree_xml.getroot().findall('part')}
    step_to_semitone = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}

    def get_melody_for_measure(m_idx):
        scores = {}
        for pid in ['P1', 'P2', 'P3', 'P4']:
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
                lead_boost = 6 if pid == 'P1' else 0
                bass_penalty = -20 if pid == 'P4' else 0
                scores[pid] = max(notes) + lead_boost + bass_penalty + min(len(notes), 8)
            else:
                scores[pid] = 0
        return max(scores, key=scores.get)

    num_measures = len(parts['P1'].findall('measure'))
    return [get_melody_for_measure(i) for i in range(num_measures)]

def render_final_clean():
    base_dir = os.environ.get("SCORE_PIPELINE_HOME", os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
    output_dir = os.path.join(base_dir, "output_videos")
    os.makedirs(output_dir, exist_ok=True)

    master_audio = os.path.expanduser("~/Downloads/Swingin' in the Moonlight, 2.mp3")
    mpos_path = os.path.join(base_dir, "flow.mpos")
    xml_path = os.path.join(base_dir, "ensemble_freeflow.musicxml")
    out_video_path = os.path.join(output_dir, "Swingin_Moonlight_2_Master_Clean.mp4")

    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", master_audio]
    duration = float(subprocess.check_output(cmd).decode().strip())
    print(f"Rendering Clean Master Score with Dynamic Inverted Melody (Duration: {duration:.2f}s)...")

    # 1. Compute melody track per measure
    melody_map = get_melody_map(xml_path)
    print(f"Computed melody mapping for {len(melody_map)} measures.")

    # 2. Load 24 pages
    page_imgs = []
    page_idx = 1
    while True:
        p_path = os.path.join(base_dir, f"flow_page-{page_idx}.png")
        if not os.path.exists(p_path):
            break
        page_imgs.append(Image.open(p_path).convert("RGBA"))
        page_idx += 1
    print(f"Loaded {len(page_imgs)} score pages.")

    VW, VH = 1920, 1080
    FPS = 30
    total_frames = int(duration * FPS)
    orig_pw, orig_ph = page_imgs[0].size

    page_crop_params = {}
    clean_pages = []

    print("Cleaning running headers, calibrating bottom padding, and pre-scaling pristine white pages...")
    for p_idx, p_img in enumerate(page_imgs):
        p_copy = p_img.copy()
        if p_idx == 0:
            crop_y0, crop_y1 = 0, orig_ph
        else:
            # Erase any running header text in the top 55 pixels completely
            draw = ImageDraw.Draw(p_copy)
            draw.rectangle([(0, 0), (orig_pw, 55)], fill=(255, 255, 255, 255))
            crop_y0, crop_y1 = 48, 725

        crop_h = crop_y1 - crop_y0
        cropped = p_copy.crop((0, crop_y0, orig_pw, crop_y1))
        scaled = cropped.resize((VW, VH), Image.Resampling.LANCZOS)
        clean_pages.append(scaled)
        page_crop_params[p_idx] = {
            "crop_y0": crop_y0,
            "crop_h": crop_h,
            "scale_x": VW / orig_pw,
            "scale_y": VH / crop_h
        }

    # 3. Parse mpos and snap all measure barlines perfectly
    tree_m = ET.parse(mpos_path)
    root_m = tree_m.getroot()
    elements = root_m.find("elements").findall("element")
    events = root_m.find("events").findall("event")

    print("Snapping measure boundaries to exact printed barlines and opening clefs...")
    measure_list = []
    for p_idx in range(len(clean_pages)):
        p_raw = Image.open(os.path.join(base_dir, f"flow_page-{p_idx+1}.png")).convert("L")
        arr = np.array(p_raw)
        p_els = [(i, el) for i, el in enumerate(elements) if int(el.get("page")) == p_idx]
        if not p_els:
            continue

        raw_y = float(p_els[0][1].get("y")) / 96.0
        raw_sy = float(p_els[0][1].get("sy")) / 96.0
        y_top = int(raw_y)
        y_bot = int(raw_y + raw_sy)
        ink = (arr[y_top:y_bot, :] < 140).sum(axis=0)

        params = page_crop_params[p_idx]

        # Initial barline:
        # Page 1 starts after the 4/4 time signature (x=194)
        # Page 2+ starts at opening staff bracket line (x=52..56) before clef so the entire clef is cleanly included
        if p_idx == 0:
            staff_start = 194.0
        else:
            cands = np.where(ink[48:65] > 40)[0] + 48
            staff_start = float(cands[0]) if len(cands) > 0 else 52.0

        prev_x = staff_start
        for idx, (m_i, el) in enumerate(p_els):
            raw_x = float(el.get("x")) / 96.0
            raw_sx = float(el.get("sx")) / 96.0
            raw_end = raw_x + raw_sx

            # If last measure on page, snap to page right barline (near 1325..1332)
            if idx == len(p_els) - 1:
                r_cands = np.where(ink[1320:1335] > 40)[0] + 1320
                barline_end = float(r_cands[0]) if len(r_cands) > 0 else 1328.0
            else:
                w0 = max(0, int(raw_end - 14))
                w1 = min(arr.shape[1], int(raw_end + 14))
                sub_ink = ink[w0:w1]
                if len(sub_ink) > 0 and sub_ink.max() > 30:
                    barline_end = float(w0 + np.argmax(sub_ink))
                else:
                    barline_end = raw_end

            pos = int(events[m_i].get("position"))
            next_pos = int(events[m_i+1].get("position")) if m_i + 1 < len(events) else pos + 1100

            measure_list.append({
                "idx": m_i,
                "page": p_idx,
                "start_pos": pos,
                "end_pos": next_pos,
                "x": prev_x * params["scale_x"],
                "sx": (barline_end - prev_x) * params["scale_x"],
                "y": (raw_y - params["crop_y0"]) * params["scale_y"],
                "sy": raw_sy * params["scale_y"],
                "mel": melody_map[m_i] if m_i < len(melody_map) else "P1"
            })
            prev_x = barline_end

    max_pos = measure_list[-1]["end_pos"]
    print(f"Successfully snapped {len(measure_list)} measures. Max position: {max_pos}")

    # Relative vertical boundaries for the 4 instrument parts:
    part_rel = {
        "P1": (0.000, 0.255), # Brass & Winds
        "P2": (0.255, 0.565), # Guitar
        "P3": (0.565, 0.880), # Piano
        "P4": (0.880, 1.000)  # Bass
    }

    page_time_bounds = {}
    for p_idx in range(len(clean_pages)):
        p_measures = [m for m in measure_list if m["page"] == p_idx]
        if p_measures:
            p_start_pos = p_measures[0]["start_pos"]
            p_end_pos = p_measures[-1]["end_pos"]
            page_time_bounds[p_idx] = {
                "start_t": (p_start_pos / max_pos) * duration,
                "end_t": (p_end_pos / max_pos) * duration,
                "measures": p_measures
            }

    # 4. Launch FFmpeg hardware-accelerated pipeline
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{VW}x{VH}",
        "-pix_fmt", "bgr24",
        "-r", str(FPS),
        "-i", "-",
        "-i", master_audio,
        "-c:v", "h264_videotoolbox",
        "-b:v", "8000k",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "256k",
        "-shortest",
        out_video_path
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    PAGE_TURN_DURATION = 0.35
    print(f"Beginning frame generation: {total_frames} frames (dynamic melody darkening, disappears when done)...")

    for frame_idx in range(total_frames):
        t = frame_idx / FPS
        curr_pos = (t / duration) * max_pos

        active_m = measure_list[0]
        for m in measure_list:
            if m["start_pos"] <= curr_pos < m["end_pos"]:
                active_m = m
                break
            elif curr_pos >= m["end_pos"]:
                active_m = m

        curr_page = min(active_m["page"], len(clean_pages) - 1)
        next_page = min(curr_page + 1, len(clean_pages) - 1)

        m_prog = (curr_pos - active_m["start_pos"]) / max(1.0, active_m["end_pos"] - active_m["start_pos"])
        m_prog = max(0.0, min(1.0, m_prog))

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

        # DYNAMIC MELODY INVERSION: ONLY DARKEN AS PLAYED, DISAPPEARS WHEN DONE!
        mel_part = active_m["mel"]
        py0 = int(active_m["y"] + part_rel[mel_part][0] * active_m["sy"])
        py1 = int(active_m["y"] + part_rel[mel_part][1] * active_m["sy"])
        bx0 = int(active_m["x"])
        bx1 = int(active_m["x"] + active_m["sx"])
        if in_page_turn:
            bx0 += -int(turn_progress * 180)
            bx1 += -int(turn_progress * 180)

        box = (bx0, py0, bx1, py1)
        crop = frame.crop(box)
        frame.paste(ImageOps.invert(crop.convert("RGB")), box)

        # Active glowing gold frame around the darkened melody section
        draw_f = ImageDraw.Draw(frame)
        draw_f.rectangle(box, outline=(255, 215, 0), width=3)

        # Giant Unified Arrow Assembly
        cursor_x = active_m["x"] + m_prog * active_m["sx"]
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
            print(f"[Master] {frame_idx}/{total_frames} frames ({(frame_idx/total_frames)*100:.1f}%)")

    proc.stdin.close()
    proc.wait()
    print(f"✅ Successfully rendered Clean Master Video: {out_video_path}")

if __name__ == "__main__":
    render_final_clean()
