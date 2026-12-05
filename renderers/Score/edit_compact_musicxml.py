import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import xml.etree.ElementTree as ET

tree = ET.parse(f"{_DATA_HOME}/ensemble_no_vocals.musicxml")
root = tree.getroot()

# 1. Work Title
work = root.find("work")
if work is None:
    work = ET.Element("work")
    root.insert(0, work)
work_title = work.find("work-title")
if work_title is None:
    work_title = ET.SubElement(work, "work-title")
work_title.text = "Swingin' in the Moonlight"

# 2. Identification: Composer & Arranger
ident = root.find("identification")
if ident is None:
    ident = ET.Element("identification")
    root.insert(1, ident)

comp = ET.SubElement(ident, "creator")
comp.set("type", "composer")
comp.text = "Andrew Van Ek & Suno AI"

arr = ET.SubElement(ident, "creator")
arr.set("type", "arranger")
arr.text = "Master Instrumental Score"

# 3. Defaults: Compact 16:9 Widescreen Layout
defaults = root.find("defaults")
if defaults is not None:
    scaling = defaults.find("scaling")
    if scaling is not None:
        mm = scaling.find("millimeters")
        if mm is not None:
            mm.text = "4.2" # Compact staff scaling to fit more measures horizontally and vertically!
    
    layout = defaults.find("page-layout")
    if layout is not None:
        pw = layout.find("page-width")
        ph = layout.find("page-height")
        if pw is not None:
            pw.text = "2400" # Extra wide!
        if ph is not None:
            ph.text = "1350" # 16:9 ratio
        for margins in layout.findall("page-margins"):
            for side in ["left-margin", "right-margin", "top-margin", "bottom-margin"]:
                m = margins.find(side)
                if m is not None:
                    m.text = "30"

tree.write(f"{_DATA_HOME}/ensemble_compact.musicxml", encoding="UTF-8", xml_declaration=True)
print(f"Successfully generated {_DATA_HOME}/ensemble_compact.musicxml")
