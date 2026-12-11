#!/usr/bin/env python3
"""budget.py — the hall's weight at rest: raise it with no page open, measure it, fail when it is too heavy.

    python3 apps/valaskjalf/tests/budget.py [--minutes 10] [--max-mb 150] [--max-cpu 2.0]
                                            [--app <dir>] [--home <dir>] [--port 0]

Plan 408, part D, item 8: under 150 MB and under 2 % of one core at rest, over 10 minutes with no page open.

It starts `<app>/server.py` (this directory by default) on a free loopback port, with its own empty cache, and asks
nothing of it but `/health` (which never wakes the hall). Every 5 s it reads the process from /proc: resident and
swapped memory, and the CPU of the hall plus every program it started and waited for. The first `--settle` seconds
(the first reading of every panel) are left out of the CPU figure and kept in the memory peak.

`--watched` holds one page open (an event stream) the whole time, to weigh the hall while he looks.

`--home` is the operator's home the hall reads (default: `YMIR_HOME`, else $HOME/Documents/ymirhome). Point it at the
real home to measure the hall as it lives: its seats, its ssh roads, its Rune log. Nothing is written there, and no
page, act or line is ever sent. `--app` measures another copy (an older release) with the same ruler.

It prints one JSON line and exits 0 within the budget, 1 over it, 2 when the hall did not start.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
TICK = os.sysconf("SC_CLK_TCK")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def memory_mb(pid: int) -> float:
    """Resident plus swapped, in MB: memory the box gives the hall, wherever it sits."""
    kb = 0
    with open(f"/proc/{pid}/status", encoding="ascii") as fh:
        for line in fh:
            if line.startswith(("VmRSS:", "VmSwap:")):
                kb += int(line.split()[1])
    return kb / 1024


def cpu_seconds(pid: int) -> float:
    """utime + stime + cutime + cstime: the hall and the programs it started and reaped."""
    with open(f"/proc/{pid}/stat", encoding="ascii") as fh:
        fields = fh.read().rsplit(")", 1)[1].split()
    return sum(int(x) for x in fields[11:15]) / TICK


def wait_up(port: int, proc, seconds: float = 30) -> bool:
    end = time.time() + seconds
    while time.time() < end and proc.poll() is None:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.read() == b"ok":
                    return True
        except OSError:
            time.sleep(0.3)
    return False


def hold_stream(port: int):
    """A page that stays open: one event stream, read and thrown away, as the browser's EventSource would."""
    import threading

    def run():
        while True:
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/stream",
                                             headers={"Remote-User": "budget-probe"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    while r.read(4096):
                        pass
            except OSError:
                time.sleep(1)
    threading.Thread(target=run, daemon=True).start()


def measure(app: str, home: str, minutes: float, settle: float, port: int, every: float = 5.0,
            watched: bool = False) -> dict:
    state = tempfile.mkdtemp(prefix="valaskjalf-budget-")
    env = dict(os.environ, YMIR_HOME=home, VALASKJALF_STATE=state, VALASKJALF_OPERATOR="budget-probe",
               PYTHONDONTWRITEBYTECODE="1")
    for k in ("VALASKJALF_ROOM_SPEAKER", "VALASKJALF_ROOM_DOOR", "VALASKJALF_ROOM_SYNC"):
        env.pop(k, None)             # the measurement writes nothing anywhere but its own cache
    port = port or free_port()
    proc = subprocess.Popen([sys.executable, os.path.join(app, "server.py"), "--port", str(port),
                             "--bind", "127.0.0.1"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL)
    try:
        if not wait_up(port, proc):
            return {"ok": False, "error": "the hall did not answer /health within 30 s"}
        if watched:
            hold_stream(port)
        start = time.time()
        peak = memory_mb(proc.pid)
        cpu0 = None
        while time.time() - start < settle + minutes * 60:
            time.sleep(every)
            if proc.poll() is not None:
                return {"ok": False, "error": f"the hall exited {proc.returncode} while being measured"}
            peak = max(peak, memory_mb(proc.pid))
            if cpu0 is None and time.time() - start >= settle:
                cpu0, t0 = cpu_seconds(proc.pid), time.time()
        cpu, span = cpu_seconds(proc.pid) - cpu0, time.time() - t0
        return {"ok": True, "app": app, "minutes": round(span / 60, 2), "peak_mb": round(peak, 1),
                "end_mb": round(memory_mb(proc.pid), 1), "cpu_s": round(cpu, 2),
                "cpu_pct": round(100 * cpu / span, 2), "threads": len(os.listdir(f"/proc/{proc.pid}/task")), "watched": watched}
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(state, ignore_errors=True)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--settle", type=float, default=60, help="seconds left out of the CPU figure (default 60)")
    ap.add_argument("--max-mb", type=float, default=150)
    ap.add_argument("--max-cpu", type=float, default=2.0, help="percent of one core")
    ap.add_argument("--app", default=APP)
    ap.add_argument("--home", default=os.environ.get("YMIR_HOME", "") or os.path.join(os.path.expanduser("~"), "Documents", "ymirhome"))
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--watched", action="store_true", help="hold one page open (an event stream) the whole time")
    a = ap.parse_args(argv)
    got = measure(os.path.abspath(a.app), a.home, a.minutes, a.settle, a.port, watched=a.watched)
    if not got["ok"]:
        print(json.dumps(got))
        return 2
    over = [f"memory {got['peak_mb']} MB > {a.max_mb}" for _ in [0] if got["peak_mb"] > a.max_mb] + \
           [f"CPU {got['cpu_pct']} % > {a.max_cpu}" for _ in [0] if got["cpu_pct"] > a.max_cpu]
    got.update(budget={"max_mb": a.max_mb, "max_cpu_pct": a.max_cpu}, over=over, within=not over)
    print(json.dumps(got))
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
