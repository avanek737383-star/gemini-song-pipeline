import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont

# Load ensemble page 2 (page index 1, which has full system)
page_img = Image.open(f"{_DATA_HOME}/ensemble_page-2.png").convert("RGBA")
PW, PH = page_img.size
print(f"Page size: {PW}x{PH}")

# Target video: 1920x1080
VW, VH = 1920, 1080
HEADER_H = 90
VIEW_H = VH - HEADER_H # 990

# Canvas
canvas = Image.new("RGBA", (VW, VH), (22, 24, 30, 255))
draw = ImageDraw.Draw(canvas)

# Scale page to fit cleanly in viewport height if system is ~1240px tall:
# If PH=1650, scale down to fit 950px height:
scale = 950.0 / 1240.0
new_pw = int(PW * scale)
new_ph = int(PH * scale)
scaled_page = page_img.resize((new_pw, new_ph), Image.Resampling.LANCZOS)

page_x = (VW - new_pw) // 2
page_y = HEADER_H + 20

canvas.paste(scaled_page, (page_x, page_y))

# Measure 3 on page 1 (Measure 4 in song): x=185, y=161, sx=368, sy=1240
# Scaled coordinates:
m_x = page_x + int(185.0 * scale)
m_y = page_y + int(160.9 * scale)
m_sx = int(368.6 * scale)
m_sy = int(1240.1 * scale)

# Giant unified arrow cursor:
# Position halfway through measure:
prog = 0.5
bar_x = m_x + int(prog * m_sx)
bar_top = m_y - 25
bar_bot = m_y + m_sy + 25

overlay = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
ov_draw = ImageDraw.Draw(overlay)

# Glowing vertical trunk
ov_draw.line([(bar_x, bar_top), (bar_x, bar_bot)], fill=(255, 60, 60, 220), width=4)

# Giant Top Arrow (▼) pointing down through all parts
arr_w = 32
arr_h = 24
ov_draw.polygon([
    (bar_x, bar_top + 15),
    (bar_x - arr_w // 2, bar_top - arr_h),
    (bar_x + arr_w // 2, bar_top - arr_h)
], fill=(255, 45, 45, 255), outline=(255, 255, 255, 255))

# Giant Bottom Arrow (▲) pointing up through all parts
ov_draw.polygon([
    (bar_x, bar_bot - 15),
    (bar_x - arr_w // 2, bar_bot + arr_h),
    (bar_x + arr_w // 2, bar_bot + arr_h)
], fill=(45, 215, 255, 255), outline=(255, 255, 255, 255))

canvas = Image.alpha_composite(canvas, overlay)

# Header
try:
    font_title = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 32)
    font_sub = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
except:
    font_title = ImageFont.load_default()
    font_sub = ImageFont.load_default()

draw = ImageDraw.Draw(canvas)
draw.rectangle([(0, 0), (VW, HEADER_H)], fill=(16, 18, 22, 255))
draw.line([(0, HEADER_H), (VW, HEADER_H)], fill=(50, 55, 70, 255), width=2)
draw.text((45, 18), "Swingin' in the Moonlight — Full Ensemble Conductor Score", fill=(255, 255, 255, 255), font=font_title)
draw.text((45, 58), "All Parts Merged (Vocals • Brass & Winds • Guitar • Piano • Bass) • Measure 4", fill=(160, 175, 195, 255), font=font_sub)

canvas.convert("RGB").save(f"{_DATA_HOME}/preview_ensemble_frame.png")
print(f"Saved {_DATA_HOME}/preview_ensemble_frame.png")
