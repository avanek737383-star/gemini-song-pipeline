import sys
import subprocess

PARTS = [
    ("piano", "Swingin' in the Moonlight", "Piano"),
    ("bass", "Swingin' in the Moonlight", "Bass"),
    ("vocals", "Swingin' in the Moonlight", "Vocals"),
    ("guitar", "Swingin' in the Moonlight", "Guitar"),
    ("other", "Swingin' in the Moonlight", "Brass & Winds")
]

import os
_DATA_HOME = os.environ.get("SCORE_PIPELINE_HOME", os.path.expanduser("~/Swingin_Sheet_Music_Videos"))
python_bin = os.path.join(_DATA_HOME, "venv", "bin", "python3")
script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "render_part_video.py")

# Skip piano if already rendered or running
skip_piano = "--skip-piano" in sys.argv

for part, title, disp in PARTS:
    if skip_piano and part == "piano":
        continue
    print(f"==================================================")
    print(f"Starting Video Render for: {disp} ({part})")
    print(f"==================================================")
    subprocess.run([python_bin, script, part, title, disp], check=True)

print("All parts completed successfully!")
