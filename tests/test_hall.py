#!/usr/bin/env python3
"""test_hall.py — Valaskjálf's doors and gate, proved by command.

    python3 tests/test_hall.py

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
 11 · the five seat states (idle · working · silent · asked-to-stop · asleep), and `unmeasured` never guessed
 12 · the seat door reads a fixture seat: tab-seated and meta-seated errands, a stop ask, a closed pane
 13 · the collector: a silent seat keeps its last answer and its age; WIP over the limit is bronze
 14 · a clock is not an address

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


HOMEP = "/" + "home" + "/someone"  # assembled at run time: no written-out home path in the tree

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
        board.refresh("prs")
        v = board.view("prs")
        self.assertEqual(v["state"], "unconfigured")
        self.assertTrue(v["reason"].startswith("VALASKJALF_GITHUB_REPOS"))
        self.assertIsNone(v["number"])

    def test_missing_home_is_unconfigured(self):
        del os.environ["YMIR_HOME"]
        board = doors.Board("")
        board.refresh("now")
        self.assertEqual(board.view("now")["state"], "unconfigured")
        self.assertIn("YMIR_HOME", board.view("now")["reason"])

    def test_cache_survives_restart(self):
        os.environ["VALASKJALF_DOOR_PRS"] = self.door("prs", json.dumps({"rows": [{"text": "x"}]}))
        cache = os.path.join(self.tmp, "cache")
        doors.Board(cache).refresh("prs")
        v = doors.Board(cache).view("prs")         # a new hall, no reading yet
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
        text = doors.redact("ssh: connect to host seat.example.tailnet.net port 22 from 192.0.2.3 at " + HOMEP + "/x and h:8080")
        for leak in ("seat.example", "192.0.2.3", "port 22", HOMEP, ":8080"):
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
                 "drift": v("drift", "live", 0), "mail": v("mail", "unconfigured"),
                 "prs": v("prs", "unconfigured")}
        s = doors.morning_sentence(views, "Ada", 8)
        self.assertEqual(s["greeting"], "Good morning, Ada.")
        self.assertIn("cannot see 1 panel live: the fleet (down)", s["clauses"][0]["text"])
        self.assertIn("not wired yet", s["clauses"][1]["text"])
        self.assertEqual(len(s["clauses"]), 2, "zero clauses are dropped, not softened")
        views["fleet"] = v("fleet", "live", 2)
        views["mail"]["state"] = views["prs"]["state"] = "live"
        views["mail"]["number"] = views["prs"]["number"] = 0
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


def _w(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class SeatStates(Clean):
    def setUp(self):
        super().setUp()
        import importlib.util
        spec = importlib.util.spec_from_file_location("seatdoor_t", doors.SEAT_DOOR)
        self.sd = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.sd)

    def test_five_states(self):
        c = self.sd.classify
        self.assertEqual(c({"status": "idle"}, True)[0], "idle")
        self.assertEqual(c({"status": "done"}, True)[0], "idle")
        self.assertEqual(c({"status": "working"}, True)[0], "working")
        st, why = c({"status": "working"}, True, stop_after=1000.0, turn_began=900.0)
        self.assertEqual(st, "asked-to-stop")
        self.assertIn("still working", why)
        self.assertEqual(c({"status": "idle"}, True, stop_after=1000.0)[0], "idle")   # it stopped: not asked-to-stop
        self.assertEqual(c(None, True)[0], "asleep")                                  # pane closed, errand open
        self.assertEqual(c(None, True, finished=True)[0], "finished")
        self.assertEqual(c({"status": "idle"}, True, holder=True, heartbeat_age=900, silent_after=300)[0], "silent")
        self.assertEqual(c(None, True, holder=True, lease_held=False)[0], "asleep")
        st, why = c(None, True, holder=True, heartbeat_age=4)                         # the arm outside herdr
        self.assertEqual(st, "held")
        self.assertIn("heartbeat 4s", why)
        self.assertEqual(c(None, False, holder=True)[0], "held")                      # no herdr at all: still held
        self.assertEqual(c(None, True, holder=True, lease_held=None)[0], "unmeasured")  # never guessed
        self.assertEqual(c({"status": "working"}, False)[0], "unmeasured")

    def test_stop_words(self):
        self.assertTrue(self.sd.is_stop("STOP — stand down, the plan changed"))
        self.assertTrue(self.sd.is_stop("please stop now"))
        self.assertFalse(self.sd.is_stop("do not stop until it is green"))
        self.assertFalse(self.sd.is_stop("the bus stops here is a non-stop phrase"))

    def test_seat_door_on_a_fixture_seat(self):
        home = tempfile.mkdtemp()
        state = os.path.join(home, "state")
        os.makedirs(os.path.join(state, "fleet"))
        os.makedirs(os.path.join(state, "eindri-reports"))
        now = int(time.time())
        _w(os.path.join(state, "alpha.meta"), f"backend=herdr\nwindow=w1:p1\nharness=claude\nmodel=m\nlaunched={now - 600}\n")
        _w(os.path.join(state, "alpha.status"), "working: seated\n")
        _w(os.path.join(state, "beta.meta"), f"backend=herdr\nwindow=w9:p9\nlaunched={now - 600}\n")
        _w(os.path.join(state, "beta.status"), "working: seated\n")
        _w(os.path.join(state, "gamma.meta"), f"backend=herdr\nwindow=w2:p1\nlaunched={now - 600}\n")
        _w(os.path.join(state, "gamma.status"), "done: committed on eindri/gamma (not pushed)\n")
        _w(os.path.join(state, "herdr-seats"), "w3:t1\tdelta\nthe brief…\n")
        _w(os.path.join(state, "fleet", "messages.jsonl"), 
            json.dumps({"epoch": now - 60, "to": "w1:p1", "text": "stop now — the Allfather changed the plan"}) + "\n")
        panes = {"w1:p1": {"status": "working", "agent": "claude", "tab": "w1:t1", "title": ""},
                 "w3:p1": {"status": "idle", "agent": "pi", "tab": "w3:t1", "title": ""}}
        os.environ["YMIR_HOME"] = home
        os.environ["YMIR_RUNTIME_DIR"] = home        # no rodd-arm.sh here: the holder is a named fault
        self.sd.herdr_panes = lambda faults: panes
        doc = self.sd.report()
        by = {e["id"]: e for e in doc["errands"]}
        self.assertEqual(by["alpha"]["state"], "asked-to-stop")
        self.assertEqual(by["beta"]["state"], "asleep")
        self.assertEqual(by["delta"]["state"], "idle")
        self.assertEqual([f["id"] for f in doc["finished"]], ["gamma"])
        self.assertIs(doc["finished"][0]["pushed"], False)
        self.assertIsNone(doc["holder"])
        self.assertTrue(any("rodd-arm" in f for f in doc["faults"]))
        os.environ.pop("YMIR_RUNTIME_DIR", None)

    def test_collector_rows_and_wip(self):
        now = time.time()
        live = {"machine": "host-a", "answer": "live", "doc": {
            "measured_epoch": now, "road": "local", "faults": [],
            "holder": {"seat": "Ada", "state": "working", "why": "the session is in a turn"},
            "errands": [{"id": f"e{i}", "state": "working", "why": "in a turn", "harness": "claude"} for i in range(4)],
            "finished": [{"id": "f1", "pushed": False, "status_epoch": now - 60, "line": "done (not pushed)"}]}}
        gone = {"machine": "host-b", "answer": "silent", "reason": "its road did not open (ssh)",
                "doc": {"measured_epoch": now - 600, "holder": {"seat": "Bo", "state": "idle", "why": ""},
                        "errands": [], "finished": []}}
        # stubbed, not seeded: a hall thread left by an earlier test may collect again at any moment
        self.addCleanup(setattr, doors.COLLECTOR, "read", doors.COLLECTOR.read)
        doors.COLLECTOR.read = lambda: {"seats": [live, gone], "measured": now}
        f = doors.read_seats_fleet()
        rows = {r["machine"]: r for r in f["rows"]}
        self.assertEqual(rows["host-a"]["state"], "working")
        self.assertEqual(rows["host-b"]["state"], "silent")
        self.assertIn("10 min ago", rows["host-b"]["meta"])
        self.assertNotIn("@", rows["host-b"]["meta"])
        w = doors.read_seats_workers()
        self.assertEqual(w["rows"][0]["state"], "wip")
        self.assertEqual(w["rows"][0]["tone"], "bronze")
        self.assertTrue(any(r["state"] == "finished" for r in w["rows"]))
        views = {pid: dict(doors.PANELS[pid], id=pid, depth=doors.PANELS[pid]["depth"], state="unconfigured",
                           rows=[], number=None) for pid in doors.PANELS}
        views["fleet"] = dict(views["fleet"], state="live", **f)
        views["workers"] = dict(views["workers"], state="live", **w)
        text = " ".join(c["text"] for c in doors.morning_sentence(views, "", 9)["clauses"])
        self.assertIn("over the WIP limit on host-a", text)
        self.assertIn("1 is silent", text)
        doors.COLLECTOR.result = None

    def test_clock_is_not_an_address(self):
        self.assertEqual(doors.redact("done at 13:51 CET"), "done at 13:51 CET")
        self.assertNotIn("8080", doors.redact("host-a:8080 and 192.0.2.1:22"))


class Live(Clean):
    """The stream, the acts, and the laws that hold over both (plan 334 · the 2026-11-21 errand)."""

    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.home, "hodd", "memory"))
        self.runes = os.path.join(self.home, "hodd", "memory", "runes_audit.md")
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with open(self.runes, "w") as fh:
            fh.write("# runes\n")
            fh.write(json.dumps({"timestamp": now, "actor": "garmr", "event": "notify",
                                 "message": "[garmr/HIGH] a listener on 192.0.2.9:8080 at " + HOMEP + "/x"}) + "\n")
        os.environ["VALASKJALF_OPERATOR"] = "ada"

    def serve(self, start=True):
        os.environ["VALASKJALF_WATCH_SECONDS"] = "0.2"
        server.HALL = server.Hall(doors.Board(""), start=start)
        srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def test_stream_sends_a_change_within_two_seconds(self):
        port = self.serve()
        time.sleep(1.5)                                  # the first readings land
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("GET", "/api/stream?topics=glance", headers={"Remote-User": "ada"})
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        self.assertTrue(r.getheader("Content-Type").startswith("text/event-stream"))
        self.assertEqual(r.getheader("X-Accel-Buffering"), "no")
        self.assertIsNone(r.getheader("Content-Length"), "a stream that names its length is buffered by a proxy")
        got: list = []

        def read():
            while True:
                line = r.fp.readline()
                if not line:
                    return
                got.append(line.decode())
        threading.Thread(target=read, daemon=True).start()
        deadline = time.time() + 5
        while time.time() < deadline and not any(x.startswith("event: glance") for x in got):
            time.sleep(0.05)
        self.assertTrue(any(x.startswith("event: glance") for x in got), "the stream opens with the whole glance")
        mark = len(got)
        wrote = time.time()
        with open(os.path.join(self.home, "state", ".wake-queue"), "a") as fh:
            fh.write("2026-01-01T10:00:00Z notify calendar HIGH in 1 min: a meeting\n")
        hit = None
        while time.time() - wrote < 2.0 and hit is None:
            for i, x in enumerate(got[mark:]):
                if x.startswith("event: panel") and '"id": "now"' in (got[mark + i + 1] if mark + i + 1 < len(got) else "") \
                        or x.startswith("data:") and '"id":"now"' in x and "calendar" in x:
                    hit = time.time() - wrote
                    break
            time.sleep(0.05)
        self.assertIsNotNone(hit, "the Now panel was pushed within 2 s of the wake queue's write")
        body = "".join(got)
        for leak in ("192.0.2.9", ":8080", HOMEP):
            self.assertNotIn(leak, body, "redaction holds on the stream")
        c.close()

    def test_gate_holds_over_stream_and_acts(self):
        port = self.serve(start=False)
        for path, method in (("/api/stream", "GET"), ("/api/act", "POST"), ("/api/merge-identity", "GET")):
            for who in (None, "stranger", "ada2"):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                h = {"X-Valaskjalf": "1", "Content-Type": "application/json"}
                if who:
                    h["Remote-User"] = who
                c.request(method, path, body='{"kind":"alarm.ack","key":"aaaaaaaaaaaa"}' if method == "POST" else None,
                          headers=h)
                self.assertEqual(c.getresponse().status, 403, f"{path} refuses {who}")
                c.close()
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("POST", "/api/act", body='{"kind":"alarm.ack","key":"aaaaaaaaaaaa"}', headers={"Remote-User": "ada"})
        self.assertEqual(c.getresponse().status, 403, "an act needs the page's own header")

    def test_a_slow_click_answers_in_time_and_its_job_carries_the_result(self):
        """A tunnel cuts a request silent for ~125 s: a click still running after ACT_WAIT answers 202 and a job."""
        import acts
        port = self.serve(start=False)
        saved_act, saved_wait = acts.act, server.ACT_WAIT
        server.ACT_WAIT = 0.3
        acts.act = lambda kind, doc, kick: (time.sleep(1.0), (200, {"state": "done", "said": "merged"}))[1]
        try:
            def req(method, path, body=None):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request(method, path, body=body, headers={"Remote-User": "ada", "X-Valaskjalf": "1",
                                                            "Content-Type": "application/json"})
                r = c.getresponse()
                out = (r.status, json.loads(r.read() or b"{}"))
                c.close()
                return out
            t0 = time.time()
            st, body = req("POST", "/api/act", '{"kind":"pr.merge","number":1}')
            self.assertEqual(st, 202, body)
            self.assertLess(time.time() - t0, 0.9, "answered before the click ended")
            self.assertEqual(req("GET", "/api/job?id=" + body["job"])[0], 202, "still running")
            time.sleep(1.0)
            self.assertEqual(req("GET", "/api/job?id=" + body["job"]), (200, {"state": "done", "said": "merged"}))
            self.assertEqual(req("GET", "/api/job?id=nope")[0], 404)
            acts.act = lambda kind, doc, kick: (200, {"state": "done", "said": "quick"})
            self.assertEqual(req("POST", "/api/act", '{"kind":"alarm.ack"}'), (200, {"state": "done", "said": "quick"}))
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("GET", "/api/job?id=" + body["job"], headers={"Remote-User": "stranger"})
            self.assertEqual(c.getresponse().status, 403, "a job is the operator's alone")
            c.close()
        finally:
            acts.act, server.ACT_WAIT = saved_act, saved_wait

    def test_ack_is_a_rune_and_hides_the_alarm(self):
        import wires
        now = wires.read_now()
        self.assertEqual(now["number"], 1)
        key = now["rows"][0]["act"]["key"]
        for leak in ("192.0.2.9", ":8080", HOMEP):
            self.assertNotIn(leak, json.dumps(now))
        with open(self.runes, "a") as fh:
            fh.write(json.dumps({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "actor": "valaskjalf",
                                 "event": "hall.ack", "message": f"key={key} acknowledged"}) + "\n")
        self.assertEqual(wires.read_now()["number"], 0, "an acknowledged alarm leaves Now")
        with open(self.runes, "a") as fh:
            fh.write(json.dumps({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "actor": "valaskjalf",
                                 "event": "hall.unack", "message": f"key={key} undone"}) + "\n")
        self.assertEqual(wires.read_now()["number"], 1, "the undo is one more Rune, and it rings again")

    def test_a_pr_notice_is_not_a_loud_alarm(self):
        """2026-11-25: 37 of 39 'loud alarms' were the PR watcher's notices. They stay out of Now and Repeats."""
        import wires
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with open(self.runes, "a") as fh:
            for i, words in enumerate(["• new PR #12 by ada: a title — CI blocked, open 0h",
                                       "• PR #12 still open after 2h: a title — CI blocked",
                                       "• PR #11 left the queue (merged or closed): another"] * 3):
                fh.write(json.dumps({"timestamp": stamp, "actor": "engine", "event": "notify",
                                     "message": f"[host-a · engine/HIGH] {words}"}) + "\n")
        now = wires.read_now()
        self.assertEqual(now["number"], 1, "only the hound's alarm is loud; the PR notices are news")
        self.assertIn("pull-request notices are left to the Work panel", now["note"])
        self.assertFalse(any("PR #" in r["text"] for r in wires.read_repeats()["rows"]))
        self.assertTrue(wires.is_pr_notice("[host-a · engine/HIGH] • PR #3 still open after 9h: x"))
        self.assertFalse(wires.is_pr_notice("[host-a · cron/HIGH] job failed (rc=1): a PR #3 job"))

    def test_crons_counts_what_fails_on_the_house_clock(self):
        """2026-11-25: the rail read 147 — the same 49 jobs counted on three seats. It counts failures now, on the
        heart's clock only; a worker seat's stopped clock is not a fault."""
        import wires
        os.makedirs(os.path.join(self.home, "hodd", "data"), exist_ok=True)
        with open(os.path.join(self.home, "hodd", "data", "fleet.json"), "w") as fh:
            json.dump({"hosts": {"host-a": {"roles": ["heart"]}, "host-b": {"roles": ["dev"]}}}, fh)
        ep = time.time() - 600
        seats = [
            {"machine": "host-a", "answer": "live", "doc": {"cron": {"state": "running", "jobs": 49, "invalid": 1, "last": [
                {"job": "a.sh", "epoch": ep - 60, "mark": "said failed"}, {"job": "a.sh", "epoch": ep, "mark": ""},
                {"job": "b.sh", "epoch": ep, "mark": "said failed"}]}}},
            {"machine": "host-b", "answer": "live", "doc": {"cron": {"state": "stopped", "jobs": 49, "last": [
                {"job": "c.sh", "epoch": ep, "mark": "said failed"}]}}},
        ]
        saved = doors.COLLECTOR.read
        doors.COLLECTOR.read = lambda: {"seats": seats}
        self.addCleanup(setattr, doors.COLLECTOR, "read", saved)
        out = wires.read_crons_fleet()
        self.assertEqual(out["number"], 2, "b.sh failing + one unreadable line; a.sh recovered; host-b is a worker")
        self.assertIn("49 jobs declared on it", out["unit"])
        worker = next(r for r in out["rows"] if r["text"].startswith("host-b"))
        self.assertEqual(worker["tone"], "", "a worker seat's stopped clock is quiet")
        seats[0]["doc"]["cron"]["state"] = "stopped"
        self.assertEqual(wires.read_crons_fleet()["number"], 3, "a stopped house clock is itself a failure")

    def test_a_door_refused_at_the_edge_is_not_answering(self):
        """2026-11-25: the edge answered 403 to the library's default agent, so every door read 'answering'."""
        import io
        import urllib.error
        import wires
        self.assertNotIn("urllib", wires.PROBE_AGENT.lower(), "the probe names itself")
        edge = urllib.error.HTTPError("https://example.org/", 403, "Forbidden", {"cf-mitigated": "challenge"},
                                      io.BytesIO(b""))
        self.assertTrue(wires.edge_refused(edge))
        coded = urllib.error.HTTPError("https://example.org/", 403, "Forbidden", {}, io.BytesIO(b"error code: 1010"))
        self.assertTrue(wires.edge_refused(coded))
        app = urllib.error.HTTPError("https://example.org/", 403, "Forbidden", {}, io.BytesIO(b"sign in first"))
        self.assertFalse(wires.edge_refused(app), "a 403 from the service itself is its own door")

    def test_every_act_writes_a_rune(self):
        """Table-driven over every kind in acts.ACTS: each act that hands, changes or merges something writes exactly
        one Rune and answers 200; each read writes none. A kind added to ACTS without a row here fails this test."""
        import acts
        here = acts.here()
        for shelf, name in (("eindri-reports", "e1.md"), ("eindri-questions", "e1.md")):
            os.makedirs(os.path.join(self.home, "state", shelf), exist_ok=True)
            with open(os.path.join(self.home, "state", shelf, name), "w") as fh:
                fh.write("a line\n")
        os.environ.update(VALASKJALF_MERGE_LOGIN="ada", VALASKJALF_KEEPER_MACHINE=here)

        def run(argv, timeout=60, stdin=None):
            if argv[:3] == ["gh", "api", "user"]:
                return "ada\n"
            if argv[:3] == ["herdr", "agent", "read"]:
                return json.dumps({"result": {"text": "a pane line"}})
            return ""
        carved = []
        saved = {k: getattr(acts, k) for k in ("rune", "run", "door", "machines", "_pr_now", "_report")}
        saved_col = doors.COLLECTOR.result if hasattr(doors.COLLECTOR, "result") else None
        self.addCleanup(lambda: ([setattr(acts, k, v) for k, v in saved.items()],
                                 setattr(doors.COLLECTOR, "result", saved_col)))
        acts.rune = lambda kind, msg: carved.append((kind, msg)) or True
        acts.run = run
        acts._report = lambda *a: "filed P-0001 — the arm holder is woken"
        acts.door = lambda *parts: "bin/" + "/".join(parts)
        acts.machines = lambda: {here}
        acts._pr_now = lambda repo, n: {"state": "OPEN", "headRefOid": "a" * 40, "title": "t", "isDraft": False,
                                        "reviewDecision": "APPROVED", "mergeable": "MERGEABLE",
                                        "statusCheckRollup": [{"conclusion": "SUCCESS"}]}
        doors.COLLECTOR.result = {"seats": [{"machine": here, "doc": {"cron": {"tail": ["ran"]}}}]}
        pr = {"repo": "example/gimle", "number": 7, "head": "a" * 40}
        table = {
            "alarm.ack": {"key": "abcdefabcdef", "text": "x"},
            "alarm.silence": {"key": "abcdefabcdef", "hours": "24"},
            "alarm.unack": {"key": "abcdefabcdef"},
            "alarm.mend": {"subject": "a row"},
            "problem.report": {"page": "Valaskjálf", "text": "it does nothing"},
            "seat.road": {"machine": here},
            "seat.read": {"machine": here, "pane": "w1:p1"},
            "seat.tell": {"machine": here, "text": "a line"},
            "seat.stop": {"machine": here},
            "errand.report": {"id": "e1"},
            "errand.question": {"id": "e1"},
            "errand.steer": {"id": "e1", "machine": here, "text": "a line"},
            "errand.answer": {"id": "e1", "machine": here, "text": "yes"},
            "errand.close": {"id": "e1", "machine": here, "terminal": "done"},
            "cron.tail": {"machine": here},
            "cron.run": {"machine": here, "job": "nornir-job-observer.sh"},
            "pr.merge": dict(pr),
            "pr.merge_green": {"items": [dict(pr)]},
            "pr.judge": {"repo": "example/gimle", "number": 7},
            "mail.draft": {"thread": "abcd1234", "subject": "s"},
            "mail.handle": {"thread": "abcd1234", "how": "answered by phone"},
            "mail.read": {"thread": "abcd1234"},
            "mail.unread": {"thread": "abcd1234"},
            "mail.undo": {"thread": "abcd1234"},
            "mail.pull": {},
            "work.show": {"key": "pr:example/gimle#7"},
            "work.steer": {"key": "pr:example/gimle#7", "seat": "host-a", "text": "check the build"},
            "work.release": {"key": "pr:example/gimle#7", "seat": "host-a"},
            "door.probe": {"id": "board"},
        }
        self.assertEqual(set(table), set(acts.ACTS), "every act in the table, and nothing the table does not know")
        for kind, body in table.items():
            with self.subTest(kind=kind):
                carved.clear()
                code, out = acts.act(kind, dict(body), lambda *a: None)
                self.assertEqual(code, 200, f"{kind}: {out}")
                if kind in acts.READS:
                    self.assertEqual(carved, [], f"{kind} is a read: no Rune")
                else:
                    self.assertEqual(len(carved), 1, f"{kind} writes exactly one Rune ({carved})")
        self.assertEqual(acts.act("alarm.ack", {"key": "../../etc"}, lambda *a: None)[0], 400, "a key not in its shape")
        self.assertEqual(acts.act("rm.rf", {}, lambda *a: None)[0], 404, "no action that is not in the table")

    def test_the_board_left(self):
        """Gimlé plan 359: the Board panel and the card acts left with Plane; every other panel and act stays."""
        import acts
        self.assertNotIn("board", doors.PANELS)
        self.assertEqual([k for k in acts.ACTS if k.startswith("card.")], [])
        self.assertNotIn("card", doors.ACT_TYPES)
        for pid in ("fleet", "now", "workers", "mail", "prs", "drift", "repeats", "refusals", "unwired", "services",
                    "crons"):
            self.assertIn(pid, doors.PANELS)
        with open(os.path.join(os.path.dirname(HERE), "static", "hall.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertNotIn("card.make", js)
        self.assertNotIn('id: "board"', js)

    def test_mail_marks_go_through_handle_sh_and_undo(self):
        """Done, Read and their undo are marks through Ymir's bin/mail/handle.sh with fixed arguments; Done takes its
        reason from `how` or from the sheet's `text`, and hands back an undo; a thread key out of shape is refused."""
        import acts
        ran = []
        saved = (acts.run, acts.rune, acts.door)
        self.addCleanup(lambda: (setattr(acts, "run", saved[0]), setattr(acts, "rune", saved[1]),
                                 setattr(acts, "door", saved[2])))
        acts.run = lambda argv, timeout=60, stdin=None: ran.append(argv) or ""
        acts.rune = lambda *a: True
        acts.door = lambda *parts: "bin/" + "/".join(parts)
        kicked = []
        code, out = acts.act("mail.handle", {"thread": "abcd1234", "text": "answered by phone"}, kicked.append)
        self.assertEqual(code, 200, out)
        self.assertEqual(ran[-1][1], "bin/mail/handle.sh")
        self.assertEqual(ran[-1][-3:], ["done", "abcd1234", "answered by phone"])
        self.assertEqual(out["undo"], {"kind": "mail.undo", "thread": "abcd1234"})
        self.assertEqual(kicked, ["mail"])
        acts.act("mail.undo", {"thread": "abcd1234"}, lambda *a: None)
        self.assertEqual(ran[-1][-2:], ["undo", "abcd1234"])
        code, out = acts.act("mail.read", {"thread": "abcd1234"}, lambda *a: None)
        self.assertEqual(ran[-1][-2:], ["read", "abcd1234"])
        self.assertEqual(out["undo"]["kind"], "mail.unread")
        code, _ = acts.act("mail.handle", {"thread": "../../etc"}, lambda *a: None)
        self.assertEqual(code, 400)

    def test_mail_rows_carry_lane_who_and_done(self):
        """The mail panel: every lane (needs you · waiting · answered), a thread marked done in its own lane, a bare
        address made a readable name, and when the mailbox was last read."""
        import wires
        root = os.path.join(self.tmp, "ymir-mail")
        os.makedirs(os.path.join(root, "bin", "mail"))
        doc = {"counts": {"needs-you": 1, "waiting-on-them": 1, "answered": 0, "closed": 2},
               "threads": [
                   {"thread_key": "t-need", "lane": "needs-you", "correspondent": "Ada Example", "subject": "Two questions",
                    "messages": 1, "age_days": 3, "unanswered_days": 3, "unread": True},
                   {"thread_key": "t-wait", "lane": "waiting-on-them", "correspondent": "bo.example" "@example.org",   # split: no whole address in the source
                    "subject": "The invoice", "messages": 2, "age_days": 6},
                   {"thread_key": "t-done", "lane": "closed", "lane_reason": "done", "done_how": "answered by phone",
                    "correspondent": "Cy", "subject": "Call me", "messages": 1, "age_days": 2},
                   {"thread_key": "t-old", "lane": "closed", "lane_reason": "nothing-owed", "correspondent": "Dee",
                    "subject": "A notice", "messages": 1, "age_days": 2}]}
        door = os.path.join(root, "bin", "mail", "threads.sh")
        with open(door, "w") as fh:
            fh.write("#!/usr/bin/env bash\ncat <<'JSON'\n" + json.dumps(doc) + "\nJSON\n")
        open(os.path.join(root, "bin", "mail", "handle.sh"), "w").close()
        os.environ["GIMLE_YMIR_ROOT"] = root
        out = wires.read_mail()
        lanes = {r["act"]["thread"]: r["act"]["lane"] for r in out["rows"]}
        self.assertEqual(lanes, {"t-need": "needs-you", "t-wait": "waiting-on-them", "t-done": "done"})
        wait = [r for r in out["rows"] if r["act"]["thread"] == "t-wait"][0]
        self.assertEqual(wait["act"]["who"], "Bo Example")
        self.assertNotIn("‹mail›", wait["text"])
        done = [r for r in out["rows"] if r["act"]["thread"] == "t-done"][0]
        self.assertEqual(done["act"]["how"], "answered by phone")
        self.assertEqual(out["counts"]["done"], 1)
        self.assertTrue(out["rows"][0]["act"]["marks"])

    def test_new_mail_that_owes_nothing_still_shows_and_needs_you_agrees(self):
        import wires
        root = os.path.join(self.tmp, "ymir-new")
        os.makedirs(os.path.join(root, "bin", "mail"))
        t = {"lane": "closed", "lane_reason": "nothing-owed", "correspondent": "Dee", "messages": 1, "age_days": 0}
        doc = {"counts": {"needs-you": 1}, "threads": [
            dict(t, thread_key="t-new", subject="A notice", last_direction="in", last_at="2026-01-02T10:00:00Z"),
            dict(t, thread_key="t-stale", subject="Old notice", last_direction="in", age_days=wires.MAIL_NEW_DAYS + 1),
            {"thread_key": "t-need", "lane": "needs-you", "correspondent": "Ada", "subject": "Q", "messages": 1,
             "age_days": 3, "last_direction": "in", "last_at": "2025-12-30T10:00:00Z"}]}
        with open(os.path.join(root, "bin", "mail", "threads.sh"), "w") as fh:
            fh.write("#!/usr/bin/env bash\ncat <<'JSON'\n" + json.dumps(doc) + "\nJSON\n")
        os.environ["GIMLE_YMIR_ROOT"] = root
        out = wires.read_mail()
        acts_of = {r["act"]["thread"]: r["act"] for r in out["rows"]}
        self.assertEqual(sorted(acts_of), ["t-need", "t-new"])
        self.assertEqual(acts_of["t-new"]["lane"], "no-reply")
        self.assertTrue(acts_of["t-new"]["inbound"])
        self.assertEqual(out["number"], sum(1 for a in acts_of.values() if a["lane"] == "needs-you"))
        said = doors.morning_sentence({"mail": {"id": "mail", "title": "Mail", "depth": "glance", "state": "live",
                                                "rows": out["rows"], "number": out["number"]}}, "", 9)
        self.assertIn("1 mail waiting on you", " ".join(c["text"] for c in said["clauses"]))

    def test_check_mail_now_answers_with_what_it_found(self):
        import acts
        root = os.path.join(self.tmp, "ymir-pull")
        os.makedirs(os.path.join(root, "bin", "mail"))
        os.makedirs(os.path.join(root, "bin", "time"))
        held = os.path.join(root, "held")
        with open(held, "w") as fh:
            fh.write("3")
        with open(os.path.join(root, "bin", "mail", "threads.sh"), "w") as fh:
            fh.write('#!/usr/bin/env bash\nprintf \'{"totals":{"messages":%s}}\\n\' "$(cat "' + held + '")"\n')
        job = os.path.join(root, "bin", "time", "nornir-job-gna-mail.sh")
        os.environ["GIMLE_YMIR_ROOT"] = root
        saved, acts.rune = acts.rune, lambda *a: None
        self.addCleanup(lambda: setattr(acts, "rune", saved))
        for body, said in (('echo 5 > "' + held + '"', "mailbox checked — 2 new messages"),
                           ("true", "mailbox checked — nothing new")):
            with open(job, "w") as fh:
                fh.write(body + "\n")
            code, out = acts.act("mail.pull", {}, lambda *a: None)
            self.assertEqual((code, out["said"]), (200, said))
        with open(job, "w") as fh:
            fh.write("exit 3\n")
        code, out = acts.act("mail.pull", {}, lambda *a: None)
        self.assertEqual(code, 502)
        self.assertIn("exit 3", out["reason"])
        self.assertFalse(acts._PULL.locked(), "a failed check never leaves the button stuck")

    def test_errand_close_is_the_errands_terminal_act(self):
        """Close goes through eindri-acclaim.sh --terminal, the errand's own terminal door — never seats.sh close,
        which closes a pane by its pane id."""
        import acts
        ran, handed = [], []
        root = os.path.join(self.tmp, "ymir")
        os.makedirs(os.path.join(root, "bin", "agents"))
        open(os.path.join(root, "bin", "agents", "eindri-acclaim.sh"), "w").close()
        os.environ["GIMLE_YMIR_ROOT"] = root
        saved = (acts.run, acts.rune, acts.machines, acts.arm_send)
        self.addCleanup(lambda: (setattr(acts, "run", saved[0]), setattr(acts, "rune", saved[1]),
                                 setattr(acts, "machines", saved[2]), setattr(acts, "arm_send", saved[3])))
        acts.run = lambda argv, timeout=60, stdin=None: ran.append(argv) or ""
        acts.rune = lambda *a: True
        acts.machines = lambda: {acts.here(), "host-b"}
        acts.arm_send = lambda m, line: handed.append((m, line)) or "handed"
        code, out = acts.act("errand.close", {"id": "fix-1", "machine": acts.here(), "terminal": "failed",
                                              "text": "stuck"}, lambda *a: None)
        self.assertEqual(code, 200, out)
        self.assertEqual(os.path.basename(ran[-1][1]), "eindri-acclaim.sh")
        self.assertEqual(ran[-1][2:], ["fix-1", "--terminal", "failed", "--line", "stuck"])
        code, out = acts.act("errand.close", {"id": "fix-2", "machine": "host-b"}, lambda *a: None)
        self.assertEqual(code, 200, out)
        self.assertIn("eindri-acclaim.sh fix-2 --terminal done", handed[-1][1])
        self.assertNotIn("seats.sh", handed[-1][1])

    def test_merge_only_as_him_and_red_needs_anyway(self):
        import acts
        carved, ran = [], []
        saved = (acts.rune, acts.gh_login, acts._pr_now, acts.run)
        self.addCleanup(lambda: (setattr(acts, "rune", saved[0]), setattr(acts, "gh_login", saved[1]),
                                 setattr(acts, "_pr_now", saved[2]), setattr(acts, "run", saved[3])))
        acts.rune = lambda kind, msg: carved.append((kind, msg)) or True
        acts.run = lambda argv, timeout=60, stdin=None: ran.append(argv) or ""
        head = "a" * 40
        pr = {"state": "OPEN", "headRefOid": head, "title": "t", "reviewDecision": "APPROVED", "mergeable": "MERGEABLE",
              "statusCheckRollup": [{"conclusion": "SUCCESS"}, {"conclusion": "FAILURE"}]}
        acts._pr_now = lambda repo, n: pr
        body = {"repo": "example/gimle", "number": 7, "head": head}
        code, out = acts.act("pr.merge", dict(body), lambda *a: None)
        self.assertEqual((code, out["state"]), (403, "refused"))
        self.assertIn("VALASKJALF_MERGE_LOGIN", out["reason"])
        os.environ["VALASKJALF_MERGE_LOGIN"] = "ada"
        acts.gh_login = lambda fresh=False: "someone-else"
        code, out = acts.act("pr.merge", dict(body), lambda *a: None)
        self.assertEqual(code, 403)
        self.assertIn("someone-else", out["reason"], "the refusal names whose login it found")
        self.assertEqual(ran, [], "nothing ran under another hand")
        acts.gh_login = lambda fresh=False: "Ada"
        code, out = acts.act("pr.merge", dict(body), lambda *a: None)
        self.assertEqual((code, out["state"]), (409, "needs-anyway"), "a red gate needs the second click")
        code, out = acts.act("pr.merge", dict(body, anyway=True, method="squash"), lambda *a: None)
        self.assertEqual(code, 200, out)
        self.assertEqual(ran[-1][:6], ["gh", "pr", "merge", "7", "-R", "example/gimle"])
        self.assertIn("--squash", ran[-1])
        self.assertEqual(ran[-1][-2:], ["--match-head-commit", head])
        self.assertEqual(carved[-1][0], "merge")
        self.assertIn(head, carved[-1][1], "the Rune names the head sha")
        code, out = acts.act("pr.merge", dict(body, head="b" * 40), lambda *a: None)
        self.assertEqual(code, 409, "a PR that moved under the click is not merged")
        pr["statusCheckRollup"] = [{"conclusion": "SUCCESS"}]
        code, out = acts.act("pr.merge_green", {"items": [dict(body), {"repo": "x/y", "number": "8"}]}, lambda *a: None)
        self.assertEqual(code, 200)
        self.assertIn("#7", out["said"])

    def test_only_measured_green_and_approved_merges_on_one_click(self):
        """His law (2026-11-21): green and approved merges on one click; pending, unmeasured, red, unapproved or
        conflicting needs the second, explicit click; merge-all-green re-checks every PR on the server."""
        import acts
        ran = []
        saved = (acts.rune, acts.gh_login, acts._pr_now, acts.run)
        self.addCleanup(lambda: (setattr(acts, "rune", saved[0]), setattr(acts, "gh_login", saved[1]),
                                 setattr(acts, "_pr_now", saved[2]), setattr(acts, "run", saved[3])))
        acts.rune = lambda kind, msg: True
        acts.run = lambda argv, timeout=60, stdin=None: ran.append(argv) or ""
        acts.gh_login = lambda fresh=False: "ada"
        os.environ["VALASKJALF_MERGE_LOGIN"] = "ada"
        head = "a" * 40
        green = {"state": "OPEN", "headRefOid": head, "title": "t", "reviewDecision": "APPROVED",
                 "mergeable": "MERGEABLE", "isDraft": False, "statusCheckRollup": [{"conclusion": "SUCCESS"}]}
        cases = {
            "pending": dict(green, statusCheckRollup=[{"conclusion": "SUCCESS"}, {"status": "IN_PROGRESS"}]),
            "no gates": dict(green, statusCheckRollup=[]),
            "red": dict(green, statusCheckRollup=[{"conclusion": "FAILURE"}]),
            "unapproved": dict(green, reviewDecision="REVIEW_REQUIRED"),
            "no review": dict(green, reviewDecision=""),
            "conflicting": dict(green, mergeable="CONFLICTING"),
        }
        prs = dict(cases, green=green, draft=dict(green, isDraft=True))
        numbers = {name: i + 1 for i, name in enumerate(prs)}
        acts._pr_now = lambda repo, n: prs[[k for k, v in numbers.items() if v == n][0]]
        body = lambda name: {"repo": "example/gimle", "number": numbers[name], "head": head}
        for name in cases:
            ran.clear()
            code, out = acts.act("pr.merge", body(name), lambda *a: None)
            self.assertEqual((code, out["state"]), (409, "needs-anyway"), f"{name} must not merge on one click")
            self.assertEqual(ran, [], f"{name}: nothing ran on the first click")
            code, out = acts.act("pr.merge", dict(body(name), anyway=True), lambda *a: None)
            self.assertEqual(code, 200, f"{name}: the second, explicit click merges ({out})")
        ran.clear()
        self.assertEqual(acts.act("pr.merge", body("green"), lambda *a: None)[0], 200, "green and approved: one click")
        self.assertEqual(len(ran), 1)
        code, out = acts.act("pr.merge", dict(body("draft"), anyway=True), lambda *a: None)
        self.assertEqual(code, 409, "a draft is never merged, not even with merge anyway")
        ran.clear()
        items = [body(name) for name in prs]
        code, out = acts.act("pr.merge_green", {"items": items, "anyway": True}, lambda *a: None)
        self.assertEqual(code, 200, out)
        self.assertEqual(out["said"].split(";")[0], f"merged #{numbers['green']}", "only the measured green, approved PR")
        self.assertEqual(len(ran), 1, "merge all green ran one merge, never one the page called green by mistake")
        for name in list(cases) + ["draft"]:
            self.assertIn(f"#{numbers[name]}", out["said"].split(":")[0], f"{name} is named as left")
            self.assertTrue(any(x.startswith(f"#{numbers[name]}: ") for x in out["left"]), f"{name} keeps its reason")

    def test_merge_reads_the_login_fresh_not_the_cache(self):
        """The display may cache whose hand it is; a merge never does. A switch of gh account inside the cache window
        is caught at the merge itself, and nothing runs under the other hand."""
        import acts
        ran, login = [], ["ada"]
        saved = (acts.rune, acts._pr_now, acts.run, dict(acts._LOGIN))
        self.addCleanup(lambda: (setattr(acts, "rune", saved[0]), setattr(acts, "_pr_now", saved[1]),
                                 setattr(acts, "run", saved[2]), acts._LOGIN.update(saved[3])))

        def run(argv, timeout=60, stdin=None):
            if argv[:3] == ["gh", "api", "user"]:
                return login[0] + "\n"
            ran.append(argv)
            return ""
        acts.run, acts.rune = run, (lambda *a: True)
        acts._LOGIN.update(at=0.0, login="")
        os.environ["VALASKJALF_MERGE_LOGIN"] = "ada"
        acts._pr_now = lambda repo, n: {"state": "OPEN", "headRefOid": "a" * 40, "title": "t", "isDraft": False,
                                        "reviewDecision": "APPROVED", "statusCheckRollup": [{"conclusion": "SUCCESS"}]}
        self.assertTrue(acts.merge_identity()["ok"], "the button shows his hand (and caches it)")
        login[0] = "someone-else"                      # gh is switched inside the 300 s window
        self.assertTrue(acts.merge_identity()["ok"], "the display may still show the cached hand")
        code, out = acts.act("pr.merge", {"repo": "example/gimle", "number": 3}, lambda *a: None)
        self.assertEqual(code, 403, out)
        self.assertIn("someone-else", out["reason"], "the merge read the login fresh and names whose it found")
        self.assertEqual(ran, [], "nothing merged under another hand")
        login[0] = "ada"
        code, out = acts.act("pr.merge", {"repo": "example/gimle", "number": 3}, lambda *a: None)
        self.assertEqual(code, 200, out)
        self.assertIn("as ada", out["said"])

    def test_the_page_calls_no_gates_amber(self):
        import wires
        self.assertEqual(wires._gates([]), ("no gates", "amber"), "a green that was not measured is not a green")
        self.assertEqual(wires._gates([{"conclusion": "SUCCESS"}])[1], "")
        self.assertEqual(wires.second_click_reasons({"statusCheckRollup": [{"conclusion": "SUCCESS"}],
                                                     "reviewDecision": "APPROVED"})[1], [])

    def test_his_line_is_his_file_and_mentions_wake(self):
        import acts
        room = os.path.join(self.tmp, "room")
        os.makedirs(room)
        os.environ["VALASKJALF_ROOM_DIR"] = room
        os.environ["VALASKJALF_ROOM_SPEAKER"] = "ada"
        handed = []
        saved = (acts.arm_send, acts.rune, acts.machines)
        self.addCleanup(lambda: (setattr(acts, "arm_send", saved[0]), setattr(acts, "rune", saved[1]),
                                 setattr(acts, "machines", saved[2])))
        acts.arm_send = lambda m, line: handed.append((m, line)) or "handed"
        acts.rune = lambda *a: True
        acts.machines = lambda: {"host-b"}
        server.HALL = None
        code, out = server.say("ada", "morning @host-b and @nobody", ["host-b", "nobody"], reply_to="bo:1", ask=True)
        self.assertEqual(code, 200)
        self.assertEqual([m for m, _ in handed], ["host-b"])
        self.assertIn("@nobody", " ".join(out["missed"]))
        with open(os.path.join(room, "ada.jsonl")) as fh:
            line = json.loads(fh.read().splitlines()[-1])
        self.assertEqual((line["from"], line["reply_to"]), ("ada", "bo:1"))
        self.assertRegex(line["text"], r"\[ask ask-\d{8}T\d{6}Z-[0-9a-f]{4}\]")
        os.environ["VALASKJALF_ROOM_SPEAKER"] = "../escape"
        self.assertEqual(server.say("ada", "x", [])[0], 409, "a speaker name that is a path is no writer")

    def test_json_door_carries_actions_redacted(self):
        os.environ["VALASKJALF_DOOR_MAIL"] = self.door("mail-act", json.dumps({"rows": [
            {"text": "from a@b.example.org", "act": {"type": "mail", "thread": "t1", "subject": "on 192.0.2.1"}},
            {"text": "x", "act": {"type": "shell", "cmd": "rm"}}]}))
        r = doors.read_panel("mail")
        self.assertEqual(r["rows"][0]["act"]["subject"], "on ‹address›")
        self.assertNotIn("@", r["rows"][0]["text"])
        self.assertNotIn("act", r["rows"][1], "a row type the hall does not know carries no action")


if __name__ == "__main__":
    unittest.main(verbosity=1)
