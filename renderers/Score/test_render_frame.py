import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import os
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont
import numpy as np

# Load score page 1 (page 0)
page_img = Image.open(f"{_DATA_HOME}/piano_page-1.png").convert("RGBA")
PW, PH = page_img.size

# Target video dimensions: 1920 x 1080
VW, VH = 1920, 1080
HEADER_H = 100

# Canvas
canvas = Image.new("RGBA", (VW, VH), (24, 26, 32, 255)) # Dark charcoal slate background
draw = ImageDraw.Draw(canvas)

# Title banner
draw.rectangle([(0, 0), (VW, HEADER_H)], fill=(18, 20, 24, 255))
draw.line([(0, HEADER_H), (VW, HEADER_H)], fill=(45, 50, 65, 255), width=2)

# Load font
try:
    font_title = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 36)
    font_sub = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
    font_badge = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
except:
    font_title = ImageFont.load_default()
    font_sub = ImageFont.load_default()
    font_badge = ImageFont.load_default()

draw.text((40, 25), "Swingin' in the Moonlight", fill=(255, 255, 255, 255), font=font_title)
draw.text((40, 68), "Part: Piano  •  Measure 1 / 149", fill=(160, 170, 190, 255), font=font_sub)

# Badge
badge_text = "AI ISOLATED STEM & NOTATION"
draw.rounded_rectangle([(VW - 340, 32), (VW - 40, 72)], radius=6, fill=(35, 45, 70, 255), outline=(70, 110, 200, 255), width=1)
draw.text((VW - 325, 42), badge_text, fill=(130, 180, 255, 255), font=font_badge)

# Suppose active system is System 1 (y=214.6, height=189.7)
# Center system 1 vertically in the viewport:
# Viewport Y from HEADER_H to VH (height = 980)
# Center of viewport = HEADER_H + 980/2 = 590
# System 1 center = 214.6 + 189.7/2 = 309.5
# We paste page_img at page_x = (VW - PW) // 2 = (1920 - 1700)//2 = 110
page_x = (VW - PW) // 2
target_center_y = 590
system_center_y = 310
camera_y = system_center_y - (target_center_y - HEADER_H) # page coordinate at top of viewport

# Crop visible portion of page
crop_top = max(0, int(camera_y))
crop_bottom = min(PH, int(camera_y + (VH - HEADER_H)))
view_h = crop_bottom - crop_top

page_crop = page_img.crop((0, crop_top, PW, crop_bottom))

# Sheet paper border & shadow
paper_bg = Image.new("RGBA", (PW + 16, view_h + 16), (10, 10, 15, 120))
canvas.paste(paper_bg, (page_x - 8, HEADER_H + 4), paper_bg)
canvas.paste(page_crop, (page_x, HEADER_H))

# Now draw Note Tracking Arrows on System 1!
# Suppose active note is at x=23152/72 = 321.5, y=15448/72 = 214.6, sy=13658/72 = 189.7
note_x = page_x + 321.5
note_top_y = HEADER_H + (214.6 - crop_top)
note_bottom_y = note_top_y + 189.7

# Draw glowing playhead line
overlay = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
ov_draw = ImageDraw.Draw(overlay)
ov_draw.line([(note_x, note_top_y - 25), (note_x, note_bottom_y + 25)], fill=(255, 60, 60, 160), width=3)

# Top Arrow: Red pointing DOWN (▼)
arrow_size = 18
p1 = (note_x, note_top_y - 4)
p2 = (note_x - arrow_size * 0.7, note_top_y - 4 - arrow_size)
p3 = (note_x + arrow_size * 0.7, note_top_y - 4 - arrow_size)
ov_draw.polygon([p1, p2, p3], fill=(255, 45, 45, 240), outline=(255, 255, 255, 255))

# Bottom Arrow: Cyan/Gold pointing UP (▲)
p1_b = (note_x, note_bottom_y + 4)
p2_b = (note_x - arrow_size * 0.7, note_bottom_y + 4 + arrow_size)
p3_b = (note_x + arrow_size * 0.7, note_bottom_y + 4 + arrow_size)
ov_draw.polygon([p1_b, p2_b, p3_b], fill=(45, 215, 255, 240), outline=(255, 255, 255, 255))

canvas = Image.alpha_composite(canvas, overlay)
canvas.convert("RGB").save(f"{_DATA_HOME}/preview_frame.png")
print(f"Saved {_DATA_HOME}/preview_frame.png")
