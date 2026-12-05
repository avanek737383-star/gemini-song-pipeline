import os
import sys
import math
import subprocess
import xml.etree.ElementTree as ET
import numpy as np
from PIL import Image, ImageDraw, ImageFont

def render_part(part_name, display_title="Swingin' in the Moonlight", part_display_name="Piano"):
    base_dir = os.environ.get("SCORE_PIPELINE_HOME", os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
    stems_dir = os.path.join(base_dir, "stems/htdemucs_6s/Swingin' in the Moonlight, 2")
    midi_dir = os.path.join(base_dir, "midi")
    output_dir = os.path.join(base_dir, "output_videos")
    os.makedirs(output_dir, exist_ok=True)

    audio_path = os.path.join(stems_dir, f"{part_name}.wav")
    mpos_path = os.path.join(base_dir, f"{part_name}.mpos")
    spos_path = os.path.join(base_dir, f"{part_name}.spos")
    out_video_path = os.path.join(output_dir, f"Swingin_Moonlight_2_{part_name.capitalize()}.mp4")

    if not os.path.exists(audio_path):
        print(f"Error: audio not found: {audio_path}")
        return
    if not os.path.exists(mpos_path):
        print(f"Error: mpos not found: {mpos_path}")
        return

    # Get audio duration via ffprobe
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_path]
    duration = float(subprocess.check_output(cmd).decode().strip())
    print(f"Rendering {part_display_name} Video (Duration: {duration:.2f}s)...")

    # Load rendered page images
    page_imgs = []
    page_idx = 1
    while True:
        p_path = os.path.join(base_dir, f"{part_name}_page-{page_idx}.png")
        if not os.path.exists(p_path):
            break
        page_imgs.append(Image.open(p_path).convert("RGBA"))
        page_idx += 1
    print(f"Loaded {len(page_imgs)} sheet music pages.")

    # Parse mpos (measures)
    tree_m = ET.parse(mpos_path)
    root_m = tree_m.getroot()
    m_elements = {}
    for el in root_m.find("elements").findall("element"):
        eid = int(el.get("id"))
        m_elements[eid] = {
            "x": float(el.get("x")) / 72.0,
            "y": float(el.get("y")) / 72.0,
            "sx": float(el.get("sx")) / 72.0,
            "sy": float(el.get("sy")) / 72.0,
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

    # Parse spos (note events)
    tree_s = ET.parse(spos_path)
    root_s = tree_s.getroot()
    s_elements = {}
    for el in root_s.find("elements").findall("element"):
        eid = int(el.get("id"))
        s_elements[eid] = {
            "x": float(el.get("x")) / 72.0,
            "y": float(el.get("y")) / 72.0,
            "sx": float(el.get("sx")) / 72.0,
            "sy": float(el.get("sy")) / 72.0,
            "page": int(el.get("page"))
        }

    note_list = []
    s_events = root_s.find("events").findall("event")
    for ev in s_events:
        eid = int(ev.get("elid"))
        pos = int(ev.get("position"))
        if eid in s_elements:
            sel = s_elements[eid]
            note_list.append({
                "pos": pos,
                "page": sel["page"],
                "x": sel["x"],
                "y": sel["y"],
                "sx": sel["sx"],
                "sy": sel["sy"]
            })

    # Video Setup
    VW, VH = 1920, 1080
    HEADER_H = 100
    VIEW_H = VH - HEADER_H # 980
    FPS = 30
    total_frames = int(duration * FPS)
    PW, PH = page_imgs[0].size
    page_x = (VW - PW) // 2

    # Fonts
    try:
        font_title = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 36)
        font_sub = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
        font_badge = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
    except:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()
        font_badge = ImageFont.load_default()

    # Pre-render Header
    header_img = Image.new("RGBA", (VW, HEADER_H), (18, 20, 24, 255))
    h_draw = ImageDraw.Draw(header_img)
    h_draw.line([(0, HEADER_H - 1), (VW, HEADER_H - 1)], fill=(50, 55, 70, 255), width=2)
    h_draw.text((45, 22), display_title, fill=(255, 255, 255, 255), font=font_title)

    badge_w, badge_h = 240, 42
    bx0, by0 = VW - badge_w - 45, 29
    h_draw.rounded_rectangle([(bx0, by0), (bx0 + badge_w, by0 + badge_h)], radius=6, fill=(35, 45, 70, 255), outline=(75, 120, 210, 255), width=1)
    h_draw.text((bx0 + 20, by0 + 9), f"PART: {part_display_name.upper()}", fill=(130, 190, 255, 255), font=font_badge)

    # Launch FFmpeg process with raw video pipe
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{VW}x{VH}",
        "-pix_fmt", "bgr24",
        "-r", str(FPS),
        "-i", "-",
        "-i", audio_path,
        "-c:v", "h264_videotoolbox",
        "-b:v", "6000k",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        out_video_path
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)

    # Smooth camera position state
    curr_cam_page = 0
    curr_cam_y = 310.0 - VIEW_H / 2.0

    print(f"Beginning frame generation: {total_frames} frames...")
    ticks_per_sec = 891.0 # 1782 ticks per 2.0s measure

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

        m_page = min(active_m["page"], len(page_imgs) - 1)
        m_prog = (curr_pos - active_m["start_pos"]) / max(1.0, active_m["end_pos"] - active_m["start_pos"])
        m_prog = max(0.0, min(1.0, m_prog))

        # Target system center
        system_center_y = active_m["y"] + active_m["sy"] / 2.0
        target_cam_y = system_center_y - VIEW_H / 2.0

        # Handle page switch
        if m_page != curr_cam_page:
            curr_cam_page = m_page
            curr_cam_y = target_cam_y
        else:
            # Smooth ease toward target camera Y
            curr_cam_y += (target_cam_y - curr_cam_y) * 0.15

        # Clamp camera Y so we do not go off page ends
        cam_y_clamped = max(0, min(PH - VIEW_H, curr_cam_y))

        # Crop page
        crop_top = int(cam_y_clamped)
        crop_bottom = crop_top + VIEW_H
        page_crop = page_imgs[m_page].crop((0, crop_top, PW, crop_bottom))

        # Construct frame
        frame = Image.new("RGBA", (VW, VH), (24, 26, 32, 255))
        # Draw paper shadow & paste sheet page
        frame.paste(page_crop, (page_x, HEADER_H))

        # Compute measure playhead position
        playhead_x = page_x + active_m["x"] + m_prog * active_m["sx"]
        staff_top_y = HEADER_H + (active_m["y"] - crop_top)
        staff_bottom_y = staff_top_y + active_m["sy"]

        # Find active notes around this time
        # Look for notes within current tick +/- 200 ticks
        active_notes = [n for n in note_list if n["page"] == m_page and abs(n["pos"] - curr_pos) < 180]

        # Draw overlays
        overlay = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)

        # Translucent vertical playhead cursor
        ov_draw.line([(playhead_x, staff_top_y - 20), (playhead_x, staff_bottom_y + 20)], fill=(255, 50, 50, 180), width=3)

        # Draw TWO ARROWS on active notehead(s)
        arrow_size = 18
        if active_notes:
            for an in active_notes[:2]: # track up to 2 active notes simultaneously
                nx = page_x + an["x"] + an["sx"] / 2.0
                ny_top = staff_top_y - 5
                ny_bot = staff_bottom_y + 5

                # Top Arrow pointing DOWN (▼)
                p1_t = (nx, ny_top)
                p2_t = (nx - arrow_size * 0.65, ny_top - arrow_size)
                p3_t = (nx + arrow_size * 0.65, ny_top - arrow_size)
                ov_draw.polygon([p1_t, p2_t, p3_t], fill=(255, 45, 45, 245), outline=(255, 255, 255, 255))

                # Bottom Arrow pointing UP (▲)
                p1_b = (nx, ny_bot)
                p2_b = (nx - arrow_size * 0.65, ny_bot + arrow_size)
                p3_b = (nx + arrow_size * 0.65, ny_bot + arrow_size)
                ov_draw.polygon([p1_b, p2_b, p3_b], fill=(45, 215, 255, 245), outline=(255, 255, 255, 255))
        else:
            # Fallback 2 arrows tracking the smooth playhead
            p1_t = (playhead_x, staff_top_y - 5)
            p2_t = (playhead_x - arrow_size * 0.65, staff_top_y - 5 - arrow_size)
            p3_t = (playhead_x + arrow_size * 0.65, staff_top_y - 5 - arrow_size)
            ov_draw.polygon([p1_t, p2_t, p3_t], fill=(255, 45, 45, 220), outline=(255, 255, 255, 240))

            p1_b = (playhead_x, staff_bottom_y + 5)
            p2_b = (playhead_x - arrow_size * 0.65, staff_bottom_y + 5 + arrow_size)
            p3_b = (playhead_x + arrow_size * 0.65, staff_bottom_y + 5 + arrow_size)
            ov_draw.polygon([p1_b, p2_b, p3_b], fill=(45, 215, 255, 220), outline=(255, 255, 255, 240))

        frame = Image.alpha_composite(frame, overlay)

        # Header overlay
        frame.paste(header_img, (0, 0))
        # Draw dynamic header subtext (measure & time)
        h_dyn = ImageDraw.Draw(frame)
        mins = int(t) // 60
        secs = int(t) % 60
        tot_m = int(duration) // 60
        tot_s = int(duration) % 60
        sub_text = f"Part: {part_display_name}  •  Measure {active_m['idx']} / {len(measure_list)}  •  {mins:02d}:{secs:02d} / {tot_m:02d}:{tot_s:02d}"
        h_dyn.text((45, 68), sub_text, fill=(160, 175, 195, 255), font=font_sub)

        # Convert to BGR for FFmpeg
        rgb_frame = frame.convert("RGB")
        bgr_bytes = np.array(rgb_frame)[:, :, ::-1].tobytes()
        proc.stdin.write(bgr_bytes)

        if frame_idx % 300 == 0:
            print(f"[{part_display_name}] {frame_idx}/{total_frames} frames ({(frame_idx/total_frames)*100:.1f}%)")

    proc.stdin.close()
    proc.wait()
    print(f"✅ Successfully rendered: {out_video_path}")

if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else "piano"
    display_title = sys.argv[2] if len(sys.argv) > 2 else "Swingin' in the Moonlight"
    display_part = sys.argv[3] if len(sys.argv) > 3 else part.capitalize()
    render_part(part, display_title, display_part)
