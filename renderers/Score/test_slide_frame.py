import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont

# Video dimensions: 1920 x 1080
VW, VH = 1920, 1080

p1 = Image.open(f"{_DATA_HOME}/wide_clean_page-1.png").convert("RGBA")
p2 = Image.open(f"{_DATA_HOME}/wide_clean_page-2.png").convert("RGBA")

# Resize both to exact 1920x1080
p1_scaled = p1.resize((VW, VH), Image.Resampling.LANCZOS)
p2_scaled = p2.resize((VW, VH), Image.Resampling.LANCZOS)

# Test a transition frame at 50% transition:
alpha = 0.5 # 50% between p1 and p2
offset_x = int(alpha * 200) # 200px slide

# Composite
frame = Image.new("RGBA", (VW, VH), (255, 255, 255, 255))
# Outgoing page slides left and fades
p1_trans = p1_scaled.copy()
p1_trans.putalpha(int(255 * (1.0 - alpha)))
frame.paste(p1_trans, (-offset_x, 0), p1_trans)

# Incoming page slides in from right and fades in
p2_trans = p2_scaled.copy()
p2_trans.putalpha(int(255 * alpha))
frame.paste(p2_trans, (200 - offset_x, 0), p2_trans)

# Draw Giant Unified Arrow
arr_x = 200 - offset_x + 150
arr_top = 40
arr_bot = VH - 40
arr_w = 32
arr_h = 24

overlay = Image.new("RGBA", (VW, VH), (0, 0, 0, 0))
ov_draw = ImageDraw.Draw(overlay)
ov_draw.line([(arr_x, arr_top), (arr_x, arr_bot)], fill=(255, 45, 45, 230), width=5)
# Top arrow
ov_draw.polygon([
    (arr_x, arr_top + 10),
    (arr_x - arr_w // 2, arr_top - arr_h),
    (arr_x + arr_w // 2, arr_top - arr_h)
], fill=(255, 30, 30, 255), outline=(255, 255, 255, 255))
# Bottom arrow
ov_draw.polygon([
    (arr_x, arr_bot - 10),
    (arr_x - arr_w // 2, arr_bot + arr_h),
    (arr_x + arr_w // 2, arr_bot + arr_h)
], fill=(40, 210, 255, 255), outline=(255, 255, 255, 255))

frame = Image.alpha_composite(frame, overlay)
frame.convert("RGB").save(f"{_DATA_HOME}/preview_slide_frame.png")
print(f"Saved {_DATA_HOME}/preview_slide_frame.png")
