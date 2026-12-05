import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont
import numpy as np

# Load mpos
tree_mpos = ET.parse(f"{_DATA_HOME}/piano.mpos")
root_m = tree_mpos.getroot()
m_elements = {}
for el in root_m.find("elements").findall("element"):
    eid = int(el.get("id"))
    m_elements[eid] = {
        "x": float(el.get("x")) / 72.0,
        "y": float(el.get("y")) / 72.0,
        "sx": float(el.get("sx")) / 72.0,
        "sy": float(el.get("sy")) / 72.0,
        "page": int(el.get("page"))
    }

m_events = []
for ev in root_m.find("events").findall("event"):
    m_events.append((int(ev.get("elid")), int(ev.get("position"))))

print(f"Loaded {len(m_elements)} measure elements, {len(m_events)} measure events")

# Load spos
tree_spos = ET.parse(f"{_DATA_HOME}/piano.spos")
root_s = tree_spos.getroot()
s_elements = {}
for el in root_s.find("elements").findall("element"):
    eid = int(el.get("id"))
    s_elements[eid] = {
        "x": float(el.get("x")) / 72.0,
        "y": float(el.get("y")) / 72.0,
        "sx": float(el.get("sx")) / 72.0,
        "sy": float(el.get("sy")) / 72.0,
        "page": int(el.get("page"))
    }

s_events = []
for ev in root_s.find("events").findall("event"):
    s_events.append((int(ev.get("elid")), int(ev.get("position"))))

print(f"Loaded {len(s_elements)} spos elements, {len(s_events)} spos events")
