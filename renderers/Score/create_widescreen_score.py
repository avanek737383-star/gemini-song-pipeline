import os as _os
_DATA_HOME = _os.environ.get("SCORE_PIPELINE_HOME", _os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
import re

with open(f"{_DATA_HOME}/ensemble.musicxml", "r") as f:
    xml = f.read()

# Insert work title and composer before <defaults>
header_xml = """
  <work>
    <work-title>Swingin' in the Moonlight</work-title>
  </work>
  <identification>
    <creator type="composer">Andrew Van Ek &amp; Suno AI</creator>
    <creator type="arranger">Full Ensemble Conductor Score</creator>
    <encoding>
      <software>MuseScore Studio 4.7.7</software>
    </encoding>
  </identification>
"""

# Replace existing identification or insert header
if "<identification>" in xml:
    xml = re.sub(r'<identification>.*?</identification>', header_xml.strip(), xml, flags=re.DOTALL)
else:
    xml = xml.replace("<defaults>", header_xml + "\n  <defaults>")

# Replace defaults scaling & page layout:
# 16:9 Landscape: Width = 2133, Height = 1200 (tenths)
# staff scaling: 5.2 mm (compact enough for all 6 staves + margins on 1 screen)
new_defaults = """
  <defaults>
    <scaling>
      <millimeters>5.2</millimeters>
      <tenths>40</tenths>
    </scaling>
    <page-layout>
      <page-height>1200</page-height>
      <page-width>2133</page-width>
      <page-margins type="even">
        <left-margin>50</left-margin>
        <right-margin>50</right-margin>
        <top-margin>50</top-margin>
        <bottom-margin>40</bottom-margin>
      </page-margins>
      <page-margins type="odd">
        <left-margin>50</left-margin>
        <right-margin>50</right-margin>
        <top-margin>50</top-margin>
        <bottom-margin>40</bottom-margin>
      </page-margins>
    </page-layout>
"""

xml = re.sub(r'<defaults>.*?</defaults>', new_defaults.strip(), xml, flags=re.DOTALL)

with open(f"{_DATA_HOME}/ensemble_widescreen.musicxml", "w") as f:
    f.write(xml)

print(f"Saved {_DATA_HOME}/ensemble_widescreen.musicxml")
