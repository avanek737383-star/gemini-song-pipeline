import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw

VW, VH = 1920, 1080
p1_trimmed = Image.open(f"{_DATA_HOME}/preview_trimmed_p1.png").convert("RGBA")

# Measure on page 1:
tree = ET.parse(f"{_DATA_HOME}/flow.mpos")
elements = tree.getroot().find("elements").findall("element")
p1_elements = [el for el in elements if int(el.get("page")) == 1]

el = p1_elements[2] # 3rd measure on page 1
orig_w = 1346
crop_y0 = 30
crop_h = 605
sx = VW / orig_w
sy = VH / crop_h

m_x = (float(el.get("x")) / 96.0) * sx
m_y = ((float(el.get("y")) / 96.0) - crop_y0) * sy
m_sx = (float(el.get("sx")) / 96.0) * sx
m_sy = (float(el.get("sy")) / 96.0) * sy

cur_x = m_x + 0.5 * m_sx
bar_top = max(10, m_y - 12)
bar_bot = min(VH - 10, m_y + m_sy + 12)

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

frame = Image.alpha_composite(p1_trimmed, overlay)
frame.convert("RGB").save(f"{_DATA_HOME}/preview_trimmed_arrow.png")
print("Saved preview_trimmed_arrow.png")
