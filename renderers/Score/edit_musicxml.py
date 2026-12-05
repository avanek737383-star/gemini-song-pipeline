import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import xml.etree.ElementTree as ET

# Read the original clean ensemble.musicxml
tree = ET.parse(f"{_DATA_HOME}/ensemble.musicxml")
root = tree.getroot()

# 1. Add work title
work = root.find("work")
if work is None:
    work = ET.Element("work")
    root.insert(0, work)
work_title = work.find("work-title")
if work_title is None:
    work_title = ET.SubElement(work, "work-title")
work_title.text = "Swingin' in the Moonlight"

# 2. Add identification (Composer & Arranger)
ident = root.find("identification")
if ident is None:
    ident = ET.Element("identification")
    root.insert(1, ident)

# Add composer
comp = ET.SubElement(ident, "creator")
comp.set("type", "composer")
comp.text = "Andrew Van Ek & Suno AI"

# Add arranger
arr = ET.SubElement(ident, "creator")
arr.set("type", "arranger")
arr.text = "Full Ensemble Conductor Score"

# 3. Update defaults
defaults = root.find("defaults")
if defaults is not None:
    # Update scaling: 5.4 mm
    scaling = defaults.find("scaling")
    if scaling is not None:
        mm = scaling.find("millimeters")
        if mm is not None:
            mm.text = "5.4"
    
    # Update page-layout to Widescreen (16:9 Landscape)
    layout = defaults.find("page-layout")
    if layout is not None:
        pw = layout.find("page-width")
        ph = layout.find("page-height")
        if pw is not None:
            pw.text = "2200"
        if ph is not None:
            ph.text = "1237.5" # 2200 / (16/9) = 1237.5
        for margins in layout.findall("page-margins"):
            for side in ["left-margin", "right-margin", "top-margin", "bottom-margin"]:
                m = margins.find(side)
                if m is not None:
                    m.text = "40"

tree.write(f"{_DATA_HOME}/ensemble_clean_wide.musicxml", encoding="UTF-8", xml_declaration=True)
print(f"Successfully generated valid {_DATA_HOME}/ensemble_clean_wide.musicxml")
