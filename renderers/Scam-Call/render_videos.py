import os, sys, json, math, subprocess
import cairo
from PIL import Image

PROJ = "/Users/avanek/Documents/Media Projects/Scam-Defense-Video-2026-12-01"
WORK = f"{PROJ}/work"
TIMELINE_DIR = f"{WORK}/timelines"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

FONT_BOLD = "Helvetica Neue"
FONT_MONO = "Menlo"

BG_TOP = (0.06, 0.08, 0.075)
BG_BOT = (0.055, 0.065, 0.075)
PANEL = (0.09, 0.105, 0.115)
BORDER = (0.17, 0.19, 0.21)
TEXT = (0.94, 0.945, 0.93)
MUTED = (0.55, 0.59, 0.60)
LIME = (0.788, 0.949, 0.427)
RED = (1.0, 0.455, 0.424)
AMBER = (0.961, 0.722, 0.294)

_img_cache = {}

def load_cairo_image(path, crop=None):
    key = (path, tuple(crop) if crop else None)
    if key in _img_cache:
        return _img_cache[key]
    im = Image.open(path).convert("RGBA")
    if crop:
        im = im.crop(tuple(crop))
    r, g, b, a = im.split()
    bgra = Image.merge("RGBA", (b, g, r, a))
    surf = cairo.ImageSurface.create_for_data(bytearray(bgra.tobytes()), cairo.FORMAT_ARGB32, im.width, im.height)
    _img_cache[key] = (surf, im.width, im.height)
    return _img_cache[key]

def rounded_rect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()

def draw_bg(ctx, W, H):
    pat = cairo.LinearGradient(0, 0, 0, H)
    pat.add_color_stop_rgb(0, *BG_TOP)
    pat.add_color_stop_rgb(1, *BG_BOT)
    ctx.set_source(pat)
    ctx.rectangle(0, 0, W, H)
    ctx.fill()

    rad = cairo.RadialGradient(W * 0.78, H * 0.12, 20, W * 0.78, H * 0.12, max(W, H) * 0.65)
    rad.add_color_stop_rgba(0, 0.15, 0.24, 0.19, 0.40)
    rad.add_color_stop_rgba(1, 0.06, 0.08, 0.075, 0.0)
    ctx.set_source(rad)
    ctx.rectangle(0, 0, W, H)
    ctx.fill()

    ctx.set_source_rgba(1, 1, 1, 0.025)
    ctx.set_line_width(1)
    for gx in range(0, W, 80):
        ctx.move_to(gx, 0); ctx.line_to(gx, H)
    for gy in range(0, H, 80):
        ctx.move_to(0, gy); ctx.line_to(W, gy)
    ctx.stroke()

def draw_text_centered(ctx, text, cx, cy, font, size, color, bold=True, max_w=None):
    ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    ext = ctx.text_extents(text)
    if max_w and ext.width > max_w:
        ctx.set_font_size(size * (max_w / ext.width))
        ext = ctx.text_extents(text)
    ctx.set_source_rgb(*color)
    ctx.move_to(cx - ext.width / 2 - ext.x_bearing, cy - ext.height / 2 - ext.y_bearing)
    ctx.show_text(text)

def wrap_text_lines(ctx, text, font, size, max_w, bold=True):
    ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    lines, cur = [], []
    for w in text.split():
        cand = " ".join(cur + [w])
        if cur and ctx.text_extents(cand).width > max_w:
            lines.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    return lines

def draw_waveform(ctx, x, y, w, h, level, color, t, seed=0.0, bars=28):
    gap = 6
    bw = (w - gap * (bars - 1)) / bars
    base_amp = max(0.06, min(1.0, level))
    for i in range(bars):
        dist = abs(i - (bars - 1) / 2) / ((bars - 1) / 2)
        shape = max(0.22, 1.0 - 0.65 * (dist ** 1.4))
        wobble = 0.55 + 0.45 * math.sin(t * 14.0 + i * 0.85 + seed) * math.cos(t * 7.3 + i * 0.4)
        bh = max(6.0, h * base_amp * shape * wobble)
        bx = x + i * (bw + gap)
        by = y + (h - bh) / 2
        rounded_rect(ctx, bx, by, bw, bh, min(4, bw / 2))
        ctx.set_source_rgba(color[0], color[1], color[2], 0.30 + 0.70 * base_amp)
        ctx.fill()

