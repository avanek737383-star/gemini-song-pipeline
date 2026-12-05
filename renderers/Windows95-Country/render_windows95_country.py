#!/usr/bin/env python3
"""
render_windows95_country.py
Authentic Windows 95 Retro Country IT Visualizer for "Good Ol' Windows 95".
Features:
- Classic Win95 Teal desktop with subtle warm country embers / dust motes.
- Fully rendered Win95 3D beveled application window:
  - Album art inset frame
  - Twin analog VU meters with swinging needle physics
  - 16-band vintage green LED audio equalizer
  - Classic 3D playback buttons & Windows slider
  - Win95 Taskbar with Start button, active task item, and system tray clock.
Hardware-accelerated rendering with PyCairo + Apple Silicon VideoToolbox.
"""

import os
import sys
import math
import subprocess
import numpy as np
import cairo
import PIL.Image

AUDIO_PATH = "/Users/avanek/Downloads/Good Ol' Windows 95 (v4, v1).m4a"
OUTPUT_PATH = "/Users/avanek/Downloads/Good Ol' Windows 95 (Country Visualizer).mp4"
COVER_PATH = "/tmp/win95_cover.png"

WIDTH = 1920
HEIGHT = 1080
FPS = 30
SAMPLE_RATE = 44100

print("Step 1: Loading audio track...")
cmd_audio = [
    "ffmpeg", "-v", "error", "-i", AUDIO_PATH,
    "-f", "s16le", "-ac", "2", "-ar", str(SAMPLE_RATE), "pipe:1"
]
proc_audio = subprocess.Popen(cmd_audio, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
raw_audio, _ = proc_audio.communicate()
samples = np.frombuffer(raw_audio, dtype=np.int16).reshape(-1, 2)
num_samples = len(samples)
duration = num_samples / SAMPLE_RATE
total_frames = int(duration * FPS)
print(f"Audio loaded: {duration:.2f} seconds ({total_frames} frames @ {FPS} fps)")

# Float normalized samples
left_samples = samples[:, 0].astype(np.float32) / 32768.0
right_samples = samples[:, 1].astype(np.float32) / 32768.0
mono_samples = (left_samples + right_samples) * 0.5

print("Step 2: Preparing visual assets...")
# Cover image
COVER_W, COVER_H = 340, 340
cover_pil = PIL.Image.open(COVER_PATH).convert("RGBA")
cover_pil = cover_pil.resize((COVER_W, COVER_H), PIL.Image.Resampling.LANCZOS)
cover_arr = np.array(cover_pil)
cover_bgra = np.empty_like(cover_arr)
cover_bgra[..., 0] = cover_arr[..., 2]
cover_bgra[..., 1] = cover_arr[..., 1]
cover_bgra[..., 2] = cover_arr[..., 0]
cover_bgra[..., 3] = cover_arr[..., 3]
cover_surface = cairo.ImageSurface.create_for_data(
    cover_bgra, cairo.FORMAT_ARGB32, COVER_W, COVER_H
)

# Fireflies / warm country dust motes
NUM_MOTES = 75
np.random.seed(95)
motes_x = np.random.uniform(50, WIDTH - 50, NUM_MOTES)
motes_y = np.random.uniform(50, HEIGHT - 80, NUM_MOTES)
motes_vx = np.random.uniform(-0.4, 0.4, NUM_MOTES)
motes_vy = np.random.uniform(-0.8, -0.2, NUM_MOTES)
motes_r = np.random.uniform(1.5, 4.0, NUM_MOTES)
motes_phase = np.random.uniform(0, 2 * math.pi, NUM_MOTES)

# Equalizer configuration
NUM_EQ_BARS = 16
FFT_WINDOW = 2048
freq_bins = np.logspace(np.log10(50), np.log10(12000), NUM_EQ_BARS + 1)
bin_indices = np.floor(freq_bins * (FFT_WINDOW / SAMPLE_RATE)).astype(int)
bin_indices = np.clip(bin_indices, 1, FFT_WINDOW // 2 - 1)
eq_smooth = np.zeros(NUM_EQ_BARS, dtype=np.float32)

# Analog VU needle angles (in radians, from -0.85 to +0.85)
vu_needle_l = -0.75
vu_needle_r = -0.75

print("Step 3: Launching hardware-accelerated video encoder...")
cmd_ffmpeg = [
    "ffmpeg", "-y",
    "-f", "rawvideo", "-vcodec", "rawvideo",
    "-s", f"{WIDTH}x{HEIGHT}", "-pix_fmt", "bgra", "-r", str(FPS),
    "-i", "-",  # Video input from stdin
    "-i", AUDIO_PATH,  # Audio input from original file
    "-c:v", "h264_videotoolbox", "-b:v", "8M",
    "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "320k",
    "-map", "0:v:0", "-map", "1:a:0",
    "-metadata", "title=Good Ol' Windows 95",
    "-metadata", "artist=NonStudyMusicAI",
    "-metadata", "album_artist=NonStudyMusicAI",
    "-metadata", "album=NonStudyMusic",
    "-metadata", "genre=Country / IT Parody",
    "-metadata", "comment=A heartfelt country tribute to the glory days of floppy disks, dial-up modems, BSODs, and Good Ol' Windows 95. Written for every IT pro who remembers.",
    "-metadata", "description=A heartfelt country tribute to the glory days of floppy disks, dial-up modems, BSODs, and Good Ol' Windows 95. Written for every IT pro who remembers.",
    "-metadata", "synopsis=Country IT Tribute: Floppies, BSODs, and Good Ol' Windows 95.",
    OUTPUT_PATH
]

proc_encoder = subprocess.Popen(cmd_ffmpeg, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
ctx = cairo.Context(surface)
raw_buffer = surface.get_data()

hann_window = np.hanning(FFT_WINDOW)

# Helper for 3D beveled rectangles (Win95 style)
def draw_3d_box(ctx, x, y, w, h, raised=True):
    # Base face
    ctx.set_source_rgb(0.753, 0.753, 0.753)  # #C0C0C0
    ctx.rectangle(x, y, w, h)
    ctx.fill()
    
    c_hi = (1.0, 1.0, 1.0) if raised else (0.25, 0.25, 0.25)
    c_sh = (0.25, 0.25, 0.25) if raised else (1.0, 1.0, 1.0)
    c_mid_hi = (0.87, 0.87, 0.87) if raised else (0.50, 0.50, 0.50)
    c_mid_sh = (0.50, 0.50, 0.50) if raised else (0.87, 0.87, 0.87)
    
    ctx.set_line_width(1.0)
    # Outer Top & Left
    ctx.set_source_rgb(*c_hi)
    ctx.move_to(x, y + h - 1)
    ctx.line_to(x, y)
    ctx.line_to(x + w - 1, y)
    ctx.stroke()
    
    # Outer Bottom & Right
    ctx.set_source_rgb(*c_sh)
    ctx.move_to(x + w - 1, y)
    ctx.line_to(x + w - 1, y + h - 1)
    ctx.line_to(x, y + h - 1)
    ctx.stroke()

print("Step 4: Rendering frames...")
report_interval = total_frames // 10 if total_frames > 10 else 1

for frame_idx in range(total_frames):
    current_time = frame_idx / FPS
    sample_center = int(current_time * SAMPLE_RATE)
    
    # Audio window analysis
    start_sample = sample_center - FFT_WINDOW // 2
    end_sample = start_sample + FFT_WINDOW
    if start_sample < 0:
        win_m = np.pad(mono_samples[0:max(0, end_sample)], (abs(start_sample), 0))
        win_l = np.pad(left_samples[0:max(0, end_sample)], (abs(start_sample), 0))
        win_r = np.pad(right_samples[0:max(0, end_sample)], (abs(start_sample), 0))
    elif end_sample > num_samples:
        win_m = np.pad(mono_samples[start_sample:num_samples], (0, end_sample - num_samples))
        win_l = np.pad(left_samples[start_sample:num_samples], (0, end_sample - num_samples))
        win_r = np.pad(right_samples[start_sample:num_samples], (0, end_sample - num_samples))
    else:
        win_m = mono_samples[start_sample:end_sample]
        win_l = left_samples[start_sample:end_sample]
        win_r = right_samples[start_sample:end_sample]
        
    # FFT
    if len(win_m) == FFT_WINDOW:
        fft_vals = np.abs(np.fft.rfft(win_m * hann_window))
    else:
        fft_vals = np.zeros(FFT_WINDOW // 2 + 1)
        
    for b in range(NUM_EQ_BARS):
        i1 = bin_indices[b]
        i2 = max(i1 + 1, bin_indices[b + 1])
        mag = np.mean(fft_vals[i1:i2])
        target = min(math.log1p(mag * 32.0) * 0.95, 1.0)
        if target > eq_smooth[b]:
            eq_smooth[b] = target
        else:
            eq_smooth[b] = eq_smooth[b] * 0.80 + target * 0.20
            
    # RMS for VU meters
    rms_l = np.sqrt(np.mean(win_l ** 2)) if len(win_l) > 0 else 0
    rms_r = np.sqrt(np.mean(win_r ** 2)) if len(win_r) > 0 else 0
    target_needle_l = -0.75 + min(rms_l * 3.8, 1.0) * 1.50
    target_needle_r = -0.75 + min(rms_r * 3.8, 1.0) * 1.50
    
    # Needle spring physics
    vu_needle_l = vu_needle_l * 0.72 + target_needle_l * 0.28
    vu_needle_r = vu_needle_r * 0.72 + target_needle_r * 0.28
    
    # -------------------------------------------------------------
    # RENDER FRAME
    # -------------------------------------------------------------
    # 1. Desktop Background (Classic Win95 Teal with warm subtle country gradient)
    bg_pat = cairo.LinearGradient(0, 0, 0, HEIGHT)
    bg_pat.add_color_stop_rgb(0.0, 0.0, 0.48, 0.48)    # #007A7A
    bg_pat.add_color_stop_rgb(0.6, 0.0, 0.502, 0.502)  # #008080 (Classic Teal)
    bg_pat.add_color_stop_rgb(1.0, 0.05, 0.38, 0.38)
    ctx.set_source(bg_pat)
    ctx.paint()
    
    # 2. Fireflies / Country Dust Motes
    ctx.save()
    motes_y += motes_vy
    motes_x += motes_vx
    motes_y[motes_y < 40] = HEIGHT - 80
    motes_x[motes_x < 40] = WIDTH - 40
    motes_x[motes_x > WIDTH - 40] = 40
    
    for m in range(NUM_MOTES):
        mx, my, mr = motes_x[m], motes_y[m], motes_r[m]
        alpha = 0.3 + 0.35 * math.sin(current_time * 2.5 + motes_phase[m])
        ctx.set_source_rgba(1.0, 0.90, 0.45, max(0.1, alpha))  # Warm amber/firefly
        ctx.arc(mx, my, mr, 0, 2 * math.pi)
        ctx.fill()
    ctx.restore()
    
    # 3. Main Windows 95 Application Window
    WIN_X = 220
    WIN_Y = 80
    WIN_W = 1480
    WIN_H = 880
    
    draw_3d_box(ctx, WIN_X, WIN_Y, WIN_W, WIN_H, raised=True)
    
    # Window Title Bar (Navy blue gradient)
    TB_X = WIN_X + 4
    TB_Y = WIN_Y + 4
    TB_W = WIN_W - 8
    TB_H = 34
    
    tb_pat = cairo.LinearGradient(TB_X, TB_Y, TB_X + TB_W, TB_Y)
    tb_pat.add_color_stop_rgb(0.0, 0.0, 0.0, 0.502)     # Classic Win95 Navy (#000080)
    tb_pat.add_color_stop_rgb(1.0, 0.063, 0.518, 0.827) # Gradient Blue (#1084d0)
    ctx.set_source(tb_pat)
    ctx.rectangle(TB_X, TB_Y, TB_W, TB_H)
    ctx.fill()
    
    # Title text
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(15.0)
    ctx.set_source_rgb(1.0, 1.0, 1.0)
    ctx.move_to(TB_X + 12, TB_Y + 23)
    ctx.show_text("🖥️ Good Ol' Windows 95 (v4, v1) - Country IT Audio Player 1995")
    ctx.restore()
    
    # Title bar buttons: Minimize, Maximize, Close
    btn_w, btn_h = 24, 22
    for b_idx, label in enumerate(["_", "□", "✕"]):
        bx = TB_X + TB_W - (3 - b_idx) * (btn_w + 3) - 4
        by = TB_Y + (TB_H - btn_h) // 2
        draw_3d_box(ctx, bx, by, btn_w, btn_h, raised=True)
        ctx.save()
        ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(13.0)
        ctx.set_source_rgb(0.0, 0.0, 0.0)
        ext = ctx.text_extents(label)
        ctx.move_to(bx + (btn_w - ext.width) / 2, by + (btn_h + ext.height) / 2 - 1)
        ctx.show_text(label)
        ctx.restore()
        
    # Menu Bar: File, Edit, Playback, Dial-Up, Help
    MENU_Y = TB_Y + TB_H + 4
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(14.0)
    ctx.set_source_rgb(0.0, 0.0, 0.0)
    menu_items = ["File", "Edit", "Playback", "Dial-Up", "Floppy", "Hardware", "Help"]
    cur_mx = WIN_X + 16
    for item in menu_items:
        ctx.move_to(cur_mx, MENU_Y + 16)
        ctx.show_text(item)
        cur_mx += int(ctx.text_extents(item).width) + 24
    ctx.restore()
    
    # Divider line under menu bar
    ctx.set_source_rgb(0.5, 0.5, 0.5)
    ctx.set_line_width(1.0)
    ctx.move_to(WIN_X + 6, MENU_Y + 26)
    ctx.line_to(WIN_X + WIN_W - 6, MENU_Y + 26)
    ctx.stroke()
    ctx.set_source_rgb(1.0, 1.0, 1.0)
    ctx.move_to(WIN_X + 6, MENU_Y + 27)
    ctx.line_to(WIN_X + WIN_W - 6, MENU_Y + 27)
    ctx.stroke()
    
    # -------------------------------------------------------------
    # LEFT PANEL: COVER ART & RETRO CONTROLS
    # -------------------------------------------------------------
    PANEL_L_X = WIN_X + 24
    PANEL_L_Y = MENU_Y + 40
    
    # 3D Inset Frame for Album Art
    FRAME_PAD = 6
    draw_3d_box(ctx, PANEL_L_X, PANEL_L_Y, COVER_W + FRAME_PAD * 2, COVER_H + FRAME_PAD * 2, raised=False)
    
    # Draw Cover Image
    ctx.save()
    ctx.set_source_surface(cover_surface, PANEL_L_X + FRAME_PAD, PANEL_L_Y + FRAME_PAD)
    ctx.paint()
    ctx.restore()
    
    # Retro Playback Buttons below cover art
    BTN_AREA_Y = PANEL_L_Y + COVER_H + FRAME_PAD * 2 + 20
    btn_labels = ["|◄◄", "► PLAY", "❚❚ PAUSE", "■ STOP", "►►|"]
    btn_single_w = 64
    for b_i, b_lbl in enumerate(btn_labels):
        bx = PANEL_L_X + b_i * (btn_single_w + 8)
        by = BTN_AREA_Y
        is_playing_btn = (b_lbl == "► PLAY")
        draw_3d_box(ctx, bx, by, btn_single_w, 34, raised=(not is_playing_btn))
        ctx.save()
        ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(11.0)
        ctx.set_source_rgb(0.0, 0.0, 0.0)
        ext = ctx.text_extents(b_lbl)
        ctx.move_to(bx + (btn_single_w - ext.width) / 2, by + 21)
        ctx.show_text(b_lbl)
        ctx.restore()
        
    # Floppy Disk / IT Badge below buttons
    BADGE_Y = BTN_AREA_Y + 54
    draw_3d_box(ctx, PANEL_L_X, BADGE_Y, COVER_W + FRAME_PAD * 2, 70, raised=False)
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(12.0)
    ctx.set_source_rgb(0.1, 0.2, 0.4)
    ctx.move_to(PANEL_L_X + 12, BADGE_Y + 24)
    ctx.show_text("💾 MEDIA: 3.5\" HIGH-DENSITY FLOPPY DISK (1.44 MB)")
    ctx.set_font_size(11.0)
    ctx.set_source_rgb(0.3, 0.3, 0.3)
    ctx.move_to(PANEL_L_X + 12, BADGE_Y + 44)
    ctx.show_text("STATUS: No BSOD Detected • Sound Blaster 16 Active")
    ctx.move_to(PANEL_L_X + 12, BADGE_Y + 60)
    ctx.show_text("IRQ: 5 • DMA: 1 • Plug & Play Enabled")
    ctx.restore()

    # -------------------------------------------------------------
    # RIGHT PANEL: METADATA, ANALOG VU METERS, & RETRO EQUALIZER
    # -------------------------------------------------------------
    PANEL_R_X = PANEL_L_X + COVER_W + FRAME_PAD * 2 + 36
    PANEL_R_W = WIN_W - (PANEL_R_X - WIN_X) - 24
    PANEL_R_Y = MENU_Y + 40
    
    # Track Title & Info Box
    draw_3d_box(ctx, PANEL_R_X, PANEL_R_Y, PANEL_R_W, 110, raised=False)
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(28.0)
    ctx.set_source_rgb(0.0, 0.0, 0.45)
    ctx.move_to(PANEL_R_X + 18, PANEL_R_Y + 40)
    ctx.show_text("Good Ol' Windows 95")
    
    ctx.set_font_size(16.0)
    ctx.set_source_rgb(0.2, 0.4, 0.2)
    ctx.move_to(PANEL_R_X + 18, PANEL_R_Y + 70)
    ctx.show_text("Artist: NonStudyMusicAI • Genre: Country / IT Anthem")
    
    ctx.set_font_size(13.0)
    ctx.set_source_rgb(0.4, 0.4, 0.4)
    ctx.move_to(PANEL_R_X + 18, PANEL_R_Y + 95)
    ctx.show_text("Album: NonStudyMusic • Dedicated to IT Pros Who Remember 1995")
    ctx.restore()
    
    # -------------------------------------------------------------
    # DUAL RETRO ANALOG VU METERS (Country Vintage Style)
    # -------------------------------------------------------------
    VU_AREA_Y = PANEL_R_Y + 128
    VU_BOX_W = (PANEL_R_W - 20) // 2
    VU_BOX_H = 175
    
    for ch_idx, (ch_lbl, needle_ang) in enumerate([("LEFT CHANNEL (dB)", vu_needle_l), ("RIGHT CHANNEL (dB)", vu_needle_r)]):
        vx = PANEL_R_X + ch_idx * (VU_BOX_W + 20)
        vy = VU_AREA_Y
        # Outer inset frame
        draw_3d_box(ctx, vx, vy, VU_BOX_W, VU_BOX_H, raised=False)
        
        # Dial Face (Cream/vintage warm paper color)
        DIAL_PAD = 4
        ctx.set_source_rgb(0.96, 0.94, 0.88)
        ctx.rectangle(vx + DIAL_PAD, vy + DIAL_PAD, VU_BOX_W - DIAL_PAD * 2, VU_BOX_H - DIAL_PAD * 2)
        ctx.fill()
        
        # Pivot point
        piv_x = vx + VU_BOX_W // 2
        piv_y = vy + VU_BOX_H + 20
        r_scale = 145.0
        
        # Arc Scale
        ctx.save()
        ctx.set_line_width(2.0)
        # Normal range (black)
        ctx.set_source_rgb(0.1, 0.1, 0.1)
        ctx.arc(piv_x, piv_y, r_scale, -math.pi / 2 - 0.75, -math.pi / 2 + 0.35)
        ctx.stroke()
        # Overload red range (> 0dB)
        ctx.set_source_rgb(0.85, 0.1, 0.1)
        ctx.arc(piv_x, piv_y, r_scale, -math.pi / 2 + 0.35, -math.pi / 2 + 0.75)
        ctx.stroke()
        
        # Scale tick marks & labels
        ticks = [(-0.75, "-20"), (-0.50, "-10"), (-0.25, "-5"), (0.0, "-3"), (0.35, "0"), (0.55, "+1"), (0.75, "+3")]
        ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(10.0)
        for t_ang, t_lbl in ticks:
            real_ang = -math.pi / 2 + t_ang
            x1 = piv_x + math.cos(real_ang) * (r_scale - 6)
            y1 = piv_y + math.sin(real_ang) * (r_scale - 6)
            x2 = piv_x + math.cos(real_ang) * (r_scale + 4)
            y2 = piv_y + math.sin(real_ang) * (r_scale + 4)
            if t_ang >= 0.35:
                ctx.set_source_rgb(0.85, 0.1, 0.1)
            else:
                ctx.set_source_rgb(0.1, 0.1, 0.1)
            ctx.set_line_width(1.5)
            ctx.move_to(x1, y1)
            ctx.line_to(x2, y2)
            ctx.stroke()
            
            # Label
            lx = piv_x + math.cos(real_ang) * (r_scale - 18)
            ly = piv_y + math.sin(real_ang) * (r_scale - 18)
            ext = ctx.text_extents(t_lbl)
            ctx.move_to(lx - ext.width / 2, ly + ext.height / 2)
            ctx.show_text(t_lbl)
            
        # Label: "VU - LEFT" / "VU - RIGHT"
        ctx.set_source_rgb(0.2, 0.2, 0.2)
        ctx.set_font_size(12.0)
        ext = ctx.text_extents(ch_lbl)
        ctx.move_to(vx + (VU_BOX_W - ext.width) / 2, vy + 32)
        ctx.show_text(ch_lbl)
        
        # Moving Needle
        needle_real_ang = -math.pi / 2 + needle_ang
        tip_x = piv_x + math.cos(needle_real_ang) * (r_scale + 10)
        tip_y = piv_y + math.sin(needle_real_ang) * (r_scale + 10)
        ctx.set_source_rgb(0.9, 0.05, 0.05)  # Red needle
        ctx.set_line_width(2.0)
        ctx.move_to(piv_x, piv_y)
        ctx.line_to(tip_x, tip_y)
        ctx.stroke()
        
        # Pivot cap
        ctx.set_source_rgb(0.2, 0.2, 0.2)
        ctx.arc(piv_x, piv_y, 8, 0, 2 * math.pi)
        ctx.fill()
        ctx.restore()
        
    # -------------------------------------------------------------
    # 16-BAND RETRO GREEN LED GRAPHIC EQUALIZER
    # -------------------------------------------------------------
    EQ_AREA_Y = VU_AREA_Y + VU_BOX_H + 20
    EQ_AREA_H = 170
    draw_3d_box(ctx, PANEL_R_X, EQ_AREA_Y, PANEL_R_W, EQ_AREA_H, raised=False)
    
    # Black background for LED screen
    ctx.set_source_rgb(0.05, 0.08, 0.05)
    ctx.rectangle(PANEL_R_X + 4, EQ_AREA_Y + 4, PANEL_R_W - 8, EQ_AREA_H - 8)
    ctx.fill()
    
    # Draw 16 LED bar columns
    SEGMENTS = 14
    col_w = (PANEL_R_W - 32) // NUM_EQ_BARS
    for b_idx in range(NUM_EQ_BARS):
        cx = PANEL_R_X + 16 + b_idx * col_w
        num_lit = int(eq_smooth[b_idx] * SEGMENTS)
        for s_idx in range(SEGMENTS):
            sy = EQ_AREA_Y + EQ_AREA_H - 18 - (s_idx + 1) * 9
            is_lit = (s_idx < num_lit)
            if s_idx >= 11:
                # Top 3 red
                col = (0.95, 0.1, 0.1) if is_lit else (0.25, 0.05, 0.05)
            elif s_idx >= 8:
                # Mid yellow
                col = (0.95, 0.85, 0.1) if is_lit else (0.25, 0.22, 0.05)
            else:
                # Green
                col = (0.1, 0.95, 0.1) if is_lit else (0.05, 0.22, 0.05)
            ctx.set_source_rgb(*col)
            ctx.rectangle(cx + 2, sy, col_w - 6, 7)
            ctx.fill()
            
    # EQ Title overlay
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(11.0)
    ctx.set_source_rgb(0.4, 0.8, 0.4)
    ctx.move_to(PANEL_R_X + 16, EQ_AREA_Y + 20)
    ctx.show_text("SOUND BLASTER 16 • GRAPHIC EQUALIZER • 44.1 kHz 16-BIT STEREO")
    ctx.restore()
    
    # -------------------------------------------------------------
    # PROGRESS TRACKER & TIME SLIDER
    # -------------------------------------------------------------
    SLIDER_Y = EQ_AREA_Y + EQ_AREA_H + 20
    SLIDER_W = PANEL_R_W
    draw_3d_box(ctx, PANEL_R_X, SLIDER_Y, SLIDER_W, 40, raised=False)
    
    # Slider groove
    GROOVE_X = PANEL_R_X + 130
    GROOVE_W = SLIDER_W - 260
    GROOVE_Y = SLIDER_Y + 18
    draw_3d_box(ctx, GROOVE_X, GROOVE_Y, GROOVE_W, 6, raised=False)
    
    # Slider thumb button
    progress = frame_idx / total_frames
    THUMB_X = GROOVE_X + int(progress * GROOVE_W) - 8
    THUMB_Y = GROOVE_Y - 7
    draw_3d_box(ctx, THUMB_X, THUMB_Y, 16, 20, raised=True)
    
    # Time displays
    cur_mins, cur_secs = divmod(int(current_time), 60)
    tot_mins, tot_secs = divmod(int(duration), 60)
    cur_str = f"Time: {cur_mins:02d}:{cur_secs:02d}"
    tot_str = f"Total: {tot_mins:02d}:{tot_secs:02d}"
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(13.0)
    ctx.set_source_rgb(0.0, 0.0, 0.0)
    ctx.move_to(PANEL_R_X + 16, SLIDER_Y + 25)
    ctx.show_text(cur_str)
    ctx.move_to(PANEL_R_X + SLIDER_W - 110, SLIDER_Y + 25)
    ctx.show_text(tot_str)
    ctx.restore()
    
    # Window Status Bar at bottom of window
    SB_Y = WIN_Y + WIN_H - 32
    SB_H = 26
    # 3 Inset panels
    p1_w = 400
    p2_w = 520
    p3_w = WIN_W - p1_w - p2_w - 24
    draw_3d_box(ctx, WIN_X + 6, SB_Y, p1_w, SB_H, raised=False)
    draw_3d_box(ctx, WIN_X + 10 + p1_w, SB_Y, p2_w, SB_H, raised=False)
    draw_3d_box(ctx, WIN_X + 14 + p1_w + p2_w, SB_Y, p3_w, SB_H, raised=False)
    
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(12.0)
    ctx.set_source_rgb(0.1, 0.1, 0.1)
    ctx.move_to(WIN_X + 16, SB_Y + 18)
    ctx.show_text("Status: Playing (Audio Output: Sound Blaster 16)")
    ctx.move_to(WIN_X + 20 + p1_w, SB_Y + 18)
    ctx.show_text("Dial-Up Connection: 56k Modem Connected to nonstudymusic.com")
    ctx.move_to(WIN_X + 24 + p1_w + p2_w, SB_Y + 18)
    ctx.show_text("Memory: 16 MB EDO RAM OK")
    ctx.restore()
    
    # -------------------------------------------------------------
    # 4. WINDOWS 95 TASKBAR (Bottom of screen)
    # -------------------------------------------------------------
    TB_MAIN_Y = HEIGHT - 38
    TB_MAIN_H = 38
    draw_3d_box(ctx, 0, TB_MAIN_Y, WIDTH, TB_MAIN_H, raised=True)
    
    # Start Button
    START_W = 100
    START_H = 30
    draw_3d_box(ctx, 4, TB_MAIN_Y + 4, START_W, START_H, raised=True)
    ctx.save()
    # Windows 4-color mini flag
    fx = 12
    fy = TB_MAIN_Y + 11
    ctx.set_source_rgb(0.9, 0.2, 0.1); ctx.rectangle(fx, fy, 6, 6); ctx.fill()
    ctx.set_source_rgb(0.1, 0.8, 0.2); ctx.rectangle(fx + 7, fy, 6, 6); ctx.fill()
    ctx.set_source_rgb(0.1, 0.3, 0.9); ctx.rectangle(fx, fy + 7, 6, 6); ctx.fill()
    ctx.set_source_rgb(0.95, 0.9, 0.1); ctx.rectangle(fx + 7, fy + 7, 6, 6); ctx.fill()
    
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(15.0)
    ctx.set_source_rgb(0.0, 0.0, 0.0)
    ctx.move_to(32, TB_MAIN_Y + 24)
    ctx.show_text("Start")
    ctx.restore()
    
    # Active Task Button (Depressed)
    TASK_X = START_W + 12
    TASK_W = 340
    TASK_H = 30
    draw_3d_box(ctx, TASK_X, TB_MAIN_Y + 4, TASK_W, TASK_H, raised=False)
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(13.0)
    ctx.set_source_rgb(0.0, 0.0, 0.0)
    ctx.move_to(TASK_X + 16, TB_MAIN_Y + 24)
    ctx.show_text("🎵 Good Ol' Windows 95 (v4, v1)")
    ctx.restore()
    
    # System Tray at Bottom Right
    TRAY_W = 140
    TRAY_X = WIDTH - TRAY_W - 6
    TRAY_Y = TB_MAIN_Y + 4
    draw_3d_box(ctx, TRAY_X, TRAY_Y, TRAY_W, 30, raised=False)
    ctx.save()
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(13.0)
    ctx.set_source_rgb(0.0, 0.0, 0.0)
    ctx.move_to(TRAY_X + 12, TRAY_Y + 20)
    ctx.show_text("🔊 🖧 11:52 PM")
    ctx.restore()
    
    # Pipe frame buffer to encoder
    proc_encoder.stdin.write(raw_buffer)
    
    if frame_idx % report_interval == 0 or frame_idx == total_frames - 1:
        pct = (frame_idx / total_frames) * 100
        print(f"Rendering: {pct:.1f}% ({frame_idx}/{total_frames} frames)...")

proc_encoder.stdin.close()
proc_encoder.wait()
print(f"Step 5: Done! Final video saved cleanly to:\n  {OUTPUT_PATH}")
