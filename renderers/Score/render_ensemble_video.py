import os
import sys
import subprocess
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image, ImageDraw, ImageFont

def render_ensemble():
    base_dir = os.environ.get("SCORE_PIPELINE_HOME", os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
    output_dir = os.path.join(base_dir, "output_videos")
    os.makedirs(output_dir, exist_ok=True)

    master_audio = os.path.expanduser("~/Downloads/Swingin' in the Moonlight, 2.mp3")
    mpos_path = os.path.join(base_dir, "ensemble.mpos")
    out_video_path = os.path.join(output_dir, "Swingin_Moonlight_2_Full_Ensemble_Master.mp4")

    # Audio duration
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", master_audio]
    duration = float(subprocess.check_output(cmd).decode().strip())
    print(f"Rendering Full Ensemble Conductor Video (Duration: {duration:.2f}s)...")

    # Load rendered ensemble pages (150 DPI: 1275 x 1650)
    page_imgs = []
    page_idx = 1
    while True:
        p_path = os.path.join(base_dir, f"ensemble_page-{page_idx}.png")
        if not os.path.exists(p_path):
            break
        page_imgs.append(Image.open(p_path).convert("RGBA"))
        page_idx += 1
    print(f"Loaded {len(page_imgs)} ensemble score pages.")

    # Parse ensemble.mpos
    # Note: at 150 DPI, 1 inch = 14400 internal units -> 14400 / 150 = 96.0 internal units per pixel!
    tree_m = ET.parse(mpos_path)
    root_m = tree_m.getroot()
    m_elements = {}
    for el in root_m.find("elements").findall("element"):
        eid = int(el.get("id"))
        m_elements[eid] = {
            "x": float(el.get("x")) / 96.0,
            "y": float(el.get("y")) / 96.0,
            "sx": float(el.get("sx")) / 96.0,
            "sy": float(el.get("sy")) / 96.0,
            "page": int(el.get("page"))
        }

    measure_list = []
    m_events = root_m.find("events").findall("event")
    for i, ev in enumerate(m_events):
        eid = int(ev.get("elid"))
        pos = int(ev.get("position"))
        next_pos = int(m_events[i+1].get("position")) if i + 1 < len(m_events) else pos + 1782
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

    print(f"Parsed {len(measure_list)} ensemble measures.")

    # Video Setup (1080p widescreen)
    VW, VH = 1920, 1080
    HEADER_H = 90
    FPS = 30
    total_frames = int(duration * FPS)

    # Scale ensemble page so the tall system fits nicely in 950px vertical height:
    # Page is 1275 x 1650. Scale by factor ~0.58 so height is ~955px, width is ~740px.
    scale = 955.0 / 1650.0
    scaled_pw = int(1275 * scale)
    scaled_ph = int(1650 * scale)
    page_x = (VW - scaled_pw) // 2
    page_y = HEADER_H + 15

    # Fonts
    try:
        font_title = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 30)
        font_sub = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 19)
        font_badge = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 18)
    except:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()
        font_badge = ImageFont.load_default()

    # Pre-render Header
    header_img = Image.new("RGBA", (VW, HEADER_H), (16, 18, 22, 255))
    h_draw = ImageDraw.Draw(header_img)
    h_draw.line([(0, HEADER_H - 1), (VW, HEADER_H - 1)], fill=(50, 55, 70, 255), width=2)
    h_draw.text((45, 16), "Swingin' in the Moonlight — Master Ensemble Score", fill=(255, 255, 255, 255), font=font_title)

    badge_w, badge_h = 290, 38
    bx0, by0 = VW - badge_w - 45, 26
    h_draw.rounded_rectangle([(bx0, by0), (bx0 + badge_w, by0 + badge_h)], radius=6, fill=(35, 45, 70, 255), outline=(75, 120, 210, 255), width=1)
    h_draw.text((bx0 + 16, by0 + 8), "ALL PARTS MERGED & SYNCED", fill=(130, 190, 255, 255), font=font_badge)

    # Launch FFmpeg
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
        "-b:v", "7000k",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "256k",
        "-shortest",
        out_video_path
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    # Cache pre-scaled pages
    print("Pre-scaling ensemble pages for real-time rendering performance...")
    scaled_pages = [p.resize((scaled_pw, scaled_ph), Image.Resampling.LANCZOS) for p in page_imgs]

    ticks_per_sec = 891.0
    print(f"Beginning frame generation: {total_frames} frames...")

    for frame_idx in range(total_frames):
        t = frame_idx / FPS
        curr_pos = t * ticks_per_sec

        # Find active measure
        active_m = measure_list[0]
        for m in measure_list:
            if m["start_pos"] <= curr_pos < m["end_pos"]:
                active_m = m
                break
            elif curr_pos >= m["end_pos"]:
                active_m = m

        m_page = min(active_m["page"], len(scaled_pages) - 1)
        m_prog = (curr_pos - active_m["start_pos"]) / max(1.0, active_m["end_pos"] - active_m["start_pos"])
        m_prog = max(0.0, min(1.0, m_prog))

        # Base Frame
        frame = Image.new("RGBA", (VW, VH), (22, 24, 30, 255))
        # Paste scaled sheet music page
        frame.paste(scaled_pages[m_page], (page_x, page_y))

        # Scaled measure coordinates
        m_x_scaled = page_x + active_m["x"] * scale
        m_y_scaled = page_y + active_m["y"] * scale
        m_sx_scaled = active_m["sx"] * scale
        m_sy_scaled = active_m["sy"] * scale

        # Unified Giant Cursor (Bar + Top Arrow + Bottom Arrow moving as ONE)
        bar_x = m_x_scaled + m_prog * m_sx_scaled
        bar_top = m_y_scaled - 15
        bar_bot = m_y_scaled + m_sy_scaled + 15

        overlay = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)

        # 1. Main vertical glowing column
        ov_draw.line([(bar_x, bar_top), (bar_x, bar_bot)], fill=(255, 50, 50, 220), width=4)
        # Soft outer glow
        ov_draw.line([(bar_x - 1, bar_top), (bar_x - 1, bar_bot)], fill=(255, 100, 100, 100), width=2)
        ov_draw.line([(bar_x + 1, bar_top), (bar_x + 1, bar_bot)], fill=(255, 100, 100, 100), width=2)

        # 2. Giant Top Arrow (▼) pointing down through all parts
        arr_w = 28
        arr_h = 20
        p1_t = (bar_x, bar_top + 10)
        p2_t = (bar_x - arr_w // 2, bar_top - arr_h)
        p3_t = (bar_x + arr_w // 2, bar_top - arr_h)
        ov_draw.polygon([p1_t, p2_t, p3_t], fill=(255, 45, 45, 255), outline=(255, 255, 255, 255))

        # 3. Giant Bottom Arrow (▲) pointing up through all parts
        p1_b = (bar_x, bar_bot - 10)
        p2_b = (bar_x - arr_w // 2, bar_bot + arr_h)
        p3_b = (bar_x + arr_w // 2, bar_bot + arr_h)
        ov_draw.polygon([p1_b, p2_b, p3_b], fill=(45, 215, 255, 255), outline=(255, 255, 255, 255))

        frame = Image.alpha_composite(frame, overlay)

        # Header
        frame.paste(header_img, (0, 0))
        h_dyn = ImageDraw.Draw(frame)
        mins = int(t) // 60
        secs = int(t) % 60
        tot_m = int(duration) // 60
        tot_s = int(duration) % 60
        sub_text = f"Vocals • Brass & Winds • Guitar • Piano • Bass  |  Measure {active_m['idx']} / {len(measure_list)}  |  {mins:02d}:{secs:02d} / {tot_m:02d}:{tot_s:02d}"
        h_dyn.text((45, 56), sub_text, fill=(160, 175, 195, 255), font=font_sub)

        # Write to FFmpeg
        rgb_frame = frame.convert("RGB")
        bgr_bytes = np.array(rgb_frame)[:, :, ::-1].tobytes()
        proc.stdin.write(bgr_bytes)

        if frame_idx % 400 == 0:
            print(f"[Ensemble Master] {frame_idx}/{total_frames} frames ({(frame_idx/total_frames)*100:.1f}%)")

    proc.stdin.close()
    proc.wait()
    print(f"✅ Successfully rendered Full Ensemble Master Video: {out_video_path}")

if __name__ == "__main__":
    render_ensemble()
