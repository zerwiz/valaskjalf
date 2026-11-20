#!/usr/bin/env python3
"""test_hall.py — Valaskjálf's doors and gate, proved by command.

    python3 apps/valaskjalf/tests/test_hall.py

  1 · the four states: live · cached (with its age) · down (naming the road) · unconfigured (naming the value)
  2 · a failed door is never a zero
  3 · the cache survives a restart and shows as cached, not blank
  4 · a declared JSON door replaces a built-in reader; a door answering non-JSON is down
  5 · redaction: addresses, host names, ports and home owners never reach a row
  6 · the wake queue's three line shapes are all read
  7 · the room: asks grouped with their answers; differing verdicts are marked; missing stamps are unattributed
  8 · the morning sentence names a blind panel first and drops zero clauses
  9 · the gate: no operator → nobody; a stranger → 403; the operator → 200; a write needs the page's header
 10 · the hall refuses a non-loopback bind

Every home, room and door here is a temporary directory with invented names. Nothing touches a real
home or the network beyond loopback.
"""
from __future__ import annotations

import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import doors   # noqa: E402
import server  # noqa: E402

ENV_KEYS = [k for k in os.environ if k.startswith("VALASKJALF_") or k in ("YMIR_HOME", "GIMLE_YMIR_ROOT", "GIMLE_OPERATOR")]


class Clean(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k) for k in list(ENV_KEYS) if k in os.environ}
        self.tmp = tempfile.mkdtemp(prefix="valaskjalf-test-")
        os.environ["HOME"] = self.tmp            # no default path can reach a real home
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(self.home, "state"))
        os.environ["YMIR_HOME"] = self.home

    def tearDown(self):
        for k in [k for k in os.environ if k.startswith("VALASKJALF_")]:
            del os.environ[k]
        os.environ.update(self.saved)

    def door(self, name, body, code=0):
        path = os.path.join(self.tmp, name)
        with open(path, "w") as fh:
            fh.write(f"#!/bin/sh\ncat <<'EOF'\n{body}\nEOF\nexit {code}\n")
        os.chmod(path, 0o755)
        return path


class States(Clean):
    def test_live_then_cached_with_age(self):
        good = self.door("refusals-ok", json.dumps({"number": 2, "unit": "refused", "rows": [{"text": "a", "tone": "red"}]}))
        os.environ["VALASKJALF_DOOR_REFUSALS"] = good
        board = doors.Board(os.path.join(self.tmp, "cache"))
        board.refresh("refusals")
        v = board.view("refusals")
        self.assertEqual(v["state"], "live")
        self.assertEqual(v["number"], 2)
        os.environ["VALASKJALF_DOOR_REFUSALS"] = self.door("refusals-bad", "", code=3)
        board.refresh("refusals")
        v = board.view("refusals", now=time.time() + 300)
        self.assertEqual(v["state"], "cached")
        self.assertIn("exited 3", v["reason"])
        self.assertEqual(v["age"], "5 min")
        self.assertEqual(v["number"], 2, "a cached panel shows the last good number, not a zero")

    def test_down_names_the_road_and_never_a_zero(self):
        os.environ["VALASKJALF_DOOR_UNWIRED"] = os.path.join(self.tmp, "no-such-door")
        board = doors.Board("")
        board.refresh("unwired")
        v = board.view("unwired")
        self.assertEqual(v["state"], "down")
        self.assertIn("no-such-door is not installed", v["reason"])
        self.assertIsNone(v["number"])

    def test_unconfigured_names_the_value(self):
        board = doors.Board("")
        board.refresh("refusals")
        v = board.view("refusals")
        self.assertEqual(v["state"], "unconfigured")
        self.assertTrue(v["reason"].startswith("VALASKJALF_DOOR_REFUSALS"))
        self.assertIsNone(v["number"])

    def test_missing_home_is_unconfigured(self):
        del os.environ["YMIR_HOME"]
        board = doors.Board("")
        board.refresh("now")
        self.assertEqual(board.view("now")["state"], "unconfigured")
        self.assertIn("YMIR_HOME", board.view("now")["reason"])

    def test_cache_survives_restart(self):
        os.environ["VALASKJALF_DOOR_BOARD"] = self.door("board", json.dumps({"rows": [{"text": "x"}]}))
        cache = os.path.join(self.tmp, "cache")
        doors.Board(cache).refresh("board")
        v = doors.Board(cache).view("board")       # a new hall, no reading yet
        self.assertEqual(v["state"], "cached")
        self.assertEqual(v["number"], 1)

    def test_non_json_door_is_down(self):
        os.environ["VALASKJALF_DOOR_MAIL"] = self.door("mail", "hello")
        board = doors.Board("")
        board.refresh("mail")
        self.assertEqual(board.view("mail")["state"], "down")
        self.assertIn("not with JSON", board.view("mail")["reason"])


