#!/usr/bin/env python3
import os
import sys
import math
import time
import argparse
import subprocess
import numpy as np
from PIL import Image
import cairo

def get_audio_data(audio_path, target_sr=44100):
    cmd = [
        'ffmpeg', '-v', 'error', '-i', audio_path,
        '-f', 'f32le', '-ac', '1', '-ar', str(target_sr), 'pipe:1'
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw, err = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg error: {err.decode('utf-8')}")
    samples = np.frombuffer(raw, dtype=np.float32)
    return samples, target_sr

def analyze_audio(samples, sr, fps=30, num_wave_points=64):
    total_frames = int(len(samples) * fps / sr)
    window_size = 2048
    half_win = window_size // 2
    
    padded = np.pad(samples, (half_win, half_win), mode='constant')
    hanning = np.hanning(window_size)
    freqs = np.fft.rfftfreq(window_size, d=1.0/sr)
    
    # Warm sub & kick band: 30 - 160 Hz
    bass_idx = np.where((freqs >= 30) & (freqs <= 160))[0]
    
    # Frequency bands for smooth wave ribbon: 60 Hz to 7000 Hz
    band_edges = np.logspace(np.log10(60), np.log10(7000), num_wave_points + 1)
    band_indices = []
    for i in range(num_wave_points):
        low_f, high_f = band_edges[i], band_edges[i+1]
        idx = np.where((freqs >= low_f) & (freqs < high_f))[0]
        if len(idx) == 0:
            idx = [np.argmin(np.abs(freqs - low_f))]
        band_indices.append(idx)
        
    bass_raw = np.zeros(total_frames, dtype=np.float32)
    wave_raw = np.zeros((total_frames, num_wave_points), dtype=np.float32)
    
    for f in range(total_frames):
        center_sample = int(f * sr / fps)
        chunk = padded[center_sample : center_sample + window_size] * hanning
        fft_vals = np.abs(np.fft.rfft(chunk))
        
        # Bass energy
        b_val = np.mean(fft_vals[bass_idx]) if len(bass_idx) > 0 else 0.0
        bass_raw[f] = b_val
        
        # Spectrum bands
        for i, idxs in enumerate(band_indices):
            boost = (i + 1) ** 0.45
            wave_raw[f, i] = np.mean(fft_vals[idxs]) * boost

    # Smooth bass envelope: gentle attack, long warm release for Lo-Fi warmth
    smoothed_bass = np.zeros_like(bass_raw)
    cur_bass = 0.0
    for f in range(total_frames):
        target = bass_raw[f]
        if target > cur_bass:
            cur_bass = cur_bass * 0.20 + target * 0.80  # smooth rise
        else:
            cur_bass = cur_bass * 0.92 + target * 0.08  # slow, gentle release
        smoothed_bass[f] = cur_bass
        
    p95_bass = np.percentile(smoothed_bass, 95)
    if p95_bass > 1e-6:
        smoothed_bass = np.clip(smoothed_bass / p95_bass, 0.0, 1.6)
    else:
        smoothed_bass = np.zeros_like(smoothed_bass)
        
    # Smooth wave ribbon points
    smoothed_wave = np.zeros_like(wave_raw)
    cur_wave = np.zeros(num_wave_points, dtype=np.float32)
    for f in range(total_frames):
        target = wave_raw[f]
        attack = target > cur_wave
        cur_wave[attack] = cur_wave[attack] * 0.22 + target[attack] * 0.78
        cur_wave[~attack] = cur_wave[~attack] * 0.88 + target[~attack] * 0.12
        smoothed_wave[f] = cur_wave
        
    p95_wave = np.percentile(smoothed_wave, 96)
    if p95_wave > 1e-6:
        smoothed_wave = np.clip(smoothed_wave / p95_wave, 0.0, 1.5)
    else:
        smoothed_wave = np.zeros_like(smoothed_wave)
        
    return smoothed_bass, smoothed_wave, total_frames

def draw_rounded_rect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi/2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi/2)
    ctx.arc(x + r, y + h - r, r, math.pi/2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3*math.pi/2)
    ctx.close_path()

