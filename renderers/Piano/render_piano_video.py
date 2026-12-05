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

def analyze_piano_audio(samples, sr, fps=30, num_wave_points=64):
    total_frames = int(len(samples) * fps / sr)
    window_size = 2048
    half_win = window_size // 2
    
    padded = np.pad(samples, (half_win, half_win), mode='constant')
    hanning = np.hanning(window_size)
    freqs = np.fft.rfftfreq(window_size, d=1.0/sr)
    
    # Piano chord & resonance band: 70 Hz to 750 Hz (fundamental piano keys)
    chord_idx = np.where((freqs >= 70) & (freqs <= 750))[0]
    
    # Overtones band: 750 Hz to 2400 Hz (harmonic chime & sparkle)
    sparkle_idx = np.where((freqs >= 750) & (freqs <= 2400))[0]
    
    # Logarithmic frequency bands tailored for piano: 70 Hz to 4500 Hz
    band_edges = np.logspace(np.log10(70), np.log10(4500), num_wave_points + 1)
    band_indices = []
    for i in range(num_wave_points):
        low_f, high_f = band_edges[i], band_edges[i+1]
        idx = np.where((freqs >= low_f) & (freqs < high_f))[0]
        if len(idx) == 0:
            idx = [np.argmin(np.abs(freqs - low_f))]
        band_indices.append(idx)
        
    chord_raw = np.zeros(total_frames, dtype=np.float32)
    sparkle_raw = np.zeros(total_frames, dtype=np.float32)
    wave_raw = np.zeros((total_frames, num_wave_points), dtype=np.float32)
    
    for f in range(total_frames):
        center_sample = int(f * sr / fps)
        chunk = padded[center_sample : center_sample + window_size] * hanning
        fft_vals = np.abs(np.fft.rfft(chunk))
        
        # Chord fundamental energy
        c_val = np.mean(fft_vals[chord_idx]) if len(chord_idx) > 0 else 0.0
        chord_raw[f] = c_val
        
        # Sparkle / melodic attack
        s_val = np.mean(fft_vals[sparkle_idx]) if len(sparkle_idx) > 0 else 0.0
        sparkle_raw[f] = s_val
        
        # Spectrum bands with human perceptual equalizing
        for i, idxs in enumerate(band_indices):
            boost = (i + 1) ** 0.40
            wave_raw[f, i] = np.mean(fft_vals[idxs]) * boost

    # Piano envelope follower:
    # Key strike has immediate crisp onset (attack 0.16)
    # Sustain pedal ring-out has smooth, ringing decay (release 0.90)
    smoothed_chord = np.zeros_like(chord_raw)
    cur_chord = 0.0
    for f in range(total_frames):
        target = chord_raw[f]
        if target > cur_chord:
            cur_chord = cur_chord * 0.16 + target * 0.84
        else:
            cur_chord = cur_chord * 0.90 + target * 0.10
        smoothed_chord[f] = cur_chord
        
    p95_chord = np.percentile(smoothed_chord, 95)
    if p95_chord > 1e-6:
        smoothed_chord = np.clip(smoothed_chord / p95_chord, 0.0, 1.5)
    else:
        smoothed_chord = np.zeros_like(smoothed_chord)
        
    # Waveform temporal smoothing
    smoothed_wave = np.zeros_like(wave_raw)
    cur_wave = np.zeros(num_wave_points, dtype=np.float32)
    for f in range(total_frames):
        target = wave_raw[f]
        attack = target > cur_wave
        cur_wave[attack] = cur_wave[attack] * 0.20 + target[attack] * 0.80
        cur_wave[~attack] = cur_wave[~attack] * 0.86 + target[~attack] * 0.14
        smoothed_wave[f] = cur_wave
        
    p95_wave = np.percentile(smoothed_wave, 96)
    if p95_wave > 1e-6:
        smoothed_wave = np.clip(smoothed_wave / p95_wave, 0.0, 1.5)
    else:
        smoothed_wave = np.zeros_like(smoothed_wave)
        
    return smoothed_chord, smoothed_wave, total_frames

def draw_rounded_rect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi/2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi/2)
    ctx.arc(x + r, y + h - r, r, math.pi/2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3*math.pi/2)
    ctx.close_path()