class Readers(Clean):
    def test_redaction(self):
        text = doors.redact("ssh: connect to host seat.example.tailnet.net port 22 from 198.51.100.23 at /" "home/someone/x and h:8080")
        for leak in ("seat.example", "198.51.100.23", "port 22", "/" "home/someone", ":8080"):
            self.assertNotIn(leak, text)

    def test_wake_queue_three_shapes(self):
        with open(os.path.join(self.home, "state", ".wake-queue"), "w") as fh:
            fh.write("2026-01-01T10:00:00Z notify calendar HIGH in 1 min: a meeting\n")
            fh.write("1767261600\tdone\terrand-a\tshipped\n")
            fh.write("lock-ask key=ask-1 at=2026-01-01T09:00:00Z from=seat-b\n")
        r = doors.read_now()
        self.assertEqual(r["number"], 3)
        self.assertEqual(sum(1 for x in r["rows"] if x["tone"] == "bronze"), 1)

    def test_workers_counts_unfinished_and_flags_asks(self):
        st = os.path.join(self.home, "state")
        for name, line in (("a", "working: forging"), ("b", "needs-decision: pick one"), ("c", "done: shipped")):
            with open(os.path.join(st, f"{name}.status"), "w") as fh:
                fh.write(line + "\n")
        r = doors.read_workers()
        self.assertEqual(r["number"], 2)
        self.assertEqual([x["tone"] for x in r["rows"] if x["text"].startswith("b")], ["bronze"])

    def test_room_asks_and_attribution(self):
        room = os.path.join(self.tmp, "room")
        os.makedirs(room)
        os.environ["VALASKJALF_ROOM_DIR"] = room
        lines = {
            "seat-a": [{"ts": "2026-01-01T10:00:00Z", "from": "seat-a", "text": "may I judge #1?  [ask ask-20260101T100000Z-aa11]"}],
            "seat-b": [{"ts": "2026-01-01T10:01:00Z", "from": "seat-b", "machine": "host-b", "harness": "pi",
                        "text": "answers ask-20260101T100000Z-aa11 (asked by seat-a): yes, go"}],
            "seat-c": [{"ts": "2026-01-01T10:02:00Z", "from": "seat-c",
                        "text": "answers ask-20260101T100000Z-aa11 (asked by seat-a): no, wait for the heart"}],
        }
        for who, rows in lines.items():
            with open(os.path.join(room, who + ".jsonl"), "w") as fh:
                fh.write("\n".join(json.dumps(r) for r in rows) + "\n")
        r = doors.read_room()
        self.assertEqual(r["count"], 3)
        self.assertEqual(len(r["asks"]), 1)
        self.assertEqual(len(r["asks"][0]["answers"]), 2)
        self.assertTrue(r["asks"][0]["differ"], "a yes and a no are shown as differing, not smoothed")
        a = [x for x in r["lines"] if x["from"] == "seat-a"][0]
        b = [x for x in r["lines"] if x["from"] == "seat-b"][0]
        self.assertEqual((a["machine"], a["harness"]), ("", ""))
        self.assertEqual((b["machine"], b["harness"]), ("host-b", "pi"))

    def test_sentence(self):
        def v(pid, state, number=None, rows=()):
            return {"id": pid, "title": doors.PANELS[pid]["title"], "depth": doors.PANELS[pid]["depth"],
                    "state": state, "number": number, "rows": list(rows)}
        views = {"fleet": v("fleet", "down"), "now": v("now", "live", 0), "workers": v("workers", "live", 0),
                 "drift": v("drift", "live", 0), "refusals": v("refusals", "unconfigured"),
                 "unwired": v("unwired", "unconfigured")}
        s = doors.morning_sentence(views, "Ada", 8)
        self.assertEqual(s["greeting"], "Good morning, Ada.")
        self.assertIn("cannot see 1 panel live: the fleet (down)", s["clauses"][0]["text"])
        self.assertIn("not wired yet", s["clauses"][1]["text"])
        self.assertEqual(len(s["clauses"]), 2, "zero clauses are dropped, not softened")
        views["fleet"] = v("fleet", "live", 2)
        views["refusals"]["state"] = views["unwired"]["state"] = "live"
        views["refusals"]["number"] = views["unwired"]["number"] = 0
        views["fleet"]["rows"] = []
        s = doors.morning_sentence(views, "", 20)
        self.assertEqual(s["greeting"], "Good evening.")
        self.assertEqual([c["text"] for c in s["clauses"]], ["2 seats hold an arm."])


