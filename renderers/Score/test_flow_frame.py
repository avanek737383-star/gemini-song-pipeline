import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont

VW, VH = 1920, 1080
p1 = Image.open(f"{_DATA_HOME}/flow_page-1.png").convert("RGBA")
p1_scaled = p1.resize((VW, VH), Image.Resampling.LANCZOS)

# Scale factors
orig_w, orig_h = p1.size
sx = VW / orig_w
sy = VH / orig_h

# Measure 3 on page 0:
tree = ET.parse(f"{_DATA_HOME}/flow.mpos")
root = tree.getroot()
m_elements = {}
for el in root.find("elements").findall("element"):
    eid = int(el.get("id"))
    m_elements[eid] = {
        "x": (float(el.get("x")) / 96.0) * sx,
        "y": (float(el.get("y")) / 96.0) * sy,
        "sx": (float(el.get("sx")) / 96.0) * sx,
        "sy": (float(el.get("sy")) / 96.0) * sy,
        "page": int(el.get("page"))
    }

m = m_elements[2] # Measure 3
cur_x = m["x"] + 0.5 * m["sx"]
bar_top = m["y"] - 15
bar_bot = m["y"] + m["sy"] + 15

overlay = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
ov_draw = ImageDraw.Draw(overlay)

# Giant Arrow Assembly
ov_draw.line([(cur_x, bar_top), (cur_x, bar_bot)], fill=(255, 45, 45, 230), width=4)
ov_draw.line([(cur_x - 1, bar_top), (cur_x - 1, bar_bot)], fill=(255, 90, 90, 110), width=2)
ov_draw.line([(cur_x + 1, bar_top), (cur_x + 1, bar_bot)], fill=(255, 90, 90, 110), width=2)

arr_w = 28
arr_h = 20
ov_draw.polygon([
    (cur_x, bar_top + 10),
    (cur_x - arr_w // 2, bar_top - arr_h),
    (cur_x + arr_w // 2, bar_top - arr_h)
], fill=(255, 35, 35, 255), outline=(255, 255, 255, 255))

ov_draw.polygon([
    (cur_x, bar_bot - 10),
    (cur_x - arr_w // 2, bar_bot + arr_h),
    (cur_x + arr_w // 2, bar_bot + arr_h)
], fill=(40, 210, 255, 255), outline=(255, 255, 255, 255))

# HUD Pill
pill_w, pill_h = 320, 36
pill_x = VW - pill_w - 25
pill_y = 20
try:
    font_hud = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
except:
    font_hud = ImageFont.load_default()

ov_draw.rounded_rectangle([(pill_x, pill_y), (pill_x + pill_w, pill_y + pill_h)], radius=18, fill=(20, 24, 32, 210), outline=(60, 75, 100, 200), width=1)
ov_draw.text((pill_x + 22, pill_y + 8), "Measure 3/240  •  00:03/04:29", fill=(210, 225, 245, 240), font=font_hud)

frame = Image.alpha_composite(p1_scaled, overlay)
frame.convert("RGB").save(f"{_DATA_HOME}/preview_flow_frame.png")
print(f"Saved {_DATA_HOME}/preview_flow_frame.png")
