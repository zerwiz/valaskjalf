#!/usr/bin/env python3
"""install.py — make this release ready (the app contract; Ymir's bin/apps/apps.sh runs install.sh).

    install.sh           check Python, compile every module, write the config skeleton if there is none
    install.sh --check   change nothing; exit 1 naming what is not right

Works alone too: from a plain clone, `./install.sh` then `./start.sh`. The hall has no dependencies, so there is
nothing to build. It never starts or restarts a service.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODULES = ("server.py", "doors.py", "wires.py", "acts.py", "seatdoor.py", "room_sync.py", "start.py")
PAGE = ("static/index.html", "static/hall.js", "static/hall.css")


def xdg(var: str, ymir: str, *default: str) -> str:
    return os.environ.get(ymir) or os.path.join(
        os.environ.get(var) or os.path.join(os.path.expanduser("~"), *default), "valaskjalf")


def fail(why: str) -> int:
    print(f"error: {why}", file=sys.stderr)
    return 1


def main(argv: list[str]) -> int:
    if sys.version_info < (3, 10):
        return fail("python3 is too old (the hall needs 3.10+)")
    parts = HERE.split(os.sep)
    if any(a in ("ymir", "ymir-runtime") and b == "apps" for a, b in zip(parts, parts[1:])):
        return fail("refusing to install inside a Ymir tree — an installed app has its own home")
    for name in MODULES + PAGE:
        if not os.path.isfile(os.path.join(HERE, name)):
            return fail(f"{name} is missing from this release")
    for name in MODULES:
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            try:
                compile(fh.read(), name, "exec")
            except SyntaxError as exc:
                return fail(f"{name} does not compile (line {exc.lineno})")
    config = xdg("XDG_CONFIG_HOME", "YMIR_APP_CONFIG_DIR", ".config")
    env_file = os.path.join(config, "valaskjalf.env")
    if "--check" in argv:
        if os.path.isfile(env_file):
            with open(env_file, encoding="utf-8") as fh:
                if not any(l.startswith("VALASKJALF_OPERATOR=") and l.strip() != "VALASKJALF_OPERATOR=" for l in fh):
                    print(f"note: VALASKJALF_OPERATOR is empty in {env_file} — the hall lets nobody in until it is set")
        print(f"valaskjalf: ready ({len(MODULES)} modules)")
        return 0
    os.makedirs(xdg("XDG_STATE_HOME", "YMIR_APP_STATE_DIR", ".local", "state"), exist_ok=True)
    os.makedirs(config, exist_ok=True)
    # The config lives OUTSIDE the release, so no update or rollback touches it. A file that exists is never changed.
    if not os.path.exists(env_file):
        with open(os.path.join(HERE, "valaskjalf.env.example"), encoding="utf-8") as src:
            body = src.read()
        with os.fdopen(os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
            fh.write(body)
        print(f"valaskjalf: wrote the key names to {env_file} — fill VALASKJALF_OPERATOR before it lets anyone in")
    print("valaskjalf: installed — ./start.sh raises the hall on 127.0.0.1:8495")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