def render_lofi_video(audio_path, bg_path, output_path, title="Midnight Pages", artist="StudyMusic3", fps=30):
    width, height = 1920, 1080
    cx, cy = width / 2, height / 2
    
    print(f"Loading and analyzing audio: {audio_path}")
    samples, sr = get_audio_data(audio_path)
    smoothed_bass, smoothed_wave, total_frames = analyze_audio(samples, sr, fps=fps)
    duration_sec = total_frames / fps
    print(f"Audio duration: {duration_sec:.2f}s ({total_frames} frames @ {fps} fps)")
    
    # Prepare background surface
    print(f"Loading background: {bg_path}")
    bg_pil = Image.open(bg_path).resize((width, height), Image.Resampling.LANCZOS)
    temp_bg_png = f"/tmp/lofi_bg_{int(time.time()*1000)}.png"
    bg_pil.save(temp_bg_png)
    bg_surface = cairo.ImageSurface.create_from_png(temp_bg_png)
    
    # Floating ambient dust motes
    np.random.seed(101)
    num_particles = 70
    particles = []
    for _ in range(num_particles):
        particles.append({
            'x': np.random.uniform(0, width),
            'y': np.random.uniform(0, height),
            'speed_y': np.random.uniform(0.25, 0.85),
            'speed_x': np.random.uniform(-0.15, 0.25),
            'phase': np.random.uniform(0, math.pi * 2),
            'size': np.random.uniform(1.5, 3.8),
            'alpha': np.random.uniform(0.20, 0.60),
        })
        
    # Setup FFmpeg output pipe with hardware-accelerated Apple Silicon encoding
    print(f"Starting hardware-accelerated FFmpeg encoder (Apple VideoToolbox): {output_path}")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    ffmpeg_cmd = [
        'ffmpeg', '-y',
        '-f', 'rawvideo', '-vcodec', 'rawvideo',
        '-s', f'{width}x{height}', '-pix_fmt', 'bgra', '-r', str(fps),
        '-i', '-',
        '-i', audio_path,
        '-c:v', 'h264_videotoolbox', '-b:v', '14M',
        '-c:a', 'aac', '-b:a', '320k',
        '-movflags', '+faststart',
        '-shortest',
        output_path
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    
    # Pre-allocate Cairo surface and context
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    ctx = cairo.Context(surface)
    raw_data_view = surface.get_data()
    
    # Overall vignette
    vignette = cairo.RadialGradient(cx, cy, width * 0.30, cx, cy, width * 0.75)
    vignette.add_color_stop_rgba(0, 0, 0, 0, 0.05)
    vignette.add_color_stop_rgba(1, 0.02, 0.02, 0.05, 0.65)
    
    # Card geometry (top-left floating over rainy window)
    card_x, card_y, card_w, card_h = 75, 75, 620, 150
    
    # Waveform geometry inside card
    wave_pts = smoothed_wave.shape[1]
    wave_w = card_w - 60
    wave_x0 = card_x + 30
    wave_y_base = card_y + 110
    
    # Precompute typography extents
    ctx.select_font_face("Courier", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(24)
    title_text = title.upper()
    
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(14)
    sub_text = f"{artist}  •  Lo-Fi Beats / Chill"
    
    t_start = time.time()
    last_log_time = t_start
    
    for f in range(total_frames):
        bass_val = smoothed_bass[f]
        wave_vals = smoothed_wave[f]
        cur_sec = f / fps
        
        # 1. Background with gentle breathing zoom
        ctx.save()
        bg_scale = 1.0 + 0.006 * bass_val
        ctx.translate(cx, cy)
        ctx.scale(bg_scale, bg_scale)
        ctx.translate(-cx, -cy)
        ctx.set_source_surface(bg_surface, 0, 0)
        ctx.paint()
        ctx.restore()
        
        # 2. Warm ambient lamp glow breathing with bass
        lamp_glow = cairo.RadialGradient(1220, 260, 40, 1220, 450, 650)
        lamp_glow.add_color_stop_rgba(0, 1.0, 0.85, 0.50, 0.18 + 0.10 * bass_val)
        lamp_glow.add_color_stop_rgba(1, 1.0, 0.75, 0.35, 0.0)
        ctx.set_source(lamp_glow)
        ctx.paint()
        
        # 3. Vignette
        ctx.set_source(vignette)
        ctx.paint()
        
        # 4. Floating atmospheric dust motes
        for p in particles:
            py = (p['y'] - f * p['speed_y']) % height
            px = (p['x'] + f * p['speed_x'] + math.sin(f * 0.015 + p['phase']) * 12) % width
            p_alpha = p['alpha'] * (0.6 + 0.4 * bass_val)
            p_size = p['size'] * (1.0 + 0.15 * bass_val)
            
            ctx.arc(px, py, p_size, 0, 2 * math.pi)
            ctx.set_source_rgba(1.0, 0.92, 0.78, p_alpha)
            ctx.fill()
            
        # 5. Frosted Glass Lo-Fi Player HUD Card
        ctx.save()
        draw_rounded_rect(ctx, card_x, card_y, card_w, card_h, 20)
        # Deep translucent charcoal slate
        ctx.set_source_rgba(0.06, 0.07, 0.10, 0.78)
        ctx.fill_preserve()
        # Warm golden-amber accent border
        ctx.set_line_width(1.8)
        ctx.set_source_rgba(1.0, 0.80, 0.45, 0.55 + 0.20 * bass_val)
        ctx.stroke()
        ctx.restore()
        
        # 6. Spinning Vinyl / Cassette Spool Icon inside card
        spool_cx = card_x + 55
        spool_cy = card_y + 50
        spool_radius = 26.0
        rotation_angle = (f * 0.035) % (2 * math.pi)
        
        ctx.save()
        ctx.translate(spool_cx, spool_cy)
        ctx.rotate(rotation_angle)
        
        # Outer disc
        ctx.arc(0, 0, spool_radius, 0, 2 * math.pi)
        ctx.set_source_rgba(0.12, 0.13, 0.18, 0.95)
        ctx.fill_preserve()
        ctx.set_line_width(1.5)
        ctx.set_source_rgba(1.0, 0.85, 0.55, 0.7)
        ctx.stroke()
        
        # Inner vinyl grooves
        for r_groove in [13.0, 20.0]:
            ctx.arc(0, 0, r_groove, 0, 2 * math.pi)
            ctx.set_line_width(1.0)
            ctx.set_source_rgba(1.0, 1.0, 1.0, 0.15)
            ctx.stroke()
            
        # Center spindle hole
        ctx.arc(0, 0, 6.0, 0, 2 * math.pi)
        ctx.set_source_rgba(1.0, 0.78, 0.42, 0.9)
        ctx.fill()
        
        # Spool teeth notches
        for tooth in range(3):
            t_angle = tooth * (2 * math.pi / 3)
            tx = math.cos(t_angle) * 10
            ty = math.sin(t_angle) * 10
            ctx.arc(tx, ty, 2.5, 0, 2 * math.pi)
            ctx.set_source_rgba(0.06, 0.07, 0.10, 0.95)
            ctx.fill()
        ctx.restore()
        
        # 7. Typography inside card
        # Title
        ctx.select_font_face("Courier", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(24)
        ctx.move_to(card_x + 102, card_y + 44)
        ctx.set_source_rgba(1.0, 0.95, 0.88, 0.98)
        ctx.show_text(title_text)
        
        # Artist & Genre
        ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(14)
        ctx.move_to(card_x + 104, card_y + 68)
        ctx.set_source_rgba(1.0, 0.80, 0.50, 0.88)
        ctx.show_text(sub_text)
        
        # Timer display [ 01:24 / 02:22 ]
        m_cur, s_cur = int(cur_sec // 60), int(cur_sec % 60)
        m_tot, s_tot = int(duration_sec // 60), int(duration_sec % 60)
        time_str = f"[{m_cur:02d}:{s_cur:02d} / {m_tot:02d}:{s_tot:02d}]"
        
        ctx.select_font_face("Courier", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(14)
        _, _, tw_time, _, _, _ = ctx.text_extents(time_str)
        ctx.move_to(card_x + card_w - tw_time - 30, card_y + 46)
        ctx.set_source_rgba(0.85, 0.88, 0.92, 0.85)
        ctx.show_text(time_str)
        
        # REC status light
        rec_blink = math.sin(f * 0.12) > 0.0
        rec_alpha = 0.95 if rec_blink else 0.25
        rec_x = card_x + card_w - tw_time - 48
        rec_y = card_y + 41
        ctx.arc(rec_x, rec_y, 4.0, 0, 2 * math.pi)
        ctx.set_source_rgba(0.95, 0.25, 0.25, rec_alpha)
        ctx.fill()
        
        # 8. Smooth Audio-Reactive Ribbon Waveform across bottom of card
        ctx.save()
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        
        # Base horizontal guideline
        ctx.set_line_width(1.5)
        ctx.set_source_rgba(1.0, 1.0, 1.0, 0.15)
        ctx.move_to(wave_x0, wave_y_base)
        ctx.line_to(wave_x0 + wave_w, wave_y_base)
        ctx.stroke()
        
        # Undulating warm wave line
        ctx.set_line_width(2.6)
        ctx.new_path()
        for idx in range(wave_pts):
            t_ratio = idx / (wave_pts - 1)
            wx = wave_x0 + t_ratio * wave_w
            amp = wave_vals[idx] * 28.0 * math.sin(t_ratio * math.pi)
            wy = wave_y_base - amp
            if idx == 0:
                ctx.move_to(wx, wy)
            else:
                ctx.line_to(wx, wy)
                
        # Warm golden to peach gradient
        wave_grad = cairo.LinearGradient(wave_x0, wave_y_base, wave_x0 + wave_w, wave_y_base)
        wave_grad.add_color_stop_rgba(0.0, 1.0, 0.82, 0.45, 0.95)
        wave_grad.add_color_stop_rgba(0.5, 1.0, 0.55, 0.50, 0.95)
        wave_grad.add_color_stop_rgba(1.0, 0.95, 0.75, 0.95, 0.95)
        ctx.set_source(wave_grad)
        ctx.stroke_preserve()
        
        # Soft fill underneath wave
        ctx.line_to(wave_x0 + wave_w, wave_y_base)
        ctx.line_to(wave_x0, wave_y_base)
        ctx.close_path()
        wave_fill = cairo.LinearGradient(wave_x0, wave_y_base - 30, wave_x0, wave_y_base)
        wave_fill.add_color_stop_rgba(0, 1.0, 0.75, 0.45, 0.22)
        wave_fill.add_color_stop_rgba(1, 1.0, 0.75, 0.45, 0.02)
        ctx.set_source(wave_fill)
        ctx.fill()
        
        # Progress dot on wave baseline
        prog_ratio = min(1.0, cur_sec / max(duration_sec, 0.01))
        dot_x = wave_x0 + prog_ratio * wave_w
        ctx.arc(dot_x, wave_y_base, 4.5, 0, 2 * math.pi)
        ctx.set_source_rgba(1.0, 0.90, 0.65, 0.95)
        ctx.fill()
        ctx.restore()
        
        # 9. Subtle CRT Scanlines
        ctx.set_line_width(1.0)
        ctx.set_source_rgba(0.0, 0.0, 0.0, 0.035)
        for y_scan in range(0, height, 4):
            ctx.move_to(0, y_scan)
            ctx.line_to(width, y_scan)
        ctx.stroke()
        
        # Write uncompressed frame buffer to FFmpeg pipe
        proc.stdin.write(raw_data_view)
        
        now = time.time()
        if now - last_log_time >= 5.0 or f == total_frames - 1:
            fps_actual = (f + 1) / (now - t_start)
            eta_sec = (total_frames - f - 1) / max(fps_actual, 0.1)
            print(f"Render progress: frame {f+1}/{total_frames} ({((f+1)/total_frames)*100:.1f}%) | "
                  f"{fps_actual:.1f} fps | ETA: {eta_sec:.0f}s")
            last_log_time = now

    proc.stdin.close()
    proc.wait()
    t_end = time.time()
    print(f"Finished rendering in {t_end - t_start:.1f}s ({total_frames / (t_end - t_start):.1f} fps)!")
    print(f"Video saved to: {output_path}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render Lo-Fi Music Visualizer Video")
    parser.add_argument("--audio", required=True, help="Input audio file")
    parser.add_argument("--bg", required=True, help="Background image file")
    parser.add_argument("--output", required=True, help="Output MP4 file")
    parser.add_argument("--title", default="Midnight Pages", help="Track title")
    parser.add_argument("--artist", default="StudyMusic3", help="Artist name")
    parser.add_argument("--fps", type=int, default=30, help="Frames per second")
    args = parser.parse_args()
    
    render_lofi_video(args.audio, args.bg, args.output, args.title, args.artist, args.fps)
