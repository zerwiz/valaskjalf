#!/usr/bin/env python3
"""test_overhaul.py — one line per kind per machine with nothing hidden, every row put away or handed on, and the
Report a problem road."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import acts    # noqa: E402
import doors   # noqa: E402
import server  # noqa: E402
import wires   # noqa: E402


class Overhaul(unittest.TestCase):
    def setUp(self):
        self.saved_env = dict(os.environ)
        self.tmp = tempfile.mkdtemp(prefix="valaskjalf-overhaul-")
        for k in [k for k in os.environ if k.startswith("VALASKJALF_")]:
            del os.environ[k]
        os.environ.update(HOME=self.tmp, YMIR_HOME=self.tmp)
        os.makedirs(os.path.join(self.tmp, "hodd", "memory"))
        os.makedirs(os.path.join(self.tmp, "state"))
        open(os.path.join(self.tmp, "state", ".wake-queue"), "w").close()
        self.runes = os.path.join(self.tmp, "hodd", "memory", "runes_audit.md")
        open(self.runes, "w").close()
        saved = {(m, k): getattr(m, k) for m, k in ((acts, "rune"), (acts, "_report"), (doors, "ymir_root"))}
        self.addCleanup(lambda: [setattr(m, k, v) for (m, k), v in saved.items()])
        self.addCleanup(wires._RCACHE.update, {"key": None, "file": None, "offset": 0, "rows": [], "snap": []})

        def rune(kind, message):
            with open(self.runes, "a") as fh:
                fh.write(json.dumps({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                     "actor": "valaskjalf", "event": f"hall.{kind}", "message": message}) + "\n")
            return True
        acts.rune = rune

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved_env)

    def runtime_with_alarm_door(self, groups, low=()):
        root = os.path.join(self.tmp, "rt")
        os.makedirs(os.path.join(root, "bin", "ward"), exist_ok=True)
        with open(os.path.join(root, "bin", "ward", "alarms.py"), "w") as fh:
            fh.write("print(%r)\n" % json.dumps({"groups": groups, "low": list(low)}))
        doors.ymir_root = lambda: root

    @staticmethod
    def group(machine, kind, *texts, level="HIGH"):
        return {"gid": "g", "machine": machine, "kind": kind, "level": level, "members": [
            {"key": wires.alarm_key(t), "text": t, "epoch": time.time() - 60, "actor": "ward"} for t in texts]}

    def test_one_line_per_group_and_every_alarm_inside_one(self):
        idle = self.group("host-a", "idle-burn", "[host-a · ward/HIGH] idle one.service", "[host-a · ward/HIGH] idle two.service")
        other = self.group("host-b", "load", "[host-b · ward/HIGH] load on host-b zerwiz/ymir#7")
        low = self.group("host-a", "idle-burn", "[host-a · ward/HIGH] tiny.service")
        self.runtime_with_alarm_door([idle, other], [low])
        now = wires.read_now()
        self.assertEqual(now["number"], 2, "two lines stand for three alarms")
        self.assertIn("(3 alarms)", now["unit"])
        rows = [r for r in now["rows"] if r["act"]["type"] == "alarm"]
        inside = {k for r in rows for k in r["act"]["keys"]}
        self.assertEqual(inside, {m["key"] for g in (idle, other, low) for m in g["members"]}, "nothing is hidden")
        self.assertIn("×2", rows[0]["text"])
        self.assertEqual(rows[1]["act"]["url"], "https://github.com/zerwiz/ymir/pull/7")
        self.assertEqual([r["tone"] for r in rows], ["amber", "amber", ""], "the low line is listed and quiet")

        code, out = acts.act("alarm.ack", {"keys": rows[0]["act"]["keys"]}, lambda *a: None)
        self.assertEqual(code, 200, out)
        self.assertEqual(wires.read_now()["number"], 1, "one tap puts the whole line away")
        self.assertEqual(acts.act("alarm.unack", out["undo"], lambda *a: None)[0], 200)
        self.assertEqual(wires.read_now()["number"], 2)

    def test_a_reason_names_no_key(self):
        a, b = "aaaaaaaaaaaa", "bbbbbbbbbbbb"
        acts.act("alarm.silence", {"keys": [a], "hours": 24, "why": f"key={b} nonsense"}, lambda *x: None)
        self.assertEqual(set(wires.muted()), {a})
        self.assertEqual(acts.act("alarm.ack", {"keys": [a, "../x"]}, lambda *x: None)[0], 400)

    def test_any_row_can_be_put_away(self):
        board = doors.Board()
        board.good["prs"] = {"number": 2, "unit": "open", "measured": time.time(), "rows": [
            {"text": "#1 red gate", "meta": "m", "tone": "red"}, {"text": "#2 fine", "meta": "m", "tone": ""}]}
        board.last_ok["prs"] = True
        view = board.view("prs")
        ref = view["rows"][0]["ref"]
        acts.act("alarm.silence", {"keys": [ref], "hours": 24, "why": "waiting on CI"}, lambda *x: None)
        view = board.view("prs")
        self.assertEqual([r["text"] for r in view["rows"]], ["#2 fine"])
        self.assertEqual(view["number"], 1)
        self.assertIn("1 put away by you", view["unit"])

    def test_stale_claims_are_one_line_a_seat_with_every_key(self):
        rows = [{"text": f"task:{i} — coder on host-a", "act": {"seat": "host-a"}} for i in range(3)]
        out = wires.leftover_rows(rows)
        self.assertEqual(len(out), 1)
        self.assertEqual(len(out[0]["act"]["members"]), 3)

    def test_mend_files_marks_and_puts_away(self):
        said = []
        acts._report = lambda page, text, machine="": said.append((page, text, machine)) or "filed P-0009 — the arm holder is woken"
        code, out = acts.act("alarm.mend", {"subject": "Alarms: host-a load", "keys": ["cccccccccccc"], "machine": "host-a"},
                             lambda *x: None)
        self.assertEqual(code, 200, out)
        self.assertEqual(said[0][2], "host-a")
        self.assertIn("P-0009", out["said"])
        self.assertIn("cccccccccccc", wires.muted())

    def test_report_a_problem_reaches_the_register_door_and_the_arm(self):
        """POST /api/report runs bin/records/report-problem.sh with fixed arguments; its answer is said."""
        root = os.path.join(self.tmp, "rt")
        os.makedirs(os.path.join(root, "bin", "records"))
        got = os.path.join(self.tmp, "argv")
        with open(os.path.join(root, "bin", "records", "report-problem.sh"), "w") as fh:
            fh.write(f'printf "%s\\n" "$@" > {got}\necho "filed P-0042"\necho "arm woken on this machine"\n')
        doors.ymir_root = lambda: root
        os.environ["VALASKJALF_OPERATOR"] = "ada"
        old, server.HALL = server.HALL, server.Hall(doors.Board(), start=False)
        srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close(), setattr(server, "HALL", old)))
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/report"

        def post(body, headers):
            req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as exc:
                return exc.code, {}
        me = {"Remote-User": "ada", "X-Valaskjalf": "1"}
        code, out = post({"page": "Valaskjálf #glance", "text": "the row does nothing"}, me)
        self.assertEqual(code, 200)
        self.assertIn("filed P-0042", out["said"])
        self.assertIn("the arm holder is woken", out["said"])
        argv = open(got).read().splitlines()
        self.assertEqual(argv[:4], ["--page", "Valaskjálf #glance", "--text", "the row does nothing"])
        self.assertEqual(post({"page": "p", "text": "x"}, {"Remote-User": "stranger", "X-Valaskjalf": "1"})[0], 403)
        self.assertEqual(post({"page": "p", "text": "x"}, {"Remote-User": "ada"})[0], 403, "a cross-site form is refused")


if __name__ == "__main__":
    unittest.main(verbosity=1)
