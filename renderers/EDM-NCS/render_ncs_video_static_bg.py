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

def analyze_audio(samples, sr, fps=30, num_bars_half=45):
    total_frames = int(len(samples) * fps / sr)
    window_size = 2048
    half_win = window_size // 2
    
    padded = np.pad(samples, (half_win, half_win), mode='constant')
    hanning = np.hanning(window_size)
    
    freqs = np.fft.rfftfreq(window_size, d=1.0/sr)
    
    # Logarithmic frequency bands from 40Hz to 12000Hz
    band_edges = np.logspace(np.log10(40), np.log10(12000), num_bars_half + 1)
    band_indices = []
    for i in range(num_bars_half):
        low_f, high_f = band_edges[i], band_edges[i+1]
        idx = np.where((freqs >= low_f) & (freqs < high_f))[0]
        if len(idx) == 0:
            idx = [np.argmin(np.abs(freqs - low_f))]
        band_indices.append(idx)
        
    # Kick/Bass band: 25 - 135 Hz
    bass_idx = np.where((freqs >= 25) & (freqs <= 135))[0]
    
    bars_history = np.zeros((total_frames, num_bars_half * 2), dtype=np.float32)
    bass_history = np.zeros(total_frames, dtype=np.float32)
    
    for f in range(total_frames):
        center_sample = int(f * sr / fps)
        chunk = padded[center_sample : center_sample + window_size] * hanning
        fft_vals = np.abs(np.fft.rfft(chunk))
        
        # Bass energy
        b_val = np.mean(fft_vals[bass_idx]) if len(bass_idx) > 0 else 0.0
        bass_history[f] = b_val
        
        # Spectrum bands with human hearing curve correction
        band_vals = np.zeros(num_bars_half, dtype=np.float32)
        for i, idxs in enumerate(band_indices):
            boost = (i + 1) ** 0.58
            band_vals[i] = np.mean(fft_vals[idxs]) * boost
            
        # Symmetrical mirror
        full_bars = np.concatenate([band_vals[::-1], band_vals])
        bars_history[f] = full_bars
        
    # Envelope follower for bass (fast attack, natural release)
    smoothed_bass = np.zeros_like(bass_history)
    cur_bass = 0.0
    for f in range(total_frames):
        target = bass_history[f]
        if target > cur_bass:
            cur_bass = cur_bass * 0.35 + target * 0.65
        else:
            cur_bass = cur_bass * 0.84 + target * 0.16
        smoothed_bass[f] = cur_bass
        
    p95_bass = np.percentile(smoothed_bass, 95)
    if p95_bass > 1e-6:
        smoothed_bass = np.clip(smoothed_bass / p95_bass, 0.0, 1.8)
    else:
        smoothed_bass = np.zeros_like(smoothed_bass)
        
    # Temporal smoothing for bars
    smoothed_bars = np.zeros_like(bars_history)
    cur_bars = np.zeros(num_bars_half * 2, dtype=np.float32)
    for f in range(total_frames):
        target = bars_history[f]
        attack = target > cur_bars
        cur_bars[attack] = cur_bars[attack] * 0.28 + target[attack] * 0.72
        cur_bars[~attack] = cur_bars[~attack] * 0.81 + target[~attack] * 0.19
        smoothed_bars[f] = cur_bars
        
    p95_bars = np.percentile(smoothed_bars, 96)
    if p95_bars > 1e-6:
        smoothed_bars = np.clip(smoothed_bars / p95_bars, 0.0, 2.2)
    else:
        smoothed_bars = np.zeros_like(smoothed_bars)
        
    return smoothed_bass, smoothed_bars, total_frames

