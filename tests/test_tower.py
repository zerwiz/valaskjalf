"""test_tower.py — the hall reads the watchtower's doors, and says so plainly when the tower cannot answer.

    python3 apps/valaskjalf/tests/test_tower.py

  1 · the Services panel shows the tower's rows, redacted like every door's (no host name or address reaches it)
  2 · a tower that answers 503 is DOWN with its own reason; a tower that is absent is DOWN naming the install command
  3 · the Doors panel carries the tower's tunnel rows after the register's doors, and counts them
  4 · with the tower absent, Doors still answers, with one amber `tunnels — unmeasured` row, never a silent omission

The tower here is a tiny HTTP server on a free loopback port, with invented names. Nothing touches a real home.
"""
from __future__ import annotations

import http.server
import json
import os
import socket
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import doors   # noqa: E402
import wires   # noqa: E402

SERVICES = {"number": 1, "unit": "of 3 services not running", "counts": {"up": 2, "failed": 1}, "rows": [
    {"text": "desk — failed", "meta": "team · since Tue · desk.example.org answered nothing on 203.0.113.9",
     "tone": "red", "act": {"type": "door", "id": "desk"}},
    {"text": "site — up", "meta": "public", "tone": "", "act": {"type": "door", "id": "site"}},
    {"text": "db — up", "meta": "containers", "tone": "", "act": {"type": "shell", "cmd": "rm"}}]}
TUNNELS = {"number": 1, "unit": "of 2 tunnels on this machine dead or empty", "rows": [
    {"text": "tunnel alpha — dead", "meta": "0 connections · 1 hostname", "tone": "red",
     "act": {"type": "door", "id": "tunnel:alpha"}},
    {"text": "tunnel beta — live", "meta": "4 connections · 2 hostnames", "tone": ""}]}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Tower(http.server.BaseHTTPRequestHandler):
    answers: dict = {}

    def do_GET(self):  # noqa: N802
        code, body = self.answers.get(self.path, (404, {"error": "no such door"}))
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class TowerDoors(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k) for k in list(os.environ)
                      if k.startswith("VALASKJALF_") or k in ("GIMLE_YMIR_ROOT",)}
        self.tmp = tempfile.mkdtemp(prefix="valaskjalf-tower-")
        self.port = free_port()
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Tower)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        os.environ["VALASKJALF_HIMINBJORG_URL"] = f"http://127.0.0.1:{self.port}"
        # A Ymir runtime whose register declares no public door, so Doors is the tower's tunnels alone.
        root = os.path.join(self.tmp, "ymir")
        os.makedirs(os.path.join(root, "bin", "fleet"))
        with open(os.path.join(root, "bin", "fleet", "public-surfaces.py"), "w") as fh:
            fh.write("import json; print(json.dumps({'services': []}))\n")
        os.environ["GIMLE_YMIR_ROOT"] = root

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        for k in [k for k in os.environ if k.startswith("VALASKJALF_") or k == "GIMLE_YMIR_ROOT"]:
            del os.environ[k]
        os.environ.update(self.saved)

    def test_services_panel_is_the_towers_rows_redacted(self):
        Tower.answers = {"/doors/services": (200, SERVICES)}
        r = doors.read_panel("services")
        self.assertEqual(r["number"], 1)
        self.assertEqual(r["rows"][0]["text"], "desk — failed")
        self.assertEqual(r["rows"][0]["tone"], "red")
        self.assertNotIn("example.org", r["rows"][0]["meta"])
        self.assertNotIn("203.0.113.9", r["rows"][0]["meta"])
        self.assertEqual(r["rows"][0]["act"], {"type": "door", "id": "desk"})
        self.assertNotIn("act", r["rows"][2], "a row type the hall does not know carries no action")
        self.assertEqual(r["counts"], {"up": 2, "failed": 1})

    def test_a_tower_that_cannot_say_is_down_with_its_reason(self):
        Tower.answers = {"/doors/services": (503, {"error": "this machine keeps no services register"})}
        with self.assertRaises(doors.DoorError) as cm:
            doors.read_panel("services")
        self.assertEqual(cm.exception.state, "down")
        self.assertIn("no services register", cm.exception.reason)

    def test_an_absent_tower_is_down_naming_the_install(self):
        os.environ["VALASKJALF_HIMINBJORG_URL"] = f"http://127.0.0.1:{free_port()}"
        with self.assertRaises(doors.DoorError) as cm:
            doors.read_panel("services")
        self.assertIn("apps.sh install himinbjorg", cm.exception.reason)

    def test_doors_panel_carries_the_tunnels(self):
        Tower.answers = {"/doors/tunnels": (200, TUNNELS)}
        r = wires.read_doors()
        self.assertEqual([x["text"] for x in r["rows"]], ["tunnel alpha — dead", "tunnel beta — live"])
        self.assertEqual(r["number"], 1)
        self.assertIn("tunnels:", r["unit"])

    def test_tunnels_are_never_counted_as_doors(self):
        with open(os.path.join(os.environ["GIMLE_YMIR_ROOT"], "bin", "fleet", "public-surfaces.py"), "w") as fh:
            fh.write("import json; print(json.dumps({'services': {'one': 'http://127.0.0.1:%d'}}))\n" % free_port())
        Tower.answers = {"/doors/tunnels": (200, TUNNELS)}
        r = wires.read_doors()
        self.assertEqual(r["number"], 1, "one door is down; the dead tunnel is not a second door")
        self.assertEqual(r["unit"], "of 1 doors not answering · tunnels: 1 of 2 tunnels on this machine dead or empty")

    def test_doors_without_a_tower_says_tunnels_unmeasured(self):
        Tower.answers = {"/doors/tunnels": (503, {"error": "cloudflared is not installed here"})}
        r = wires.read_doors()
        self.assertEqual(r["rows"][-1]["text"], "tunnels — unmeasured")
        self.assertEqual(r["rows"][-1]["tone"], "amber")
        self.assertIn("cloudflared is not installed here", r["rows"][-1]["meta"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
