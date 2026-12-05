import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw

VW, VH = 1920, 1080

# Page 0 (with Title & Composer)
p0 = Image.open(f"{_DATA_HOME}/flow_page-1.png").convert("RGBA")
# Page 1 (Subsequent pages)
p1 = Image.open(f"{_DATA_HOME}/flow_page-2.png").convert("RGBA")

orig_w, orig_h = p0.size
print(f"Orig page dimensions: {orig_w}x{orig_h}")

# On Page 0: content spans y=15 to y=710. Trim bottom from 757 down to 715
crop_p0 = p0.crop((0, 10, orig_w, 715))
p0_trimmed = crop_p0.resize((VW, VH), Image.Resampling.LANCZOS)

# On Page 1+: content spans y=45 to y=625. Trim top to 30, bottom to 635 (height = 605)
crop_p1 = p1.crop((0, 30, orig_w, 635))
p1_trimmed = crop_p1.resize((VW, VH), Image.Resampling.LANCZOS)

# Save test preview frames
p0_trimmed.convert("RGB").save(f"{_DATA_HOME}/preview_trimmed_p0.png")
p1_trimmed.convert("RGB").save(f"{_DATA_HOME}/preview_trimmed_p1.png")
print("Saved preview_trimmed_p0.png and preview_trimmed_p1.png")
