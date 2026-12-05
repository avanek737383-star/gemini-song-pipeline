import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import re
import xml.etree.ElementTree as ET

tree = ET.parse(f"{_DATA_HOME}/ensemble_compact.musicxml")
root = tree.getroot()

# Remove forced new-page and new-system attributes in <print> tags (except for measure 1 setup)
count_removed = 0
for measure in root.findall(".//measure"):
    m_num = measure.get("number")
    if m_num and m_num != "1":
        for pr in measure.findall("print"):
            if "new-page" in pr.attrib:
                del pr.attrib["new-page"]
                count_removed += 1
            if "new-system" in pr.attrib:
                del pr.attrib["new-system"]
                count_removed += 1

print(f"Removed {count_removed} forced page/system breaks!")

# Also let us set MusicXML measure width or note spacing style:
# In defaults, set millimeters to 3.8
defaults = root.find("defaults")
scaling = defaults.find("scaling")
scaling.find("millimeters").text = "3.8"

tree.write(f"{_DATA_HOME}/ensemble_freeflow.musicxml", encoding="UTF-8", xml_declaration=True)
print("Saved ensemble_freeflow.musicxml")
