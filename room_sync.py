#!/usr/bin/env python3
"""room_sync.py — carry the room to the fleet without being blocked by this machine's own logs.

The hall's machine writes append-only logs into the home (the Rune ledger, the message logs, the daily log) and
leaves them uncommitted. When another machine pushes the same file, a plain merge aborts, the home stays behind, and
no seat's answer reaches the room. For APPEND-ONLY files this door keeps both sides: it sets this machine's copy
aside, takes origin's, and appends back every line origin does not have. Nothing is lost.

A file is append-only when the home says so (`merge=union` in its .gitattributes), when it is a `*.jsonl` stream, or
when it is a daily log. Any other overlapping file is left alone, the tree is not touched, and the door says which.

    room_sync.py ship [<extra home path>…]   carry the room (and the healed logs), then push
    room_sync.py pull                        only bring the home current (the room's 2-minute timer)

Config: YMIR_HOME (required) · VALASKJALF_ROOM_SPEAKER (the room file to ship; default allfather) ·
        YMIR_ROOT (the runtime holding bin/vault/home-sync.sh; default $HOME/ymir-runtime).
"""
from __future__ import annotations

import fnmatch
import os
import subprocess
import sys


def git(home: str, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", home, "-c", "core.quotepath=false", *args], capture_output=True, text=True,
                          timeout=120, check=check, stdin=subprocess.DEVNULL)


def names(home: str, *args: str) -> set:
    return {x for x in git(home, *args, check=True).stdout.split("\0") if x}


def append_only(home: str, path: str) -> bool:
    if path.endswith(".jsonl") or fnmatch.fnmatch(path, "hodd/memory/daily/*.md"):
        return True
    return git(home, "check-attr", "merge", "--", path).stdout.strip().endswith(": merge: union")


def read_lines(path: str) -> list[bytes]:
    try:
        with open(path, "rb") as fh:
            return fh.read().split(b"\n")
    except FileNotFoundError:
        return []


def bring_current(home: str) -> tuple[bool, list[str], list[str]]:
    """Merge origin/main into the home. Returns (merged, healed paths, the paths that stand in the way)."""
    incoming = names(home, "diff", "--name-only", "-z", "HEAD...origin/main")
    local = names(home, "diff", "--name-only", "-z", "HEAD") | names(home, "ls-files", "--others",
                                                                     "--exclude-standard", "-z")
    overlap = sorted(incoming & local)
    blockers = [p for p in overlap if not append_only(home, p)]
    if blockers:
        return False, [], blockers
    saved: dict[str, bytes] = {}
    for p in overlap:
        full = os.path.join(home, p)
        with open(full, "rb") as fh:
            saved[p] = fh.read()
        if git(home, "cat-file", "-e", f"HEAD:{p}").returncode == 0:
            git(home, "checkout", "-q", "HEAD", "--", p, check=True)
        else:
            os.remove(full)
    merged = git(home, "merge", "-q", "--no-edit", "origin/main")
    if merged.returncode != 0:
        git(home, "merge", "--abort")
    healed = []
    for p, body in saved.items():
        full = os.path.join(home, p)
        have = read_lines(full)
        seen = set(have)
        missing = [ln for ln in body.split(b"\n") if ln and ln not in seen]
        # a line written while the merge ran is already in the file; only what the merge dropped is appended
        if missing:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            tail = b""
            if os.path.exists(full) and os.path.getsize(full):
                with open(full, "rb") as fh:
                    fh.seek(-1, os.SEEK_END)
                    tail = b"" if fh.read(1) == b"\n" else b"\n"
            with open(full, "ab") as fh:
                fh.write(tail + b"\n".join(missing) + b"\n")
            healed.append(p)
    if merged.returncode != 0:
        why = (merged.stderr or merged.stdout).strip().splitlines()
        return False, healed, [why[-1] if why else "the merge was refused"]
    return True, healed, []


def main(argv: list[str]) -> int:
    home = os.environ.get("YMIR_HOME", "").strip()
    if not home:
        print("room-sync: YMIR_HOME — the home to carry", file=sys.stderr)
        return 1
    mode, extra = (argv[0], argv[1:]) if argv else ("ship", [])
    root = os.environ.get("YMIR_ROOT", "").strip() or os.path.join(os.path.expanduser("~"), "ymir-runtime")
    sync = os.path.join(root, "bin", "vault", "home-sync.sh")
    speaker = os.environ.get("VALASKJALF_ROOM_SPEAKER", "").strip() or "allfather"
    if git(home, "fetch", "-q", "origin").returncode != 0:
        print("room-sync: fetch failed", file=sys.stderr)
        return 1
    merged, healed, blockers = bring_current(home)
    for b in blockers:
        print(f"room-sync: the home stays behind — in the way: {b}", file=sys.stderr)
    if mode == "pull":
        if healed and merged:
            return subprocess.run(["bash", sync, "ship", "home: this machine's logs carried (room-sync)", *healed],
                                  stdin=subprocess.DEVNULL).returncode
        return 0 if merged else 1
    # his line leaves even when the tree cannot merge: home-sync ships named paths from a clean worktree
    paths = [f"hodd/rooms/the-fleet/{speaker}.jsonl", *healed, *extra]
    return subprocess.run(["bash", sync, "ship", "room: the Allfather in the council", *paths],
                          stdin=subprocess.DEVNULL).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
