import os
import sys
import math
import subprocess
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image, ImageDraw, ImageFont

def render_widescreen():
    base_dir = os.environ.get("SCORE_PIPELINE_HOME", os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
    output_dir = os.path.join(base_dir, "output_videos")
    os.makedirs(output_dir, exist_ok=True)

    master_audio = os.path.expanduser("~/Downloads/Swingin' in the Moonlight, 2.mp3")
    mpos_path = os.path.join(base_dir, "wide_clean.mpos")
    out_video_path = os.path.join(output_dir, "Swingin_Moonlight_2_Full_Ensemble_Widescreen.mp4")

    # Get duration
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", master_audio]
    duration = float(subprocess.check_output(cmd).decode().strip())
    print(f"Rendering Full Frame Widescreen Master Score (Duration: {duration:.2f}s)...")

    # Load wide pages (1754 x 987)
    page_imgs = []
    page_idx = 1
    while True:
        p_path = os.path.join(base_dir, f"wide_clean_page-{page_idx}.png")
        if not os.path.exists(p_path):
            break
        page_imgs.append(Image.open(p_path).convert("RGBA"))
        page_idx += 1
    print(f"Loaded {len(page_imgs)} widescreen score pages.")

    # Video Setup: Exact 1920x1080 Full Screen
    VW, VH = 1920, 1080
    FPS = 30
    total_frames = int(duration * FPS)

    orig_pw, orig_ph = page_imgs[0].size
    scale_x = VW / orig_pw # ~1.0946
    scale_y = VH / orig_ph # ~1.0942

    print(f"Pre-scaling all {len(page_imgs)} pages to exact 1920x1080 full frame...")
    scaled_pages = [p.resize((VW, VH), Image.Resampling.LANCZOS) for p in page_imgs]

    # Parse wide_clean.mpos
    # 150 DPI: 96 internal units per pixel
    tree_m = ET.parse(mpos_path)
    root_m = tree_m.getroot()
    m_elements = {}
    for el in root_m.find("elements").findall("element"):
        eid = int(el.get("id"))
        m_elements[eid] = {
            "x": (float(el.get("x")) / 96.0) * scale_x,
            "y": (float(el.get("y")) / 96.0) * scale_y,
            "sx": (float(el.get("sx")) / 96.0) * scale_x,
            "sy": (float(el.get("sy")) / 96.0) * scale_y,
            "page": int(el.get("page"))
        }

    measure_list = []
    m_events = root_m.find("events").findall("event")
    for i, ev in enumerate(m_events):
        eid = int(ev.get("elid"))
        pos = int(ev.get("position"))
        next_pos = int(m_events[i+1].get("position")) if i + 1 < len(m_events) else pos + 1100
        mel = m_elements[eid]
        measure_list.append({
            "idx": i + 1,
            "start_pos": pos,
            "end_pos": next_pos,
            "page": mel["page"],
            "x": mel["x"],
            "y": mel["y"],
            "sx": mel["sx"],
            "sy": mel["sy"]
        })

    max_pos = measure_list[-1]["end_pos"]
    print(f"Parsed {len(measure_list)} measures. Max position: {max_pos}")

    # Build page time bounds
    page_time_bounds = {}
    for p_idx in range(len(scaled_pages)):
        p_measures = [m for m in measure_list if m["page"] == p_idx]
        if p_measures:
            p_start_pos = p_measures[0]["start_pos"]
            p_end_pos = p_measures[-1]["end_pos"]
            page_time_bounds[p_idx] = {
                "start_t": (p_start_pos / max_pos) * duration,
                "end_t": (p_end_pos / max_pos) * duration,
                "measures": p_measures
            }

    # Font for floating sleek HUD pill
    try:
        font_hud = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
    except:
        font_hud = ImageFont.load_default()

    # Launch FFmpeg process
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

    PAGE_TURN_DURATION = 0.35 # seconds

    print(f"Beginning frame generation: {total_frames} frames...")

    for frame_idx in range(total_frames):
        t = frame_idx / FPS
        curr_pos = (t / duration) * max_pos

        # Find active measure
        active_m = measure_list[0]
        for m in measure_list:
            if m["start_pos"] <= curr_pos < m["end_pos"]:
                active_m = m
                break
            elif curr_pos >= m["end_pos"]:
                active_m = m

        curr_page = min(active_m["page"], len(scaled_pages) - 1)
        next_page = min(curr_page + 1, len(scaled_pages) - 1)

        # Measure progression
        m_prog = (curr_pos - active_m["start_pos"]) / max(1.0, active_m["end_pos"] - active_m["start_pos"])
        m_prog = max(0.0, min(1.0, m_prog))

        # Check for page turn transition
        p_bounds = page_time_bounds.get(curr_page)
        in_page_turn = False
        turn_progress = 0.0

        if p_bounds and next_page > curr_page:
            time_until_page_end = p_bounds["end_t"] - t
            if 0 <= time_until_page_end <= PAGE_TURN_DURATION:
                in_page_turn = True
                tau = 1.0 - (time_until_page_end / PAGE_TURN_DURATION) # 0 to 1
                # Smooth cosine S-curve easing
                turn_progress = 0.5 * (1.0 - math.cos(math.pi * tau))

        # Render Page Background with smooth slide-fade transition
        frame = Image.new("RGBA", (VW, VH), (255, 255, 255, 255))

        if in_page_turn:
            slide_dist = 180 # pixels to slide
            # Outgoing page slides left and fades
            p_out = scaled_pages[curr_page].copy()
            out_alpha = int(255 * (1.0 - turn_progress))
            p_out.putalpha(out_alpha)
            out_x = -int(turn_progress * slide_dist)
            frame.paste(p_out, (out_x, 0), p_out)

            # Incoming page slides in from right and fades in
            p_in = scaled_pages[next_page].copy()
            in_alpha = int(255 * turn_progress)
            p_in.putalpha(in_alpha)
            in_x = int((1.0 - turn_progress) * slide_dist)
            frame.paste(p_in, (in_x, 0), p_in)
        else:
            frame.paste(scaled_pages[curr_page], (0, 0))

        # Giant Unified Arrow Assembly coordinates
        cursor_x = active_m["x"] + m_prog * active_m["sx"]
        if in_page_turn:
            cursor_x += -int(turn_progress * 180)

        # Full system vertical span
        bar_top = max(15, active_m["y"] - 12)
        bar_bot = min(VH - 15, active_m["y"] + active_m["sy"] + 12)

        overlay = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)

        # Main solid glowing column
        ov_draw.line([(cursor_x, bar_top), (cursor_x, bar_bot)], fill=(255, 45, 45, 230), width=4)
        ov_draw.line([(cursor_x - 1, bar_top), (cursor_x - 1, bar_bot)], fill=(255, 90, 90, 110), width=2)
        ov_draw.line([(cursor_x + 1, bar_top), (cursor_x + 1, bar_bot)], fill=(255, 90, 90, 110), width=2)

        # Giant Top Arrow (▼) pointing down through all parts
        arr_w = 30
        arr_h = 22
        p1_t = (cursor_x, bar_top + 10)
        p2_t = (cursor_x - arr_w // 2, bar_top - arr_h)
        p3_t = (cursor_x + arr_w // 2, bar_top - arr_h)
        ov_draw.polygon([p1_t, p2_t, p3_t], fill=(255, 35, 35, 255), outline=(255, 255, 255, 255))

        # Giant Bottom Arrow (▲) pointing up through all parts
        p1_b = (cursor_x, bar_bot - 10)
        p2_b = (cursor_x - arr_w // 2, bar_bot + arr_h)
        p3_b = (cursor_x + arr_w // 2, bar_bot + arr_h)
        ov_draw.polygon([p1_b, p2_b, p3_b], fill=(40, 210, 255, 255), outline=(255, 255, 255, 255))

        # Floating Sleek HUD pill (top right)
        mins = int(t) // 60
        secs = int(t) % 60
        tot_m = int(duration) // 60
        tot_s = int(duration) % 60
        hud_text = f"Measure {active_m['idx']}/{len(measure_list)}  •  {mins:02d}:{secs:02d}/{tot_m:02d}:{tot_s:02d}"

        # Draw semi-transparent dark pill background in top right
        pill_w, pill_h = 320, 36
        pill_x = VW - pill_w - 25
        pill_y = 20
        ov_draw.rounded_rectangle([(pill_x, pill_y), (pill_x + pill_w, pill_y + pill_h)], radius=18, fill=(20, 24, 32, 210), outline=(60, 75, 100, 200), width=1)
        ov_draw.text((pill_x + 24, pill_y + 8), hud_text, fill=(210, 225, 245, 240), font=font_hud)

        frame = Image.alpha_composite(frame, overlay)

        # Write to FFmpeg
        rgb_frame = frame.convert("RGB")
        bgr_bytes = np.array(rgb_frame)[:, :, ::-1].tobytes()
        proc.stdin.write(bgr_bytes)

        if frame_idx % 400 == 0:
            print(f"[Widescreen Master] {frame_idx}/{total_frames} frames ({(frame_idx/total_frames)*100:.1f}%)")

    proc.stdin.close()
    proc.wait()
    print(f"✅ Successfully rendered Fullscreen Widescreen Master Video: {out_video_path}")

if __name__ == "__main__":
    render_widescreen()