class Gate(Clean):
    def serve(self):
        server.HALL = server.Hall(doors.Board(""), start=False)
        srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def ask(self, port, path, who=None, method="GET", body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        h = dict(headers or {})
        if who:
            h["Remote-User"] = who
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        return r.status, r.read()

    def test_identity(self):
        port = self.serve()
        self.assertEqual(self.ask(port, "/health")[0], 200)
        code, body = self.ask(port, "/", who="ada")
        self.assertEqual(code, 503)
        self.assertIn(b"VALASKJALF_OPERATOR", body)
        os.environ["VALASKJALF_OPERATOR"] = "ada"
        self.assertEqual(self.ask(port, "/api/glance", who="stranger")[0], 403)
        self.assertEqual(self.ask(port, "/api/glance")[0], 403)
        code, body = self.ask(port, "/api/glance", who="Ada")
        self.assertEqual(code, 200)
        self.assertIn("sentence", json.loads(body))
        self.assertEqual(self.ask(port, "/static/../server.py", who="ada")[0], 404)

    def test_say_needs_the_page_header_and_a_door(self):
        os.environ["VALASKJALF_OPERATOR"] = "ada"
        port = self.serve()
        line = json.dumps({"text": "hello @seat-b", "mentions": ["seat-b"]})
        self.assertEqual(self.ask(port, "/api/room/say", "ada", "POST", line, {"Content-Type": "application/json"})[0], 403)
        code, body = self.ask(port, "/api/room/say", "ada", "POST", line, {"X-Valaskjalf": "1"})
        self.assertEqual(code, 409)
        self.assertEqual(json.loads(body)["state"], "unconfigured")
        got = os.path.join(self.tmp, "said.json")
        writer = os.path.join(self.tmp, "room-door")
        with open(writer, "w") as fh:
            fh.write(f"#!/bin/sh\ncat > '{got}'\n")
        os.chmod(writer, 0o755)
        os.environ["VALASKJALF_ROOM_DOOR"] = writer
        code, body = self.ask(port, "/api/room/say", "ada", "POST", line, {"X-Valaskjalf": "1"})
        self.assertEqual(code, 200)
        with open(got) as fh:
            said = json.load(fh)
        self.assertEqual((said["from"], said["mentions"]), ("ada", ["seat-b"]))

    def test_loopback_only(self):
        self.assertTrue(server.loopback_ok("127.0.0.1"))
        self.assertFalse(server.loopback_ok("0.0.0.0"))
        self.assertEqual(server.main(["--bind", "0.0.0.0", "--port", "0"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
