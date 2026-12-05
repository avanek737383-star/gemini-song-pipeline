#!/usr/bin/env python3
"""Gemini Song Pipeline watcher (v2 — Andrew's Z2 layout).

Watches the Temp landing zone where Gemini-generated songs arrive and
processes each song the moment it finishes landing:

  /Users/avanek/Documents/Z2. Output Videos/Temp        (landing zone)
  /Users/avanek/Documents/Z2. Output Videos/EDM         (EDM videos)
  /Users/avanek/Documents/Z2. Output Videos/Jazz+Other  (score videos)

ROUTING IS BY FILENAME PREFIX (the generation driver and Andrew both
follow this convention):

  EDM__<name>.<ext>    -> EDM pulse video  -> Z2/EDM/
  SCORE__<name>.<ext>  -> score video      -> Z2/Jazz+Other/
  anything else        -> route unknown: logged once, skipped, untouched

NON-DESTRUCTIVE: files in Temp are never moved, renamed, or deleted —
Andrew moves the raw files out himself later. The watcher processes a
COPY in its staging area and records each finished file in state.json
(name + size + mtime) so restarts never reprocess.

Optional sidecars in Temp, named after the full song filename stem:
  <stem>.genre   one line, e.g. "Country" — score subtitle (score route)
  <stem>.jpg / .jpeg / .png — album art, used as the visualizer's
                 center art (EDM route)

Support files (log, state, staging, lock) live in
  ~/Documents/Media Projects/Gemini-Song-Pipeline/
This script lives in the AI-Video-Tools library at
  song-pipeline/watch_songs.py

Stdlib only:

  python3 watch_songs.py            # watch forever (Ctrl-C to stop)
  python3 watch_songs.py --once     # process what is waiting, then exit
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HOME = Path.home()
Z2 = Path(os.environ.get("SONG_PIPELINE_Z2",
                         HOME / "Documents" / "Z2. Output Videos"))
TEMP_DIR = Z2 / "Temp"
EDM_OUT = Z2 / "EDM"
SCORE_OUT = Z2 / "Jazz+Other"

SUPPORT = Path(os.environ.get(
    "SONG_PIPELINE_HOME",
    HOME / "Documents" / "Media Projects" / "Gemini-Song-Pipeline"))
LOG_DIR = SUPPORT / "logs"
RUN_LOG = LOG_DIR / "runs.jsonl"
STATE_FILE = SUPPORT / "state.json"
STAGING = SUPPORT / "staging"
LOCK_FILE = SUPPORT / "watcher.lock"

SWINGIN_DIR = HOME / "Swingin_Sheet_Music_Videos"
PIPELINE_PY = SWINGIN_DIR / "venv" / "bin" / "python"
# Pipeline scripts consolidated to Z4 (Dec 4, 2026); the venv and all
# song data stay in the Swingin data home.
Z4_SCORE = HOME / "Documents" / "Z4. Renders" / "Score"
PIPELINE_SCRIPT = Z4_SCORE / "process_song_pipeline.py"

Z4_EDM = HOME / "Documents" / "Z4. Renders" / "EDM-NCS"
EDM_RENDERER = Z4_EDM / "render_ncs_video.py"
SHARED_PY = HOME / ".ncs_visualizer_env" / "bin" / "python3"

AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg", ".aif", ".aiff"}
ART_EXTS = (".jpg", ".jpeg", ".png")
POLL_SECONDS = 2.0
STABLE_POLLS = 3
PIPELINE_TIMEOUT = 7200
EDM_TIMEOUT = 3600


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log_event(event, **fields):
    record = {"ts": now_iso(), "event": event}
    record.update(fields)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with open(RUN_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"[{record['ts']}] {event}: {fields.get('file', '')} "
          f"{fields.get('detail', '')}".rstrip(), flush=True)


def offload_copy():
    """Best-effort hand-off of finished renders to the Drive offloader
    (move_to_drive.py, phase "copy": local -> Drive mount, pending API
    verification; locals are trashed only by the offloader's finalize
    phase). Never lets an offload problem touch watcher state."""
    try:
        subprocess.run([sys.executable, str(SUPPORT / "move_to_drive.py"),
                        "copy"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=900)
    except Exception:
        pass


def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(STATE_FILE)


def state_key(path):
    st = path.stat()
    return f"{path.name}|{st.st_size}|{st.st_mtime_ns}"


def route_of(name):
    low = name.lower()
    if low.startswith("edm__"):
        return "edm"
    if low.startswith("score__"):
        return "score"
    return None


def clean_stem(name):
    """Filename stem with the route prefix stripped."""
    stem = Path(name).stem
    for prefix in ("EDM__", "SCORE__"):
        if stem.upper().startswith(prefix):
            return stem[len(prefix):]
    return stem


def safe_name(stem):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "song"


def is_candidate(path):
    if path.name.startswith(".") or path.name.startswith("~"):
        return False
    if path.suffix.lower() not in AUDIO_EXTS:
        return False
    if any(p in path.name.lower() for p in (".part", ".crdownload", ".tmp")):
        return False
    return True


def wait_until_stable(path, seen):
    try:
        size = path.stat().st_size
    except FileNotFoundError:
        seen.pop(str(path), None)
        return False
    prev_size, count = seen.get(str(path), (None, 0))
    count = count + 1 if prev_size == size else 0
    seen[str(path)] = (size, count)
    return count >= STABLE_POLLS and size > 0


def sidecar_genre(temp_path):
    sidecar = temp_path.with_suffix(".genre")
    if sidecar.is_file():
        try:
            lines = sidecar.read_text(encoding="utf-8").strip().splitlines()
            return lines[0].strip() or None if lines else None
        except Exception:
            return None
    return None


def sidecar_art(temp_path):
    for ext in ART_EXTS:
        art = temp_path.with_suffix(ext)
        if art.is_file():
            return art
    return None


def stage_copy(temp_path):
    STAGING.mkdir(parents=True, exist_ok=True)
    dest = STAGING / (safe_name(clean_stem(temp_path.name))
                      + temp_path.suffix.lower())
    shutil.copy2(temp_path, dest)
    return dest


def run(cmd, cwd, timeout, extra_env=None):
    env = dict(os.environ)
    env["PATH"] = "/opt/homebrew/bin:" + env.get("PATH", "")
    if extra_env:
        env.update(extra_env)
    started = time.time()
    try:
        res = subprocess.run(cmd, cwd=str(cwd), env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, timeout=timeout)
        return res.returncode, (res.stdout or "")[-2000:], round(time.time() - started, 1)
    except subprocess.TimeoutExpired:
        return -1, f"timed out after {timeout}s", round(time.time() - started, 1)
    except Exception as exc:
        return -2, f"launch error: {exc}", round(time.time() - started, 1)


def process_score(temp_path):
    staged = stage_copy(temp_path)
    genre = sidecar_genre(temp_path)
    cmd = [str(PIPELINE_PY), str(PIPELINE_SCRIPT),
           "-o", str(SCORE_OUT), str(staged)]
    if genre:
        cmd[2:2] = ["--genre", genre]
    log_event("pipeline_start", route="score", file=temp_path.name,
              output_dir=str(SCORE_OUT), genre=genre or "Full Score (default)")
    before = {p.name for p in SCORE_OUT.glob("*.mp4")}
    rc, tail, elapsed = run(cmd, SWINGIN_DIR, PIPELINE_TIMEOUT,
                            extra_env={"SCORE_PIPELINE_HOME": str(SWINGIN_DIR)})
    after = sorted(str(p) for p in SCORE_OUT.glob("*.mp4")
                   if p.name not in before)
    staged.unlink(missing_ok=True)
    result = "success" if rc == 0 else "failure"
    log_event("pipeline_done", route="score", file=temp_path.name,
              result=result, returncode=rc, seconds=elapsed,
              videos=after, output_tail=tail)
    return result


def process_edm(temp_path):
    staged = stage_copy(temp_path)
    title = clean_stem(temp_path.name).replace("_", " ").strip() or "EDM Track"
    out_file = EDM_OUT / (safe_name(clean_stem(temp_path.name)) + ".mp4")
    art = sidecar_art(temp_path)
    cmd = [str(SHARED_PY), str(EDM_RENDERER),
           "--audio", str(staged), "--output", str(out_file),
           "--title", title]
    if art:
        cmd += ["--center-art", str(art)]
    log_event("pipeline_start", route="edm", file=temp_path.name,
              output=str(out_file), art=str(art) if art else None)
    rc, tail, elapsed = run(cmd, SUPPORT, EDM_TIMEOUT)
    staged.unlink(missing_ok=True)
    result = "success" if rc == 0 and out_file.is_file() else "failure"
    log_event("pipeline_done", route="edm", file=temp_path.name,
              result=result, returncode=rc, seconds=elapsed,
              videos=[str(out_file)] if result == "success" else [],
              output_tail=tail)
    return result


def scan_once(seen, state):
    handled = 0
    if not TEMP_DIR.is_dir():
        return 0
    for path in sorted(TEMP_DIR.iterdir()):
        if not path.is_file() or not is_candidate(path):
            continue
        key = state_key(path)
        if key in state:
            continue
        if not wait_until_stable(path, seen):
            continue
        seen.pop(str(path), None)
        route = route_of(path.name)
        log_event("arrival", route=route or "unknown", file=path.name,
                  bytes=path.stat().st_size)
        if route is None:
            log_event("route_unknown", file=path.name,
                      detail="no EDM__/SCORE__ prefix — skipped, untouched")
            state[key] = {"route": None, "result": "skipped_unknown_route",
                          "ts": now_iso()}
            save_state(state)
            handled += 1
            continue
        try:
            result = (process_score(path) if route == "score"
                      else process_edm(path))
        except Exception as exc:
            result = "watcher_error"
            log_event("error", route=route, file=path.name,
                      detail=f"watcher error: {exc}")
        state[key] = {"route": route, "result": result, "ts": now_iso()}
        save_state(state)
        if result == "success":
            offload_copy()
        handled += 1
    return handled


def acquire_lock():
    if LOCK_FILE.exists():
        try:
            pid = int(LOCK_FILE.read_text().strip())
            os.kill(pid, 0)
            print(f"Watcher already running (pid {pid}); exiting.")
            sys.exit(1)
        except (ValueError, ProcessLookupError, PermissionError):
            pass
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOCK_FILE.write_text(str(os.getpid()))


def main():
    parser = argparse.ArgumentParser(description="Gemini song pipeline watcher")
    parser.add_argument("--once", action="store_true",
                        help="process files already waiting, then exit")
    args = parser.parse_args()

    for d in (TEMP_DIR, EDM_OUT, SCORE_OUT, LOG_DIR, STAGING):
        d.mkdir(parents=True, exist_ok=True)
    acquire_lock()
    state = load_state()
    log_event("watcher_start", mode="once" if args.once else "watch",
              temp=str(TEMP_DIR), known_files=len(state))
    seen = {}
    try:
        if args.once:
            deadline = time.time() + POLL_SECONDS * (STABLE_POLLS + 2)
            while time.time() < deadline:
                if scan_once(seen, state):
                    break
                time.sleep(POLL_SECONDS)
            scan_once(seen, state)
        else:
            while True:
                scan_once(seen, state)
                time.sleep(POLL_SECONDS)
    except KeyboardInterrupt:
        pass
    finally:
        log_event("watcher_stop")
        try:
            LOCK_FILE.unlink()
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    main()
