#!/usr/bin/env python3
"""
render_triple_vision.py
High-Energy NCS-Style Audio Visualizer for 'Triple Vision'
Dedicated to the Downstairs Man's Room 3-Screen Battlestation (1 TV + 2 Monitors).
Hardware-accelerated rendering with PyCairo + Apple Silicon VideoToolbox.
"""

import os
import sys
import math
import subprocess
import numpy as np
import cairo
import PIL.Image

AUDIO_PATH = "/Users/avanek/Downloads/Triple Vision v1.m4a"
OUTPUT_PATH = "/Users/avanek/Downloads/Triple Vision (NCS Visualizer).mp4"
COVER_PATH = "/tmp/triple_vision_cover.png"

WIDTH = 1920
HEIGHT = 1080
FPS = 30
SAMPLE_RATE = 44100
NUM_BARS = 72
BASE_RADIUS = 160
CENTER_X = WIDTH // 2
CENTER_Y = HEIGHT // 2 - 40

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

# Convert to mono normalized float for analysis
mono_samples = samples.mean(axis=1).astype(np.float32) / 32768.0

print("Step 2: Preparing visual assets...")
# Load cover image into Cairo ImageSurface
cover_pil = PIL.Image.open(COVER_PATH).convert("RGBA")
cover_size = BASE_RADIUS * 2 + 10
cover_pil = cover_pil.resize((cover_size, cover_size), PIL.Image.Resampling.LANCZOS)
cover_arr = np.array(cover_pil)
# Convert RGBA to BGRA for Cairo
cover_bgra = np.empty_like(cover_arr)
cover_bgra[..., 0] = cover_arr[..., 2]
cover_bgra[..., 1] = cover_arr[..., 1]
cover_bgra[..., 2] = cover_arr[..., 0]
cover_bgra[..., 3] = cover_arr[..., 3]
cover_surface = cairo.ImageSurface.create_for_data(
    cover_bgra, cairo.FORMAT_ARGB32, cover_size, cover_size
)

# Initialize particles
NUM_PARTICLES = 130
np.random.seed(42)
particles_x = np.random.uniform(100, WIDTH - 100, NUM_PARTICLES)
particles_y = np.random.uniform(100, HEIGHT - 100, NUM_PARTICLES)
particles_vx = np.random.uniform(-0.8, 0.8, NUM_PARTICLES)
particles_vy = np.random.uniform(-1.8, -0.4, NUM_PARTICLES)
particles_radius = np.random.uniform(1.5, 4.5, NUM_PARTICLES)
particles_alpha = np.random.uniform(0.3, 0.8, NUM_PARTICLES)
particles_hue = np.random.uniform(0, 1, NUM_PARTICLES)  # 0: cyan, 1: magenta

# Precalculate log-spaced FFT bin indices
FFT_WINDOW = 2048
freq_bins = np.logspace(np.log10(40), np.log10(14000), NUM_BARS + 1)
bin_indices = np.floor(freq_bins * (FFT_WINDOW / SAMPLE_RATE)).astype(int)
bin_indices = np.clip(bin_indices, 1, FFT_WINDOW // 2 - 1)

# Smoothing state
bar_values = np.zeros(NUM_BARS, dtype=np.float32)
bass_smooth = 0.0

# Shockwave state
shockwaves = []  # list of [radius, max_radius, alpha]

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
    "-metadata", "title=Triple Vision",
    "-metadata", "artist=NonStudyMusicAI",
    "-metadata", "album_artist=NonStudyMusicAI",
    "-metadata", "album=NonStudyMusic",
    "-metadata", "genre=Electronic / Dance",
    "-metadata", "comment=Inspired by the downstairs 'Man's Room' battlestation setup: one big TV and two desktop monitors running simultaneously. Three screens, pure focus, triple vision.",
    "-metadata", "description=Inspired by the downstairs 'Man's Room' battlestation setup: one big TV and two desktop monitors running simultaneously. Three screens, pure focus, triple vision.",
    "-metadata", "synopsis=Downstairs Man's Room battlestation: 1 TV + 2 monitors = Triple Vision.",
    OUTPUT_PATH
]

