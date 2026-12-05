#!/usr/bin/env python3
"""Drive offloader for the Gemini song pipeline (Andrew's Z2/Z4 layout).

Completed renders land locally in:
  ~/Documents/Z2. Output Videos/EDM
  ~/Documents/Z2. Output Videos/Jazz+Other

Andrew's rule (Dec 4, 2026): finished videos live in Google Drive —
  My Drive/Z4. Output Video generations/EDM
  My Drive/Z4. Output Video generations/Jazz+Other
— and the local copy is trashed ONLY after the Drive copy is verified.

Two phases, deliberately separate so a local file is never removed on
an unverified copy:

  copy      Copy every finished render (*.mp4, top level of the two
            local output folders) into the matching Drive folder via
            the DriveFS mount. Records each file as "pending_verify"
            in offload_state.json. Skips files still being written
            (mtime < 120 s old, or size changes across a re-stat).

  finalize  For each "pending_verify" file whose "Folder/Name.mp4"
            key appears in offload_verified.json (the list produced by
            a Google Drive API check: file present in the Drive folder
            with a byte size exactly matching the local original),
            re-check the Drive-mount copy's size, then move the LOCAL
            file to the Mac Trash (Finder delete; falls back to a
            direct move into ~/.Trash). Unverified files stay put.

The watcher (watch_songs.py) calls `copy` after each successful render.
`finalize` runs after an API verification pass writes
offload_verified.json — see offload_log.jsonl for the audit trail.

Stdlib only. Never touches Temp, never deletes anything from Drive,
never rm's a local file.
"""

import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HOME = Path.home()
LOCAL_ROOT = HOME / "Documents" / "Z2. Output Videos"
DRIVE_ROOT = (HOME / "Library" / "CloudStorage" /
              "GoogleDrive-avanek2005@gmail.com" / "My Drive" /
              "Z4. Output Video generations")
SUPPORT = HOME / "Documents" / "Media Projects" / "Gemini-Song-Pipeline"
STATE_FILE = SUPPORT / "offload_state.json"
VERIFIED_FILE = SUPPORT / "offload_verified.json"
LOG_FILE = SUPPORT / "logs" / "offload.jsonl"
FOLDERS = ("EDM", "Jazz+Other")
MIN_AGE_SECONDS = 120


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log_event(event, **fields):
    record = {"ts": now_iso(), "event": event}
    record.update(fields)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"[{record['ts']}] {event}: {fields.get('file', '')} "
          f"{fields.get('detail', '')}".rstrip(), flush=True)


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(path)


def is_stable(path):
    """True if the file looks finished: old enough and size-stable."""
    try:
        st1 = path.stat()
    except FileNotFoundError:
        return False
    if time.time() - st1.st_mtime < MIN_AGE_SECONDS:
        return False
    time.sleep(2)
    try:
        st2 = path.stat()
    except FileNotFoundError:
        return False
    return st1.st_size == st2.st_size and st2.st_size > 0


def do_copy():
    state = load_json(STATE_FILE, {})
    copied = 0
    for folder in FOLDERS:
        local_dir = LOCAL_ROOT / folder
        drive_dir = DRIVE_ROOT / folder
        if not local_dir.is_dir():
            continue
        drive_dir.mkdir(parents=True, exist_ok=True)
        for src in sorted(local_dir.glob("*.mp4")):
            key = f"{folder}/{src.name}"
            entry = state.get(key, {})
            if entry.get("status") in ("trashed",):
                continue
            if not is_stable(src):
                log_event("skip_unstable", file=key,
                          detail="too new or still changing")
                continue
            size = src.stat().st_size
            dest = drive_dir / src.name
            if dest.is_file() and dest.stat().st_size == size:
                if entry.get("status") != "pending_verify":
                    state[key] = {"status": "pending_verify", "bytes": size,
                                  "copied_ts": now_iso()}
                    log_event("already_in_drive_mount", file=key,
                              detail=f"{size} bytes — awaiting API verify")
                continue
            shutil.copy2(src, dest)
            ok = dest.is_file() and dest.stat().st_size == size
            if ok:
                state[key] = {"status": "pending_verify", "bytes": size,
                              "copied_ts": now_iso()}
                log_event("copied", file=key,
                          detail=f"{size} bytes -> Drive mount")
                copied += 1
            else:
                log_event("copy_size_mismatch", file=key,
                          detail="mount copy size differs — local kept")
    save_json(STATE_FILE, state)
    pending = sum(1 for v in state.values()
                  if v.get("status") == "pending_verify")
    log_event("copy_pass_done", detail=f"copied={copied} pending_verify={pending}")
    return 0


def trash_local(path):
    """Move a file to the Mac Trash. Finder first, ~/.Trash fallback."""
    try:
        res = subprocess.run(
            ["osascript", "-e",
             f'tell application "Finder" to delete POSIX file '
             f'"{str(path)}"'],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=60)
        if res.returncode == 0 and not path.exists():
            return "finder"
    except Exception:
        pass
    trash_dir = HOME / ".Trash"
    dest = trash_dir / path.name
    n = 1
    while dest.exists():
        dest = trash_dir / f"{path.stem} {n}{path.suffix}"
        n += 1
    shutil.move(str(path), str(dest))
    return "trash_dir"


def do_finalize():
    state = load_json(STATE_FILE, {})
    verified = set(load_json(VERIFIED_FILE, []))
    trashed = waiting = 0
    for folder in FOLDERS:
        local_dir = LOCAL_ROOT / folder
        drive_dir = DRIVE_ROOT / folder
        for key, entry in sorted(state.items()):
            if not key.startswith(folder + "/"):
                continue
            if entry.get("status") != "pending_verify":
                continue
            name = key.split("/", 1)[1]
            src = local_dir / name
            dest = drive_dir / name
            if key not in verified:
                waiting += 1
                log_event("awaiting_verification", file=key,
                          detail="not in offload_verified.json — local kept")
                continue
            if not src.is_file():
                entry["status"] = "trashed"
                entry["trashed_ts"] = now_iso()
                log_event("already_gone_locally", file=key)
                continue
            if not (dest.is_file()
                    and dest.stat().st_size == entry.get("bytes")):
                log_event("verify_failed_at_finalize", file=key,
                          detail="Drive mount copy missing/size mismatch "
                                 "— local kept")
                continue
            how = trash_local(src)
            entry["status"] = "trashed"
            entry["trashed_ts"] = now_iso()
            entry["trash_method"] = how
            trashed += 1
            log_event("trashed_local", file=key,
                      detail=f"Drive copy API-verified; local -> Trash ({how})")
    save_json(STATE_FILE, state)
    log_event("finalize_done", detail=f"trashed={trashed} waiting={waiting}")
    return 0


def main():
    phase = sys.argv[1] if len(sys.argv) > 1 else "copy"
    if phase == "copy":
        return do_copy()
    if phase == "finalize":
        return do_finalize()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