def draw_karaoke_box(ctx, x, y, w, h, sub, t, font_size=40):
    rounded_rect(ctx, x, y, w, h, 20)
    ctx.set_source_rgba(0.075, 0.09, 0.10, 0.94)
    ctx.fill()

    active_color = LIME if (sub and sub["channel"] == 1) else (RED if sub else BORDER)
    rounded_rect(ctx, x, y, w, h, 20)
    ctx.set_source_rgba(active_color[0], active_color[1], active_color[2], 0.55 if sub else 0.30)
    ctx.set_line_width(2.5)
    ctx.stroke()

    if not sub:
        draw_text_centered(ctx, "LINE OPEN  •  LISTENING", x + w / 2, y + h / 2, FONT_MONO, int(font_size * 0.58), MUTED, bold=True)
        return

    pill_w = 240 if len(sub["speaker"]) > 10 else 190
    rounded_rect(ctx, x + 28, y + 20, pill_w, 38, 19)
    ctx.set_source_rgba(active_color[0], active_color[1], active_color[2], 0.18)
    ctx.fill()
    rounded_rect(ctx, x + 28, y + 20, pill_w, 38, 19)
    ctx.set_source_rgba(active_color[0], active_color[1], active_color[2], 0.75)
    ctx.set_line_width(1.5)
    ctx.stroke()
    draw_text_centered(ctx, sub["speaker"], x + 28 + pill_w / 2, y + 39, FONT_MONO, 19, active_color, bold=True, max_w=pill_w - 20)

    ctx.select_font_face(FONT_BOLD, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(font_size)
    max_line_w = w - 72
    space_w = ctx.text_extents(" ").x_advance

    def layout_lines(fs):
        ctx.set_font_size(fs)
        sw = ctx.text_extents(" ").x_advance
        res, cur, cw = [], [], 0
        for wobj in sub["words"]:
            ww = ctx.text_extents(wobj["word"]).x_advance
            aw = ww if not cur else sw + ww
            if cur and cw + aw > max_line_w:
                res.append((cur, cw))
                cur, cw = [(wobj, ww)], ww
            else:
                cur.append((wobj, ww))
                cw += aw
        if cur:
            res.append((cur, cw))
        return res, sw

    lines, space_w = layout_lines(font_size)
    if len(lines) > 3:
        font_size = int(font_size * 0.82)
        lines, space_w = layout_lines(font_size)

    line_h = font_size * 1.38
    content_top = y + 76
    total_text_h = len(lines) * line_h
    start_y = content_top + max(10, (h - 90 - total_text_h) / 2) + font_size * 0.85

    # Determine single active word index cleanly so adjacent boundaries never double-highlight
    active_idx = None
    for idx, wobj in enumerate(sub["words"]):
        is_last = idx == len(sub["words"]) - 1
        if wobj["start"] <= t and (t < wobj["end"] or (is_last and t <= wobj["end"] + 0.04)):
            active_idx = idx
            break

    word_counter = 0
    for li, (line_words, line_w) in enumerate(lines):
        cx = x + (w - line_w) / 2
        baseline_y = start_y + li * line_h
        for wobj, ww in line_words:
            is_active = (word_counter == active_idx)
            is_spoken = (active_idx is not None and word_counter < active_idx) or (active_idx is None and t >= wobj["end"])
            if is_active:
                rounded_rect(ctx, cx - 8, baseline_y - font_size * 0.88, ww + 16, font_size * 1.16, 10)
                ctx.set_source_rgba(active_color[0], active_color[1], active_color[2], 0.92)
                ctx.fill()
                ctx.set_source_rgb(0.06, 0.08, 0.07)
            elif is_spoken:
                ctx.set_source_rgb(*TEXT)
            else:
                ctx.set_source_rgba(0.62, 0.66, 0.67, 0.72)
            ctx.move_to(cx, baseline_y)
            ctx.show_text(wobj["word"])
            cx += ww + space_w
            word_counter += 1

def draw_screenshot_framed(ctx, path, x, y, w, h, accent, crop=None):
    surf, sw, sh = load_cairo_image(path, crop=crop)
    scale = min((w - 16) / sw, (h - 16) / sh)
    dw, dh = sw * scale, sh * scale
    dx = x + (w - dw) / 2
    dy = y + (h - dh) / 2

    rounded_rect(ctx, dx - 6, dy - 6, dw + 12, dh + 12, 16)
    ctx.set_source_rgb(0.06, 0.07, 0.08)
    ctx.fill()

    ctx.save()
    rounded_rect(ctx, dx, dy, dw, dh, 12)
    ctx.clip()
    ctx.translate(dx, dy)
    ctx.scale(scale, scale)
    ctx.set_source_surface(surf, 0, 0)
    ctx.paint()
    ctx.restore()

    rounded_rect(ctx, dx - 4, dy - 4, dw + 8, dh + 8, 14)
    ctx.set_source_rgba(accent[0], accent[1], accent[2], 0.75)
    ctx.set_line_width(3)
    ctx.stroke()

def draw_vector_checkmark(ctx, cx, cy, size, color):
    ctx.save()
    ctx.set_source_rgb(*color)
    ctx.set_line_width(4.5)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.move_to(cx - size * 0.42, cy + size * 0.05)
    ctx.line_to(cx - size * 0.10, cy + size * 0.38)
    ctx.line_to(cx + size * 0.48, cy - size * 0.35)
    ctx.stroke()
    ctx.restore()

def draw_card_screen(ctx, W, H, item):
    kind = item.get("kind", "title")
    cx, cy = W / 2, H / 2
    if kind == "outro_inactive":
        draw_text_centered(ctx, item["title"], cx, 84, FONT_BOLD, 48, AMBER, bold=True, max_w=W - 140)
        draw_text_centered(ctx, item["subtitle"], cx, 140, FONT_MONO, 24, TEXT, bold=False, max_w=W - 160)
        draw_screenshot_framed(ctx, item["screenshot"], 180, 190, W - 360, H - 255, AMBER, crop=item.get("crop"))
        return

    if kind == "transcript_showcase":
        draw_text_centered(ctx, item["title"], cx, 110, FONT_BOLD, 42, RED, bold=True, max_w=W - 140)
        draw_text_centered(ctx, item["subtitle"], cx, 170, FONT_MONO, 24, TEXT, bold=False, max_w=W - 160)
        draw_screenshot_framed(ctx, item["screenshot"], 120, 230, W - 240, H - 320, RED, crop=item.get("crop"))
        return

    if kind == "patch":
        rounded_rect(ctx, 160, 130, W - 320, H - 260, 26)
        ctx.set_source_rgba(0.09, 0.11, 0.105, 0.96)
        ctx.fill()
        rounded_rect(ctx, 160, 130, W - 320, H - 260, 26)
        ctx.set_source_rgba(LIME[0], LIME[1], LIME[2], 0.65)
        ctx.set_line_width(3)
        ctx.stroke()
        draw_text_centered(ctx, item["title"], cx, 225, FONT_BOLD, 48, LIME, bold=True, max_w=W - 400)
        by = 325
        for b in item.get("bullets", []):
            rounded_rect(ctx, 230, by, W - 460, 90, 14)
            ctx.set_source_rgba(0.788, 0.949, 0.427, 0.08)
            ctx.fill()
            draw_vector_checkmark(ctx, 275, by + 45, 26, LIME)
            ctx.select_font_face(FONT_BOLD, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            ctx.set_font_size(27)
            ctx.set_source_rgb(*TEXT)
            ctx.move_to(320, by + 54)
            ctx.show_text(b)
            by += 116
        return

    rounded_rect(ctx, 150, 250, W - 300, H - 500, 28)
    ctx.set_source_rgba(0.09, 0.105, 0.115, 0.96)
    ctx.fill()
    accent = AMBER if kind == "intermission" else LIME
    rounded_rect(ctx, 150, 250, W - 300, H - 500, 28)
    ctx.set_source_rgba(accent[0], accent[1], accent[2], 0.65)
    ctx.set_line_width(3)
    ctx.stroke()

    lines = wrap_text_lines(ctx, item["title"], FONT_BOLD, 54, W - 420, bold=True)
    ly = cy - 40 - (len(lines) - 1) * 34
    for ln in lines:
        draw_text_centered(ctx, ln, cx, ly, FONT_BOLD, 54, TEXT, bold=True)
        ly += 68
    draw_text_centered(ctx, item["subtitle"], cx, ly + 36, FONT_MONO, 26, accent, bold=True, max_w=W - 420)

def render_landscape(timeline_json, out_mp4, video_tag):
    with open(timeline_json) as f:
        data = json.load(f)
    W, H, FPS = 1920, 1080, 30
    dur = data["duration"]
    fade_out_sec = data.get("fade_out", 1.0)
    n_frames = int(math.ceil(dur * FPS))
    timeline, subs = data["timeline"], data["subtitles"]
    env0, env1 = data["env0"], data["env1"]

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", data["master_wav"],
        "-c:v", "h264_videotoolbox", "-b:v", "8M", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", out_mp4
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)

    for fi in range(n_frames):
        t = fi / FPS
        draw_bg(ctx, W, H)

        active_item = None
        last_audio = None
        for it in timeline:
            if it["type"] == "audio" and it["start"] <= t:
                last_audio = it
            if it["start"] <= t <= it["end"]:
                active_item = it
                break
        if active_item is None:
            active_item = last_audio or timeline[0]

        if active_item["type"] == "card":
            draw_card_screen(ctx, W, H, active_item)
        else:
            active_sub = None
            for s in subs:
                if s["start"] <= t <= s["end"] + 0.04:
                    active_sub = s
                    break

            e0 = env0[fi] if fi < len(env0) else 0.0
            e1 = env1[fi] if fi < len(env1) else 0.0

            rounded_rect(ctx, 72, 34, W - 144, 78, 16)
            ctx.set_source_rgba(0.09, 0.105, 0.115, 0.92)
            ctx.fill()
            rounded_rect(ctx, 72, 34, W - 144, 78, 16)
            ctx.set_source_rgba(*BORDER, 0.9)
            ctx.set_line_width(1.5)
            ctx.stroke()

            ctx.arc(108, 73, 8, 0, 2 * math.pi)
            ctx.set_source_rgb(*RED)
            ctx.fill()
            ctx.select_font_face(FONT_MONO, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            ctx.set_font_size(21)
            ctx.set_source_rgb(*TEXT)
            ctx.move_to(130, 80)
            phone_lbl = f"   •   {active_item['phone']}" if active_item.get("phone") and active_item["phone"] != "REDACTED" else ""
            ctx.show_text(f"{active_item.get('round', video_tag)}{phone_lbl}")

            real_sec = active_item.get("real_clock_start", 0.0) + max(0.0, t - active_item["start"])
            clock_str = f"{int(real_sec // 60):02d}:{int(real_sec % 60):02d}"
            persona_lbl = f"{active_item.get('persona', 'AI')}   •   CALL {clock_str}"
            ctx.select_font_face(FONT_MONO, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            ctx.set_font_size(20)
            pw = ctx.text_extents(persona_lbl).width + 36
            rounded_rect(ctx, W - 96 - pw, 49, pw, 48, 24)
            ctx.set_source_rgba(LIME[0], LIME[1], LIME[2], 0.14)
            ctx.fill()
            draw_text_centered(ctx, persona_lbl, W - 96 - pw / 2, 73, FONT_MONO, 20, LIME, bold=True)

            shot = active_item.get("screenshot")
            if shot:
                draw_screenshot_framed(ctx, shot, 72, 138, 1140, 505, RED, crop=active_item.get("crop"))
                px, py, pw2, ph2 = 1236, 138, 612, 505
                rounded_rect(ctx, px, py, pw2, ph2, 20)
                ctx.set_source_rgb(*PANEL)
                ctx.fill()
                rounded_rect(ctx, px, py, pw2, ph2, 20)
                ctx.set_source_rgb(*BORDER)
                ctx.set_line_width(2)
                ctx.stroke()

                draw_text_centered(ctx, "CH 0  •  SCAMMER", px + pw2 / 2, py + 44, FONT_MONO, 22, RED, bold=True)
                draw_waveform(ctx, px + 36, py + 76, pw2 - 72, 140, e0, RED, t, seed=1.1, bars=24)
                draw_text_centered(ctx, f"CH 1  •  {active_item.get('persona', 'AI').split(' • ')[0].upper()}", px + pw2 / 2, py + 278, FONT_MONO, 22, LIME, bold=True)
                draw_waveform(ctx, px + 36, py + 310, pw2 - 72, 140, e1, LIME, t, seed=3.7, bars=24)
            else:
                card_w = (W - 144 - 36) / 2
                lx, ly, lw, lh = 72, 138, card_w, 505
                s_active = (active_sub and active_sub["channel"] == 0) or e0 > 0.08
                rounded_rect(ctx, lx, ly, lw, lh, 22)
                ctx.set_source_rgb(*PANEL)
                ctx.fill()
                rounded_rect(ctx, lx, ly, lw, lh, 22)
                ctx.set_source_rgba(RED[0], RED[1], RED[2], 0.85 if s_active else 0.25)
                ctx.set_line_width(3 if s_active else 1.5)
                ctx.stroke()
                draw_text_centered(ctx, "CH 0 (LEFT)  •  SCAMMER LINE", lx + lw / 2, ly + 48, FONT_MONO, 22, RED, bold=True)
                draw_waveform(ctx, lx + 44, ly + 96, lw - 88, 330, e0, RED, t, seed=0.5, bars=28)
                draw_text_centered(ctx, "● SPEAKING" if s_active else "LISTENING", lx + lw / 2, ly + 462, FONT_MONO, 18, RED if s_active else MUTED, bold=True)

                rx = lx + card_w + 36
                a_active = (active_sub and active_sub["channel"] == 1) or e1 > 0.08
                rounded_rect(ctx, rx, ly, lw, lh, 22)
                ctx.set_source_rgb(*PANEL)
                ctx.fill()
                rounded_rect(ctx, rx, ly, lw, lh, 22)
                ctx.set_source_rgba(LIME[0], LIME[1], LIME[2], 0.85 if a_active else 0.25)
                ctx.set_line_width(3 if a_active else 1.5)
                ctx.stroke()
                ai_title = active_item.get("persona", "AI PERSONA").upper()
                draw_text_centered(ctx, f"CH 1 (RIGHT)  •  {ai_title}", rx + lw / 2, ly + 48, FONT_MONO, 22, LIME, bold=True, max_w=lw - 60)
                draw_waveform(ctx, rx + 44, ly + 96, lw - 88, 330, e1, LIME, t, seed=2.9, bars=28)
                draw_text_centered(ctx, "● SPEAKING" if a_active else "LISTENING", rx + lw / 2, ly + 462, FONT_MONO, 18, LIME if a_active else MUTED, bold=True)

            draw_karaoke_box(ctx, 72, 672, W - 144, 344, active_sub, t, font_size=40)

        ctx.set_source_rgba(1, 1, 1, 0.08)
        ctx.rectangle(0, H - 8, W, 8)
        ctx.fill()
        ctx.set_source_rgb(*LIME)
        ctx.rectangle(0, H - 8, W * min(1.0, t / max(0.01, dur)), 8)
        ctx.fill()

        # Fade to black at end of video
        if fade_out_sec > 0 and t >= dur - fade_out_sec:
            alpha = min(1.0, max(0.0, (t - (dur - fade_out_sec)) / fade_out_sec))
            ctx.set_source_rgba(0, 0, 0, alpha)
            ctx.rectangle(0, 0, W, H)
            ctx.fill()

        proc.stdin.write(surf.get_data())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with {rc} for {out_mp4}")
    print("Rendered:", out_mp4)

def render_shorts(timeline_json, out_mp4):
    with open(timeline_json) as f:
        data = json.load(f)
    W, H, FPS = 1080, 1920, 30
    dur = data["duration"]
    fade_out_sec = data.get("fade_out", 1.0)
    n_frames = int(math.ceil(dur * FPS))
    timeline, subs = data["timeline"], data["subtitles"]
    env0, env1 = data["env0"], data["env1"]

    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", data["master_wav"],
        "-c:v", "h264_videotoolbox", "-b:v", "8M", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", out_mp4
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)

    for fi in range(n_frames):
        t = fi / FPS
        draw_bg(ctx, W, H)

        active_item = timeline[-1]
        for it in timeline:
            if it["start"] <= t <= it["end"]:
                active_item = it
                break
            elif it["start"] <= t:
                active_item = it

        active_sub = None
        for s in subs:
            if s["start"] <= t <= s["end"] + 0.04:
                active_sub = s
                break

        e0 = env0[fi] if fi < len(env0) else 0.0
        e1 = env1[fi] if fi < len(env1) else 0.0

        draw_text_centered(ctx, "FAKE APPLE SUPPORT vs. CALM AI", W / 2, 128, FONT_BOLD, 44, TEXT, bold=True, max_w=W - 100)
        rounded_rect(ctx, 140, 168, W - 280, 56, 28)
        ctx.set_source_rgba(AMBER[0], AMBER[1], AMBER[2], 0.15)
        ctx.fill()
        rounded_rect(ctx, 140, 168, W - 280, 56, 28)
        ctx.set_source_rgba(AMBER[0], AMBER[1], AMBER[2], 0.70)
        ctx.set_line_width(2)
        ctx.stroke()
        draw_text_centered(ctx, active_item.get("round", "APPLE PAY REFUND"), W / 2, 196, FONT_MONO, 24, AMBER, bold=True, max_w=W - 320)

        s_active = (active_sub and active_sub["channel"] == 0) or e0 > 0.08
        rounded_rect(ctx, 64, 256, W - 128, 310, 24)
        ctx.set_source_rgb(*PANEL)
        ctx.fill()
        rounded_rect(ctx, 64, 256, W - 128, 310, 24)
        ctx.set_source_rgba(RED[0], RED[1], RED[2], 0.90 if s_active else 0.30)
        ctx.set_line_width(3.5 if s_active else 1.5)
        ctx.stroke()
        draw_text_centered(ctx, "CH 0 (LEFT)  •  FAKE APPLE SUPPORT", W / 2, 302, FONT_MONO, 23, RED, bold=True)
        draw_waveform(ctx, 108, 332, W - 216, 196, e0, RED, t, seed=0.8, bars=24)

        draw_karaoke_box(ctx, 64, 598, W - 128, 630, active_sub, t, font_size=50)

        a_active = (active_sub and active_sub["channel"] == 1) or e1 > 0.08
        rounded_rect(ctx, 64, 1260, W - 128, 310, 24)
        ctx.set_source_rgb(*PANEL)
        ctx.fill()
        rounded_rect(ctx, 64, 1260, W - 128, 310, 24)
        ctx.set_source_rgba(LIME[0], LIME[1], LIME[2], 0.90 if a_active else 0.30)
        ctx.set_line_width(3.5 if a_active else 1.5)
        ctx.stroke()
        draw_text_centered(ctx, "CH 1 (RIGHT)  •  EVELYN (AI)", W / 2, 1306, FONT_MONO, 23, LIME, bold=True)
        draw_waveform(ctx, 108, 1336, W - 216, 196, e1, LIME, t, seed=3.1, bars=24)

        draw_text_centered(ctx, "+1-805-555-0108  •  SHUT DOWN LATER THAT DAY", W / 2, 1646, FONT_MONO, 22, MUTED, bold=True)

        ctx.set_source_rgba(1, 1, 1, 0.08)
        ctx.rectangle(64, 1694, W - 128, 10)
        ctx.fill()
        ctx.set_source_rgb(*LIME)
        ctx.rectangle(64, 1694, (W - 128) * min(1.0, t / max(0.01, dur)), 10)
        ctx.fill()

        if fade_out_sec > 0 and t >= dur - fade_out_sec:
            alpha = min(1.0, max(0.0, (t - (dur - fade_out_sec)) / fade_out_sec))
            ctx.set_source_rgba(0, 0, 0, alpha)
            ctx.rectangle(0, 0, W, H)
            ctx.fill()

        proc.stdin.write(surf.get_data())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with {rc} for {out_mp4}")
    print("Rendered:", out_mp4)

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "1"):
        render_landscape(f"{TIMELINE_DIR}/v1.json", f"{PROJ}/01_Apple_Support_3Min_Shutdown_1080p.mp4", "APPLE PAY REFUND")
    if which in ("all", "2"):
        render_landscape(f"{TIMELINE_DIR}/v2.json", f"{PROJ}/02_AI_Bloopers_And_Live_Fix_1080p.mp4", "AI BLOOPERS + FIX")
    if which in ("all", "3"):
        render_shorts(f"{TIMELINE_DIR}/v3.json", f"{PROJ}/03_Apple_Rep_Begs_Evelyn_Shorts_1080x1920.mp4")