proc_encoder = subprocess.Popen(cmd_ffmpeg, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
ctx = cairo.Context(surface)
raw_buffer = surface.get_data()

hann_window = np.hanning(FFT_WINDOW)

print("Step 4: Rendering frames...")
report_interval = total_frames // 10 if total_frames > 10 else 1

for frame_idx in range(total_frames):
    current_time = frame_idx / FPS
    sample_center = int(current_time * SAMPLE_RATE)
    
    # Extract audio window for FFT
    start_sample = sample_center - FFT_WINDOW // 2
    end_sample = start_sample + FFT_WINDOW
    if start_sample < 0:
        window = np.pad(mono_samples[0:max(0, end_sample)], (abs(start_sample), 0))
    elif end_sample > num_samples:
        window = np.pad(mono_samples[start_sample:num_samples], (0, end_sample - num_samples))
    else:
        window = mono_samples[start_sample:end_sample]
    
    if len(window) == FFT_WINDOW:
        fft_vals = np.abs(np.fft.rfft(window * hann_window))
    else:
        fft_vals = np.zeros(FFT_WINDOW // 2 + 1)
    
    # Compute current bar targets
    raw_bars = np.zeros(NUM_BARS, dtype=np.float32)
    for b in range(NUM_BARS):
        i1 = bin_indices[b]
        i2 = max(i1 + 1, bin_indices[b + 1])
        mag = np.mean(fft_vals[i1:i2])
        # logarithmic frequency compensation
        gain = 1.0 + 1.8 * (b / NUM_BARS)
        raw_bars[b] = math.log1p(mag * 35.0) * gain
    
    # Instant attack, smooth decay
    for b in range(NUM_BARS):
        target = min(raw_bars[b], 1.8)
        if target > bar_values[b]:
            bar_values[b] = target
        else:
            bar_values[b] = bar_values[b] * 0.82 + target * 0.18
            
    # Bass detection for central pulse & shockwaves
    bass_energy = np.mean(bar_values[0:10])
    if bass_energy > bass_smooth:
        bass_smooth = bass_energy
    else:
        bass_smooth = bass_smooth * 0.85 + bass_energy * 0.15
        
    current_radius = BASE_RADIUS * (1.0 + 0.20 * min(bass_smooth, 1.2))
    
    # Trigger shockwave on hard bass kick
    if bass_energy > 0.95 and (not shockwaves or shockwaves[-1][0] > 60):
        shockwaves.append([current_radius + 10, current_radius + 220, 0.85])
        
    # --- RENDER FRAME ---
    # 1. Background radial gradient
    bg_pat = cairo.RadialGradient(CENTER_X, CENTER_Y, 80, CENTER_X, CENTER_Y, 950)
    bg_pat.add_color_stop_rgb(0.0, 0.05, 0.09, 0.17)
    bg_pat.add_color_stop_rgb(0.5, 0.03, 0.05, 0.11)
    bg_pat.add_color_stop_rgb(1.0, 0.01, 0.02, 0.05)
    ctx.set_source(bg_pat)
    ctx.paint()
    
    # 2. Subtle background cyber grid
    ctx.save()
    ctx.set_line_width(1.0)
    ctx.set_source_rgba(0.0, 0.6, 0.9, 0.04)
    for gx in range(0, WIDTH, 80):
        ctx.move_to(gx, 0)
        ctx.line_to(gx, HEIGHT)
    for gy in range(0, HEIGHT, 80):
        ctx.move_to(0, gy)
        ctx.line_to(WIDTH, gy)
    ctx.stroke()
    ctx.restore()
    
    # 3. Update & render floating particles
    ctx.save()
    particles_y += particles_vy * (1.0 + 0.4 * bass_smooth)
    particles_x += particles_vx
    # Wrap particles
    particles_y[particles_y < 50] = HEIGHT - 50
    particles_x[particles_x < 50] = WIDTH - 50
    particles_x[particles_x > WIDTH - 50] = 50
    
    for p in range(NUM_PARTICLES):
        px = particles_x[p]
        py = particles_y[p]
        pr = particles_radius[p] * (1.0 + 0.3 * bass_smooth)
        pa = particles_alpha[p]
        if particles_hue[p] < 0.5:
            ctx.set_source_rgba(0.0, 0.9, 1.0, pa)  # Cyan
        else:
            ctx.set_source_rgba(0.95, 0.2, 0.8, pa)  # Magenta
        ctx.arc(px, py, pr, 0, 2 * math.pi)
        ctx.fill()
    ctx.restore()
    
    # 4. Render shockwaves
    ctx.save()
    surviving_shockwaves = []
    for sw in shockwaves:
        r_cur, r_max, alpha = sw
        ctx.set_line_width(3.0 * (alpha / 0.85))
        ctx.set_source_rgba(0.0, 0.95, 1.0, alpha * 0.45)
        ctx.arc(CENTER_X, CENTER_Y, r_cur, 0, 2 * math.pi)
        ctx.stroke()
        r_cur += 9.0
        alpha -= 0.04
        if alpha > 0.02 and r_cur < r_max:
            surviving_shockwaves.append([r_cur, r_max, alpha])
    shockwaves = surviving_shockwaves
    ctx.restore()
    
    # 5. Radial Equalizer Bars (NCS Style)
    ctx.save()
    angle_step = (2 * math.pi) / NUM_BARS
    for b in range(NUM_BARS):
        angle = b * angle_step - math.pi / 2
        bar_len = bar_values[b] * 125.0
        bar_len = max(8.0, min(bar_len, 220.0))
        
        x_inner = CENTER_X + math.cos(angle) * (current_radius + 4)
        y_inner = CENTER_Y + math.sin(angle) * (current_radius + 4)
        x_outer = CENTER_X + math.cos(angle) * (current_radius + 4 + bar_len)
        y_outer = CENTER_Y + math.sin(angle) * (current_radius + 4 + bar_len)
        
        # Color gradient: Cyan around bottom/sides, Magenta around top/highs
        t = (math.sin(angle) + 1.0) / 2.0  # 0 to 1
        r_col = 0.0 * (1 - t) + 1.0 * t
        g_col = 0.9 * (1 - t) + 0.1 * t
        b_col = 1.0 * (1 - t) + 0.8 * t
        
        ctx.set_line_width(5.0)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgba(r_col, g_col, b_col, 0.92)
        ctx.move_to(x_inner, y_inner)
        ctx.line_to(x_outer, y_outer)
        ctx.stroke()
    ctx.restore()
    
    # 6. Center Circle Cover Art (Masked in Circle)
    ctx.save()
    ctx.arc(CENTER_X, CENTER_Y, current_radius, 0, 2 * math.pi)
    ctx.clip()
    # Draw cover image centered
    scale_factor = (current_radius * 2) / cover_size
    ctx.translate(CENTER_X - current_radius, CENTER_Y - current_radius)
    ctx.scale(scale_factor, scale_factor)
    ctx.set_source_surface(cover_surface, 0, 0)
    ctx.paint()
    ctx.restore()
    
    # 7. Neon Ring Border around Cover
    ctx.save()
    ring_pat = cairo.LinearGradient(
        CENTER_X - current_radius, CENTER_Y - current_radius,
        CENTER_X + current_radius, CENTER_Y + current_radius
    )
    ring_pat.add_color_stop_rgba(0.0, 0.0, 0.95, 1.0, 0.95)
    ring_pat.add_color_stop_rgba(1.0, 1.0, 0.1, 0.8, 0.95)
    ctx.set_source(ring_pat)
    ctx.set_line_width(4.5)
    ctx.arc(CENTER_X, CENTER_Y, current_radius, 0, 2 * math.pi)
    ctx.stroke()
    ctx.restore()
    
    # 8. Top Pill Badge: "⚡ NONSTUDYMUSICAI • BATTLESTATION AUDIO ⚡"
    ctx.save()
    badge_w, badge_h = 440, 34
    badge_x = (WIDTH - badge_w) // 2
    badge_y = 60
    ctx.new_sub_path()
    ctx.arc(badge_x + badge_w - 17, badge_y + 17, 17, -math.pi / 2, math.pi / 2)
    ctx.arc(badge_x + 17, badge_y + 17, 17, math.pi / 2, 3 * math.pi / 2)
    ctx.close_path()
    ctx.set_source_rgba(0.0, 0.2, 0.4, 0.45)
    ctx.fill_preserve()
    ctx.set_source_rgba(0.0, 0.9, 1.0, 0.6)
    ctx.set_line_width(1.5)
    ctx.stroke()
    
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(13.0)
    ctx.set_source_rgba(0.0, 0.95, 1.0, 0.95)
    text_badge = "⚡ NONSTUDYMUSICAI • BATTLESTATION AUDIO ⚡"
    ext_b = ctx.text_extents(text_badge)
    ctx.move_to(CENTER_X - ext_b.width / 2, badge_y + 22)
    ctx.show_text(text_badge)
    ctx.restore()
    
    # 9. Lower Track Title & Sub-badge
    ctx.save()
    title_text = "TRIPLE VISION"
    ctx.select_font_face("Impact", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(52.0)
    ext_t = ctx.text_extents(title_text)
    # Cyan glow shadow
    ctx.set_source_rgba(0.0, 0.8, 1.0, 0.4)
    ctx.move_to(CENTER_X - ext_t.width / 2 + 2, 850 + 2)
    ctx.show_text(title_text)
    # Bright white text
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.98)
    ctx.move_to(CENTER_X - ext_t.width / 2, 850)
    ctx.show_text(title_text)
    
    # Subtitle
    sub_text = "DOWNSTAIRS MAN'S ROOM • 1 TV + 2 MONITORS SETUP"
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(18.0)
    ext_s = ctx.text_extents(sub_text)
    ctx.set_source_rgba(0.6, 0.8, 1.0, 0.85)
    ctx.move_to(CENTER_X - ext_s.width / 2, 885)
    ctx.show_text(sub_text)
    ctx.restore()
    
    # 10. Bottom Timeline & Progress Bar
    ctx.save()
    bar_w = 900
    bar_h = 6
    bar_x = (WIDTH - bar_w) // 2
    bar_y = 960
    # Track background
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.15)
    ctx.rectangle(bar_x, bar_y, bar_w, bar_h)
    ctx.fill()
    # Active progress
    progress = frame_idx / total_frames
    fill_pat = cairo.LinearGradient(bar_x, bar_y, bar_x + bar_w * progress, bar_y)
    fill_pat.add_color_stop_rgb(0.0, 0.0, 0.9, 1.0)
    fill_pat.add_color_stop_rgb(1.0, 1.0, 0.1, 0.8)
    ctx.set_source(fill_pat)
    ctx.rectangle(bar_x, bar_y, bar_w * progress, bar_h)
    ctx.fill()
    # Glow dot at current head
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.95)
    ctx.arc(bar_x + bar_w * progress, bar_y + bar_h / 2, 6, 0, 2 * math.pi)
    ctx.fill()
    
    # Timestamps
    cur_mins, cur_secs = divmod(int(current_time), 60)
    tot_mins, tot_secs = divmod(int(duration), 60)
    cur_str = f"{cur_mins:02d}:{cur_secs:02d}"
    tot_str = f"{tot_mins:02d}:{tot_secs:02d}"
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(14.0)
    ctx.set_source_rgba(0.7, 0.8, 0.9, 0.8)
    ctx.move_to(bar_x - 55, bar_y + 8)
    ctx.show_text(cur_str)
    ctx.move_to(bar_x + bar_w + 15, bar_y + 8)
    ctx.show_text(tot_str)
    ctx.restore()
    
    # Pipe frame buffer to encoder
    proc_encoder.stdin.write(raw_buffer)
    
    if frame_idx % report_interval == 0 or frame_idx == total_frames - 1:
        pct = (frame_idx / total_frames) * 100
        print(f"Rendering: {pct:.1f}% ({frame_idx}/{total_frames} frames)...")

proc_encoder.stdin.close()
proc_encoder.wait()
print(f"Step 5: Done! Final video saved cleanly to:\n  {OUTPUT_PATH}")