def create_circular_surface(pil_image, diameter, zoom_crop=1.0):
    # Center crop square with optional zoom
    w, h = pil_image.size
    min_dim = min(w, h)
    crop_size = int(min_dim / zoom_crop)
    cx, cy = w // 2, h // 2
    left = max(0, cx - crop_size // 2)
    top = max(0, cy - crop_size // 2)
    right = min(w, left + crop_size)
    bottom = min(h, top + crop_size)
    cropped = pil_image.crop((left, top, right, bottom))
    resized = cropped.resize((diameter, diameter), Image.Resampling.LANCZOS)
    
    rgba = np.array(resized.convert('RGBA'))
    bgra = np.empty_like(rgba)
    bgra[..., 0] = rgba[..., 2] # B
    bgra[..., 1] = rgba[..., 1] # G
    bgra[..., 2] = rgba[..., 0] # R
    bgra[..., 3] = rgba[..., 3] # A
    
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, diameter, diameter)
    ctx = cairo.Context(surface)
    img_surf = cairo.ImageSurface.create_for_data(bgra, cairo.FORMAT_ARGB32, diameter, diameter, diameter * 4)
    
    # Clip circular
    ctx.arc(diameter / 2, diameter / 2, diameter / 2, 0, 2 * math.pi)
    ctx.clip()
    ctx.set_source_surface(img_surf, 0, 0)
    ctx.paint()
    
    # Subtle inner vignette on circle
    rad_pat = cairo.RadialGradient(diameter/2, diameter/2, diameter * 0.35, diameter/2, diameter/2, diameter/2)
    rad_pat.add_color_stop_rgba(0, 0, 0, 0, 0.0)
    rad_pat.add_color_stop_rgba(1, 0, 0, 0, 0.35)
    ctx.set_source(rad_pat)
    ctx.paint()
    
    return surface

def get_theme_colors(theme, t):
    # t in [0, 1] around the circle
    if theme == 'cyber_neon':
        # Electric Blue to Neon Magenta
        r = 0.0 * (1 - t) + 1.0 * t
        g = 0.85 * (1 - t) + 0.0 * t
        b = 1.0 * (1 - t) + 0.65 * t
    elif theme == 'gold_ember' or theme == 'sunrise':
        # Radiant Gold to Coral Crimson
        r = 1.0
        g = 0.85 * (1 - t) + 0.25 * t
        b = 0.1 * (1 - t) + 0.4 * t
    elif theme == 'sunset_purple':
        # Violet to Electric Coral
        r = 0.85 * (1 - t) + 1.0 * t
        g = 0.15 * (1 - t) + 0.5 * t
        b = 1.0 * (1 - t) + 0.2 * t
    elif theme == 'celestial_zenith':
        # Deep Electric Cyan to Neon Lavender
        r = 0.1 * (1 - t) + 0.85 * t
        g = 0.9 * (1 - t) + 0.3 * t
        b = 1.0
    elif theme == 'electric_cyan':
        # Glowing Teal to Electric Deep Blue
        r = 0.0 * (1 - t) + 0.15 * t
        g = 1.0 * (1 - t) + 0.45 * t
        b = 0.9 * (1 - t) + 1.0 * t
    elif theme == 'red_white_blue':
        # Electric Red through Pure Silver/White to Luminous Royal Cyan-Blue
        if t < 0.5:
            f = t / 0.5
            r = 1.0 * (1 - f) + 1.0 * f
            g = 0.15 * (1 - f) + 1.0 * f
            b = 0.25 * (1 - f) + 1.0 * f
        else:
            f = (t - 0.5) / 0.5
            r = 1.0 * (1 - f) + 0.1 * f
            g = 1.0 * (1 - f) + 0.65 * f
            b = 1.0 * (1 - f) + 1.0 * f
    else: # 'cyan_pink' - Classic NCS
        r = 0.0 * (1 - t) + 0.98 * t
        g = 0.95 * (1 - t) + 0.15 * t
        b = 1.0 * (1 - t) + 0.55 * t
    return r, g, b

def render_video(audio_path, bg_path, center_art_path, output_path, title, artist, theme='cyan_pink', fps=30):
    width, height = 1920, 1080
    cx, cy = width / 2, height / 2
    
    print(f"Loading and analyzing audio: {audio_path}")
    samples, sr = get_audio_data(audio_path)
    smoothed_bass, smoothed_bars, total_frames = analyze_audio(samples, sr, fps=fps)
    duration_sec = total_frames / fps
    print(f"Audio duration: {duration_sec:.2f}s ({total_frames} frames @ {fps} fps)")
    
    # Prepare background surface (CLEAR, NOT BLURRED, ROCK SOLID)
    print(f"Loading background: {bg_path}")
    bg_pil = Image.open(bg_path).convert('RGB').resize((width, height), Image.Resampling.LANCZOS)
    temp_bg_png = f"/tmp/bg_{int(time.time()*1000)}_{os.getpid()}.png"
    bg_pil.save(temp_bg_png)
    bg_surface = cairo.ImageSurface.create_from_png(temp_bg_png)
    
    # Prepare center artwork
    center_surf = None
    if center_art_path and os.path.exists(center_art_path):
        print(f"Loading center artwork: {center_art_path}")
        art_pil = Image.open(center_art_path)
        center_surf = create_circular_surface(art_pil, 500, zoom_crop=1.0)
        
    # Particle system (gentle ambient drifting, stable)
    np.random.seed(42)
    particles = []
    for _ in range(70):
        particles.append({
            'x': np.random.uniform(0, width),
            'y': np.random.uniform(0, height),
            'speed': np.random.uniform(0.6, 2.0),
            'phase': np.random.uniform(0, math.pi * 2),
            'size': np.random.uniform(2.0, 4.5),
            'alpha': np.random.uniform(0.25, 0.65),
            'r': 0.0 if theme in ['cyan_pink', 'electric_cyan'] else (1.0 if theme in ['gold_ember', 'sunrise'] else 0.5),
            'g': 0.95 if theme in ['cyan_pink', 'electric_cyan'] else (0.8 if theme in ['gold_ember', 'sunrise'] else 0.7),
            'b': 1.0,
        })
        
    # Setup FFmpeg output pipe with hardware accelerated encoding
    print(f"Starting FFmpeg encoder output to: {output_path}")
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
    
    base_radius = 175.0
    max_bar_length = 165.0
    num_bars = smoothed_bars.shape[1]
    angle_step = (2 * math.pi) / num_bars
    
    # Pre-compute angles, cos/sin tables, and colors
    bar_angles = [i * angle_step - math.pi / 2 for i in range(num_bars)]
    cos_table = [math.cos(a) for a in bar_angles]
    sin_table = [math.sin(a) for a in bar_angles]
    bar_colors = []
    for a in bar_angles:
        t_col = (math.sin(a) + 1.0) / 2.0
        bar_colors.append(get_theme_colors(theme, t_col))
        
    glow_r, glow_g, glow_b = get_theme_colors(theme, 0.5)
    
    # Precompute typography extents
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(36)
    title_text = title.upper()
    _, _, t_w, _, _, _ = ctx.text_extents(title_text)
    
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(20)
    sub_text = f"{artist}  •  NoCopyrightSounds Visualizer"
    _, _, s_w, _, _, _ = ctx.text_extents(sub_text)
    
    # Vignette
    vignette = cairo.RadialGradient(cx, cy, width * 0.22, cx, cy, width * 0.70)
    vignette.add_color_stop_rgba(0, 0, 0, 0, 0.15)
    vignette.add_color_stop_rgba(1, 0, 0, 0, 0.78)
    
    t_start = time.time()
    last_log_time = t_start
    
    for f in range(total_frames):
        bass_val = smoothed_bass[f]
        bars = smoothed_bars[f]
        
        # 1. Background (ROCK SOLID & CLEAR - NO ZOOM, NO VIBRATION, NO PULSE)
        ctx.set_source_surface(bg_surface, 0, 0)
        ctx.paint()
        
        # 2. Vignette (Dark cinematic edge)
        ctx.set_source(vignette)
        ctx.paint()
        
        # 3. Ambient particles (Gentle ambient drift, stable)
        for p in particles:
            py = (p['y'] - f * p['speed']) % height
            px = (p['x'] + math.sin(f * 0.02 + p['phase']) * 14) % width
            ctx.arc(px, py, p['size'], 0, 2 * math.pi)
            ctx.set_source_rgba(p['r'], p['g'], p['b'], p['alpha'])
            ctx.fill()
            
        # 4. Circular visualizer dynamic radius (Bass pulse ONLY on the circle)
        r_center = base_radius + bass_val * 34.0
        
        # Outer glow ring
        ctx.save()
        ctx.arc(cx, cy, r_center + 4, 0, 2 * math.pi)
        glow_r, glow_g, glow_b = get_theme_colors(theme, 0.5)
        ctx.set_source_rgba(glow_r, glow_g, glow_b, 0.30 * bass_val)
        ctx.set_line_width(22)
        ctx.stroke()
        ctx.restore()
        
        # 5. Radial spectrum bars
        for i, bar_height in enumerate(bars):
            bar_len = bar_height * max_bar_length
            if bar_len < 3:
                bar_len = 3
                
            c_val = cos_table[i]
            s_val = sin_table[i]
            x_start = cx + r_center * c_val
            y_start = cy + r_center * s_val
            x_end = cx + (r_center + bar_len) * c_val
            y_end = cy + (r_center + bar_len) * s_val
            r_col, g_col, b_col = bar_colors[i]
            
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            ctx.set_line_width(4.5)
            ctx.move_to(x_start, y_start)
            ctx.line_to(x_end, y_end)
            ctx.set_source_rgba(r_col, g_col, b_col, 0.94)
            ctx.stroke()
            
        # 6. Center artwork inside circle
        if center_surf:
            ctx.save()
            ctx.translate(cx, cy)
            scale_art = (r_center * 2) / center_surf.get_width()
            ctx.scale(scale_art, scale_art)
            ctx.translate(-center_surf.get_width() / 2, -center_surf.get_height() / 2)
            ctx.set_source_surface(center_surf, 0, 0)
            ctx.paint()
            ctx.restore()
        else:
            ctx.arc(cx, cy, r_center, 0, 2 * math.pi)
            ctx.set_source_rgba(0.06, 0.06, 0.10, 0.88)
            ctx.fill()
            
        # Center border ring
        ctx.arc(cx, cy, r_center, 0, 2 * math.pi)
        ctx.set_line_width(4.0)
        ctx.set_source_rgba(1.0, 1.0, 1.0, 0.95)
        ctx.stroke()
        
        # 7. Modern typography
        ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(36)
        
        # Title drop shadow
        ctx.move_to(cx - t_w / 2, height - 90)
        ctx.set_source_rgba(0.0, 0.0, 0.0, 0.65)
        ctx.show_text(title_text)
        # Title text
        ctx.move_to(cx - t_w / 2 - 1, height - 91)
        ctx.set_source_rgba(1.0, 1.0, 1.0, 0.96)
        ctx.show_text(title_text)
        
        # Subtitle
        ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(20)
        ctx.move_to(cx - s_w / 2, height - 58)
        ctx.set_source_rgba(glow_r, glow_g, glow_b, 0.90)
        ctx.show_text(sub_text)
        
        # Progress bar
        progress = f / max(total_frames, 1)
        bar_w = 480
        bar_y = height - 38
        ctx.set_line_width(3.0)
        ctx.move_to(cx - bar_w/2, bar_y)
        ctx.line_to(cx + bar_w/2, bar_y)
        ctx.set_source_rgba(1.0, 1.0, 1.0, 0.22)
        ctx.stroke()
        if progress > 0.001:
            ctx.move_to(cx - bar_w/2, bar_y)
            ctx.line_to(cx - bar_w/2 + bar_w * progress, bar_y)
            ctx.set_source_rgba(glow_r, glow_g, glow_b, 0.90)
            ctx.stroke()
            
        # Write frame to FFmpeg stdin
        proc.stdin.write(raw_data_view)
        
        # Periodic progress report
        cur_t = time.time()
        if cur_t - last_log_time > 10.0 or f == total_frames - 1:
            fps_speed = (f + 1) / max(cur_t - t_start, 0.001)
            percent = (f + 1) / total_frames * 100
            print(f"Progress: {percent:.1f}% ({f+1}/{total_frames} frames) at {fps_speed:.1f} fps")
            last_log_time = cur_t
            
    proc.stdin.close()
    proc.wait()
    if os.path.exists(temp_bg_png):
        try:
            os.remove(temp_bg_png)
        except OSError:
            pass
    total_time = time.time() - t_start
    print(f"Finished rendering in {total_time:.1f}s! Video saved to: {output_path}")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Render NCS EDM Visualizer Video (Static Background)")
    parser.add_argument('--audio', required=True, help="Input audio file")
    parser.add_argument('--bg', required=True, help="Background wallpaper image")
    parser.add_argument('--center-art', default=None, help="Center circular artwork")
    parser.add_argument('--output', required=True, help="Output MP4 file")
    parser.add_argument('--title', default="Track Title", help="Track title")
    parser.add_argument('--artist', default="Artist", help="Artist name")
    parser.add_argument('--theme', default="cyan_pink", choices=['cyan_pink', 'cyber_neon', 'gold_ember', 'sunrise', 'sunset_purple', 'celestial_zenith', 'electric_cyan', 'red_white_blue'], help="Color theme")
    parser.add_argument('--fps', type=int, default=30, help="Frame rate")
    args = parser.parse_args()
    
    render_video(
        audio_path=args.audio,
        bg_path=args.bg,
        center_art_path=args.center_art,
        output_path=args.output,
        title=args.title,
        artist=args.artist,
        theme=args.theme,
        fps=args.fps
    )
