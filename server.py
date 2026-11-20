#!/usr/bin/env python3
"""server.py — Valaskjálf, the fleet's command hall, behind Gimlé's gate.

    server.py --port 8491 [--bind 127.0.0.1]

What it is: one small loopback server (Python standard library only) that serves the hall's page and
four JSON doors. It trusts the identity the gate has already established, passed by the proxy as
`Remote-User`, and it lets in **one identity only**: the operator named by `VALASKJALF_OPERATOR`
(else `GIMLE_OPERATOR`). With neither set it lets in nobody and says which value it lacks.

    GET  /health               ok (no identity needed; it says nothing)
    GET  /                     the page (the rail · the glance · the room)
    GET  /api/glance           every panel in one of four states, and the morning sentence
    GET  /api/panel/<id>       one panel with every row (the side sheet)
    GET  /api/room             the council's lines, and its asks grouped with their answers
    POST /api/room/say         his line, handed to the room's writer door (VALASKJALF_ROOM_DOOR)

Reading is not deciding: nothing here merges, sends, deletes or fixes. The one write — his own line in
the council — goes to a declared door with fixed arguments, never to a shell string.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import ipaddress
import json
import mimetypes
import os
import shlex
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doors  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
MAX_LINE = 2000


def operator() -> str:
    return (os.environ.get("VALASKJALF_OPERATOR", "") or os.environ.get("GIMLE_OPERATOR", "")).strip()


def operator_name() -> str:
    """The name the morning sentence uses; read from config, never written in this repository."""
    return os.environ.get("VALASKJALF_OPERATOR_NAME", "").strip() or operator()


def state_dir() -> str:
    return os.environ.get("VALASKJALF_STATE", "").strip() or os.path.expanduser("~/.local/state/valaskjalf")


class Hall:
    """The board of panels plus the background refresher that keeps it current."""

    def __init__(self, board: doors.Board, start: bool = True):
        self.board = board
        self.next_at = {pid: 0.0 for pid in doors.PANELS}
        self.busy: set[str] = set()
        self.lock = threading.Lock()
        if start:
            threading.Thread(target=self._loop, daemon=True, name="valaskjalf-refresh").start()

    def _loop(self):
        while True:
            now = time.time()
            for pid, meta in doors.PANELS.items():
                with self.lock:
                    due = now >= self.next_at[pid] and pid not in self.busy
                    if due:
                        self.busy.add(pid)
                        self.next_at[pid] = now + meta["every"]
                if due:
                    threading.Thread(target=self._one, args=(pid,), daemon=True).start()
            time.sleep(1)

    def _one(self, pid):
        try:
            self.board.refresh(pid)
        finally:
            with self.lock:
                self.busy.discard(pid)

    def glance(self) -> dict:
        views = {pid: self.board.view(pid) for pid in doors.PANELS}
        hour = _dt.datetime.now().hour
        try:
            room = doors.read_room()
            council = {"state": "live", "count": room["count"], "last": room["lines"][-3:],
                       "open_asks": room["open_asks"], "speakers": room["speakers"]}
        except doors.DoorError as exc:
            council = {"state": exc.state, "reason": exc.reason, "count": None, "last": [], "speakers": []}
        return {"sentence": doors.morning_sentence(views, operator_name(), hour), "panels": views,
                "council": council, "measured_at": doors.now_iso(),
                "room_door": bool(os.environ.get("VALASKJALF_ROOM_DOOR", "").strip())}


HALL: Hall | None = None


def say(person: str, text: str, mentions: list[str]) -> tuple[int, dict]:
    """Hand his line to the room's writer door. Without a declared door the line is not sent, and the
    answer names the value that would send it — the composer keeps the draft."""
    line = os.environ.get("VALASKJALF_ROOM_DOOR", "").strip()
    if not line:
        return 409, {"state": "unconfigured",
                     "reason": "VALASKJALF_ROOM_DOOR — the room's writer door; none exists yet (plan 334 phase E). "
                               "Your line is kept here as a draft, not sent."}
    argv = shlex.split(line)
    payload = json.dumps({"from": person, "text": text, "mentions": mentions, "ts": doors.now_iso(),
                          "via": "valaskjalf"})
    try:
        proc = subprocess.run(argv, input=payload, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 502, {"state": "down", "reason": f"the room's door did not answer ({exc.__class__.__name__})"}
    if proc.returncode != 0:
        return 502, {"state": "down", "reason": f"the room's door refused (exit {proc.returncode}): "
                                                f"{doors.redact(proc.stderr.strip())[:160]}"}
    return 200, {"state": "sent", "mentions": mentions}


class Handler(BaseHTTPRequestHandler):
    server_version = "valaskjalf/0.1"

    # ── the gate behind the gate: his identity only ──
    def _person(self) -> str | None:
        person = (self.headers.get("Remote-User", "") or "").strip()
        op = operator()
        if not op:
            self._send(503, "text/plain; charset=utf-8",
                       b"the hall lets nobody in: VALASKJALF_OPERATOR is not set on this machine\n")
            return None
        if not person or person.lower() != op.lower():
            self._send(403, "text/plain; charset=utf-8", b"this hall is not yours to enter\n")
            return None
        return person

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self._send(200, "text/plain", b"ok")
        if self._person() is None:
            return
        if path in ("/", "/index.html", "/room", "/glance"):
            return self._file("index.html")
        if path.startswith("/static/"):
            return self._file(path[len("/static/"):])
        if path == "/api/glance":
            return self._json(200, HALL.glance())
        if path.startswith("/api/panel/"):
            pid = path.rsplit("/", 1)[-1]
            if pid not in doors.PANELS:
                return self._json(404, {"reason": "no such panel"})
            return self._json(200, HALL.board.view(pid))
        if path == "/api/room":
            try:
                return self._json(200, dict(doors.read_room(), state="live",
                                            room_door=bool(os.environ.get("VALASKJALF_ROOM_DOOR", "").strip())))
            except doors.DoorError as exc:
                return self._json(200, {"state": exc.state, "reason": exc.reason, "lines": [], "asks": [],
                                        "speakers": [], "count": None})
        return self._send(404, "text/plain", b"not found")

    def do_POST(self):  # noqa: N802
        person = self._person()
        if person is None:
            return
        if self.path != "/api/room/say":
            return self._send(404, "text/plain", b"not found")
        # A cross-site form cannot set this header; the page always does.
        if self.headers.get("X-Valaskjalf") != "1":
            return self._json(403, {"reason": "a line must come from the hall's own page"})
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 16384:
            return self._json(400, {"reason": "a line is between 1 and 16384 bytes"})
        try:
            doc = json.loads(self.rfile.read(length))
        except ValueError:
            return self._json(400, {"reason": "not JSON"})
        text = str(doc.get("text", "")).strip()[:MAX_LINE]
        mentions = [str(m)[:40] for m in doc.get("mentions", []) if isinstance(m, str)][:12]
        if not text:
            return self._json(400, {"reason": "an empty line is not a line"})
        code, body = say(person, text, mentions)
        return self._json(code, body)

    def _file(self, rel: str):
        real = os.path.realpath(os.path.join(STATIC, rel))
        if not real.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(real):
            return self._send(404, "text/plain", b"not found")
        ctype = mimetypes.guess_type(real)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        with open(real, "rb") as fh:
            return self._send(200, ctype, fh.read())

    def _json(self, code: int, doc: dict):
        return self._send(code, "application/json; charset=utf-8", json.dumps(doc).encode("utf-8"))

    def _send(self, code: int, ctype: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        sys.stderr.write("valaskjalf %s %s\n" % (self.headers.get("Remote-User", "-"), fmt % args))


def loopback_ok(bind: str) -> bool:
    try:
        return ipaddress.ip_address(bind).is_loopback
    except ValueError:
        return bind == "localhost"


def main(argv):
    global HALL
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("VALASKJALF_PORT", "8491")))
    ap.add_argument("--bind", default=os.environ.get("VALASKJALF_BIND", "127.0.0.1"))
    args = ap.parse_args(argv)
    if not loopback_ok(args.bind) and os.environ.get("VALASKJALF_ALLOW_WIDE_BIND") != "1":
        print("refused: the hall binds loopback only; the gate is the door "
              "(VALASKJALF_ALLOW_WIDE_BIND=1 overrides, loudly)", file=sys.stderr)
        return 2
    if not operator():
        print("note: VALASKJALF_OPERATOR is not set — the hall will let nobody in", file=sys.stderr)
    HALL = Hall(doors.Board(state_dir()))
    srv = ThreadingHTTPServer((args.bind, args.port), Handler)
    print(f"valaskjalf on {args.bind}:{args.port} · cache {state_dir()}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