def render_piano_video(audio_path, bg_path, output_path, title="Quiet Focus", artist="StudyMusic3", fps=30):
    width, height = 1920, 1080
    cx, cy = width / 2, height / 2
    
    print(f"Loading and analyzing piano audio: {audio_path}")
    samples, sr = get_audio_data(audio_path)
    smoothed_chord, smoothed_wave, total_frames = analyze_piano_audio(samples, sr, fps=fps)
    duration_sec = total_frames / fps
    print(f"Audio duration: {duration_sec:.2f}s ({total_frames} frames @ {fps} fps)")
    
    # Prepare background surface
    print(f"Loading background: {bg_path}")
    bg_pil = Image.open(bg_path).resize((width, height), Image.Resampling.LANCZOS)
    temp_bg_png = f"/tmp/piano_bg_{int(time.time()*1000)}.png"
    bg_pil.save(temp_bg_png)
    bg_surface = cairo.ImageSurface.create_from_png(temp_bg_png)
    
    # Floating sunbeam dust particles
    np.random.seed(314)
    num_particles = 75
    particles = []
    for _ in range(num_particles):
        particles.append({
            'x': np.random.uniform(0, width),
            'y': np.random.uniform(0, height),
            'speed_y': np.random.uniform(0.18, 0.65),
            'speed_x': np.random.uniform(-0.10, 0.20),
            'phase': np.random.uniform(0, math.pi * 2),
            'size': np.random.uniform(1.6, 4.0),
            'alpha': np.random.uniform(0.20, 0.65),
        })
        
    # Setup FFmpeg output pipe with hardware-accelerated VideoToolbox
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
    
    # Vignette
    vignette = cairo.RadialGradient(cx, cy, width * 0.32, cx, cy, width * 0.76)
    vignette.add_color_stop_rgba(0, 0, 0, 0, 0.04)
    vignette.add_color_stop_rgba(1, 0.02, 0.03, 0.06, 0.68)
    
    # HUD Card geometry in top-left
    card_x, card_y, card_w, card_h = 75, 75, 620, 150
    wave_pts = smoothed_wave.shape[1]
    wave_w = card_w - 60
    wave_x0 = card_x + 30
    wave_y_base = card_y + 110
    
    title_text = title.upper()
    sub_text = f"{artist}  •  Acoustic Piano & Ambience"
    
    t_start = time.time()
    last_log_time = t_start
    
    for f in range(total_frames):
        chord_val = smoothed_chord[f]
        wave_vals = smoothed_wave[f]
        cur_sec = f / fps
        
        # 1. Background with gentle breathing zoom
        ctx.save()
        bg_scale = 1.0 + 0.005 * chord_val
        ctx.translate(cx, cy)
        ctx.scale(bg_scale, bg_scale)
        ctx.translate(-cx, -cy)
        ctx.set_source_surface(bg_surface, 0, 0)
        ctx.paint()
        ctx.restore()
        
        # 2. Ambient sunbeam lighting (swells when rich chords are struck)
        # Soft golden sunbeam glow streaming diagonally from upper-center/right
        sunbeam = cairo.RadialGradient(cx * 1.1, cy * 0.4, 60, cx * 1.1, cy * 0.6, 750)
        sunbeam.add_color_stop_rgba(0, 1.0, 0.90, 0.65, 0.16 + 0.10 * chord_val)
        sunbeam.add_color_stop_rgba(1, 1.0, 0.82, 0.45, 0.0)
        ctx.set_source(sunbeam)
        ctx.paint()
        
        # 3. Cinematic vignette
        ctx.set_source(vignette)
        ctx.paint()
        
        # 4. Floating sunbeam particles
        for p in particles:
            py = (p['y'] - f * p['speed_y']) % height
            px = (p['x'] + f * p['speed_x'] + math.sin(f * 0.012 + p['phase']) * 14) % width
            p_alpha = p['alpha'] * (0.65 + 0.35 * chord_val)
            p_size = p['size'] * (1.0 + 0.12 * chord_val)
            
            ctx.arc(px, py, p_size, 0, 2 * math.pi)
            ctx.set_source_rgba(1.0, 0.95, 0.80, p_alpha)
            ctx.fill()
            
        # 5. Frosted Glass HUD Card
        ctx.save()
        draw_rounded_rect(ctx, card_x, card_y, card_w, card_h, 20)
        # Translucent obsidian slate
        ctx.set_source_rgba(0.05, 0.06, 0.09, 0.76)
        ctx.fill_preserve()
        # Warm golden-amber accent border
        ctx.set_line_width(1.8)
        ctx.set_source_rgba(1.0, 0.82, 0.48, 0.55 + 0.20 * chord_val)
        ctx.stroke()
        ctx.restore()
        
        # 6. Spinning Piano / Metronome Vinyl Spool
        spool_cx = card_x + 55
        spool_cy = card_y + 50
        spool_radius = 26.0
        rotation_angle = (f * 0.030) % (2 * math.pi)
        
        ctx.save()
        ctx.translate(spool_cx, spool_cy)
        ctx.rotate(rotation_angle)
        
        # Outer disc
        ctx.arc(0, 0, spool_radius, 0, 2 * math.pi)
        ctx.set_source_rgba(0.12, 0.14, 0.18, 0.95)
        ctx.fill_preserve()
        ctx.set_line_width(1.5)
        ctx.set_source_rgba(1.0, 0.85, 0.55, 0.70)
        ctx.stroke()
        
        # Inner grooves
        for r_groove in [13.0, 20.0]:
            ctx.arc(0, 0, r_groove, 0, 2 * math.pi)
            ctx.set_line_width(1.0)
            ctx.set_source_rgba(1.0, 1.0, 1.0, 0.14)
            ctx.stroke()
            
        # Center spindle hole
        ctx.arc(0, 0, 6.0, 0, 2 * math.pi)
        ctx.set_source_rgba(1.0, 0.82, 0.48, 0.90)
        ctx.fill()
        
        # Teeth notches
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
        ctx.set_source_rgba(1.0, 0.96, 0.90, 0.98)
        ctx.show_text(title_text)
        
        # Subtitle
        ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(14)
        ctx.move_to(card_x + 104, card_y + 68)
        ctx.set_source_rgba(1.0, 0.82, 0.52, 0.88)
        ctx.show_text(sub_text)
        
        # Timer display [ mm:ss / mm:ss ]
        m_cur, s_cur = int(cur_sec // 60), int(cur_sec % 60)
        m_tot, s_tot = int(duration_sec // 60), int(duration_sec % 60)
        time_str = f"[{m_cur:02d}:{s_cur:02d} / {m_tot:02d}:{s_tot:02d}]"
        
        ctx.select_font_face("Courier", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(14)
        _, _, tw_time, _, _, _ = ctx.text_extents(time_str)
        ctx.move_to(card_x + card_w - tw_time - 30, card_y + 46)
        ctx.set_source_rgba(0.86, 0.89, 0.94, 0.85)
        ctx.show_text(time_str)
        
        # Gentle pulsing focus status indicator
        focus_pulse = math.sin(f * 0.10) > 0.0
        focus_alpha = 0.95 if focus_pulse else 0.35
        ind_x = card_x + card_w - tw_time - 48
        ind_y = card_y + 41
        ctx.arc(ind_x, ind_y, 4.0, 0, 2 * math.pi)
        ctx.set_source_rgba(0.98, 0.78, 0.35, focus_alpha)
        ctx.fill()
        
        # 8. Harmonic Audio Ribbon Waveform
        ctx.save()
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        
        # Base horizontal guideline
        ctx.set_line_width(1.5)
        ctx.set_source_rgba(1.0, 1.0, 1.0, 0.14)
        ctx.move_to(wave_x0, wave_y_base)
        ctx.line_to(wave_x0 + wave_w, wave_y_base)
        ctx.stroke()
        
        # Smooth ribbon curve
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
                
        # Warm golden-amber gradient
        wave_grad = cairo.LinearGradient(wave_x0, wave_y_base, wave_x0 + wave_w, wave_y_base)
        wave_grad.add_color_stop_rgba(0.0, 1.0, 0.84, 0.48, 0.95)
        wave_grad.add_color_stop_rgba(0.5, 1.0, 0.65, 0.45, 0.95)
        wave_grad.add_color_stop_rgba(1.0, 0.98, 0.80, 0.90, 0.95)
        ctx.set_source(wave_grad)
        ctx.stroke_preserve()
        
        # Soft fill underneath wave
        ctx.line_to(wave_x0 + wave_w, wave_y_base)
        ctx.line_to(wave_x0, wave_y_base)
        ctx.close_path()
        wave_fill = cairo.LinearGradient(wave_x0, wave_y_base - 30, wave_x0, wave_y_base)
        wave_fill.add_color_stop_rgba(0, 1.0, 0.80, 0.45, 0.22)
        wave_fill.add_color_stop_rgba(1, 1.0, 0.80, 0.45, 0.02)
        ctx.set_source(wave_fill)
        ctx.fill()
        
        # Progress dot on wave baseline
        prog_ratio = min(1.0, cur_sec / max(duration_sec, 0.01))
        dot_x = wave_x0 + prog_ratio * wave_w
        ctx.arc(dot_x, wave_y_base, 4.5, 0, 2 * math.pi)
        ctx.set_source_rgba(1.0, 0.92, 0.68, 0.95)
        ctx.fill()
        ctx.restore()
        
        # 9. Soft CRT horizontal scanlines
        ctx.set_line_width(1.0)
        ctx.set_source_rgba(0.0, 0.0, 0.0, 0.030)
        for y_scan in range(0, height, 4):
            ctx.move_to(0, y_scan)
            ctx.line_to(width, y_scan)
        ctx.stroke()
        
        # Stream raw frame buffer to FFmpeg pipe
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
    parser = argparse.ArgumentParser(description="Render Piano Music Visualizer Video")
    parser.add_argument("--audio", required=True, help="Input audio file")
    parser.add_argument("--bg", required=True, help="Background image file")
    parser.add_argument("--output", required=True, help="Output MP4 file")
    parser.add_argument("--title", default="Quiet Focus", help="Track title")
    parser.add_argument("--artist", default="StudyMusic3", help="Artist name")
    parser.add_argument("--fps", type=int, default=30, help="Frames per second")
    args = parser.parse_args()
    
    render_piano_video(args.audio, args.bg, args.output, args.title, args.artist, args.fps)
