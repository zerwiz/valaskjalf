#!/usr/bin/env python3
"""start.py — raise the hall in the foreground, on loopback, with the operator's own environment file.

The unit (valaskjalf.service.example) does the same for a seat that keeps it up.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def env_lines(path: str) -> dict[str, str]:
    """KEY=value lines, as systemd's EnvironmentFile reads them: comments skipped, surrounding quotes dropped."""
    out: dict[str, str] = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                value = value.strip()
                if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                out[key.strip()] = value
    except FileNotFoundError:
        pass
    return out


def main(argv: list[str]) -> None:
    config = os.environ.get("YMIR_APP_CONFIG_DIR") or os.path.join(
        os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"), "valaskjalf")
    os.environ.update(env_lines(os.path.join(config, "valaskjalf.env")))
    os.execv(sys.executable, [sys.executable, os.path.join(HERE, "server.py"), *argv])


if __name__ == "__main__":
    main(sys.argv[1:])
