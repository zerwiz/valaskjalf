#!/usr/bin/env python3
"""test_light.py — the hall reads little: the Rune log from where it stopped, the watcher a folder before its files,
and a budget it must stay within (plan 408, part D, items 5, 6 and 8)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import server   # noqa: E402
import wires    # noqa: E402


def rune(i: int, level: str = "HIGH", event: str = "notify") -> str:
    return json.dumps({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60 + i)),
                       "event": event, "actor": "garmr", "message": f"[garmr/{level}] the door {i} is shut"}) + "\n"


class RuneLog(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        self.home = tempfile.mkdtemp(prefix="valaskjalf-runes-")
        os.makedirs(os.path.join(self.home, "hodd", "memory"))
        self.path = os.path.join(self.home, "hodd", "memory", "runes_audit.md")
        os.environ["YMIR_HOME"] = self.home
        wires._RCACHE.update(key=None, file=None, offset=0, rows=[], sizes=[], bytes=0, snap=[])

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)

    def write(self, text: str, mode: str = "a") -> None:
        with open(self.path, mode, encoding="utf-8") as fh:
            fh.write(text)

    def test_only_the_new_lines_are_read(self):
        self.write("# the Runes\n" + "".join(rune(i) for i in range(5)), "w")
        self.assertEqual(len(wires.runes()), 5)
        before = wires._RCACHE["offset"]
        self.write(rune(5))
        rows = wires.runes()
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[-1]["message"], "[garmr/HIGH] the door 5 is shut")
        self.assertGreater(wires._RCACHE["offset"], before)
        self.assertEqual(rows[-1]["_notify"][0], "HIGH")          # worked out once, at the read

    def test_a_line_being_written_waits_for_its_newline(self):
        self.write(rune(0), "w")
        self.write(rune(1)[:30])
        self.assertEqual(len(wires.runes()), 1)
        self.write(rune(1)[30:])
        self.assertEqual([r["message"] for r in wires.runes()],
                         ["[garmr/HIGH] the door 0 is shut", "[garmr/HIGH] the door 1 is shut"])

    def test_a_replaced_or_shrunk_file_is_read_again(self):
        self.write("".join(rune(i) for i in range(4)), "w")
        self.assertEqual(len(wires.runes()), 4)
        tmp = self.path + ".new"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(rune(9))
        os.replace(tmp, self.path)                                 # a checkout: a new inode, a shorter file
        rows = wires.runes()
        self.assertEqual([r["message"] for r in rows], ["[garmr/HIGH] the door 9 is shut"])

    def test_the_window_stays_bounded(self):
        self.write("".join(rune(i) for i in range(10)), "w")
        size = len(rune(0).encode())
        rows = wires.runes(tail_bytes=size * 4)
        self.assertLessEqual(len(rows), 4)
        self.write("".join(rune(i) for i in range(10, 13)))
        rows = wires.runes(tail_bytes=size * 4)
        self.assertLessEqual(len(rows), 4)
        self.assertTrue(rows[-1]["message"].endswith("12 is shut"))

    def test_the_alarm_panels_read_the_same_as_before(self):
        self.write(rune(1) + rune(2, "LOW") + rune(3, event="gate-refused"), "w")
        now = wires.read_now()
        self.assertEqual(now["number"], 1)
        self.assertEqual(wires.read_refusals()["number"], 1)


class Watcher(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        self.dir = tempfile.mkdtemp(prefix="valaskjalf-watch-")
        os.environ["VALASKJALF_WATCH_SWEEP_SECONDS"] = "60"
        for i in range(3):
            with open(os.path.join(self.dir, f"e{i}.status"), "w") as fh:
                fh.write("working: a\n")
        old = time.time() - 7200
        os.utime(os.path.join(self.dir, "e2.status"), (old, old))          # quiet for two hours

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)

    def test_the_folder_is_not_listed_while_it_stands_still(self):
        w = server.Watch(os.path.join(self.dir, "*.status"))
        now = time.time()
        self.assertFalse(w.moved(now))                    # the first look only learns
        calls = []
        real = server.Watch._mark
        server.Watch._mark = staticmethod(lambda p: calls.append(p) or real(p))
        try:
            self.assertFalse(w.moved(now + 2))
        finally:
            server.Watch._mark = staticmethod(real)
        self.assertNotIn(os.path.join(self.dir, "e2.status"), calls)   # a quiet file is not read between sweeps
        self.assertEqual(len(calls), 3)                                  # the folder and the two hot files

    def test_an_append_in_place_is_seen(self):
        w = server.Watch(os.path.join(self.dir, "*.status"))
        now = time.time()
        w.moved(now)
        with open(os.path.join(self.dir, "e0.status"), "a") as fh:
            fh.write("done: shipped\n")
        self.assertTrue(w.moved(now + 2))
        self.assertFalse(w.moved(now + 4))

    def test_a_new_file_moves_the_folder(self):
        w = server.Watch(os.path.join(self.dir, "*.status"))
        now = time.time()
        w.moved(now)
        time.sleep(0.01)
        with open(os.path.join(self.dir, "e9.status"), "w") as fh:
            fh.write("working: new\n")
        self.assertTrue(w.moved(now + 2))

    def test_a_quiet_file_is_seen_at_the_next_sweep(self):
        w = server.Watch(os.path.join(self.dir, "*.status"))
        now = time.time()
        w.moved(now)
        with open(os.path.join(self.dir, "e2.status"), "a") as fh:
            fh.write("working: woke again\n")
        os.utime(self.dir, ns=(w.folder_mark[0], w.folder_mark[0]))   # an append moves no folder
        self.assertFalse(w.moved(now + 2))
        self.assertTrue(w.moved(now + 61))

    def test_the_watcher_looks_every_two_seconds(self):
        os.environ.pop("VALASKJALF_WATCH_SECONDS", None)
        import inspect
        self.assertIn('"VALASKJALF_WATCH_SECONDS", "2"', inspect.getsource(server.Hall._watch))


class Room(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        self.dir = tempfile.mkdtemp(prefix="valaskjalf-room-")
        os.environ["VALASKJALF_ROOM_DIR"] = self.dir
        self.file = os.path.join(self.dir, "ada.jsonl")
        self.say("morning")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)

    def say(self, text):
        with open(self.file, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "from": "ada",
                                 "text": text}) + "\n")

    def test_the_room_is_read_again_only_when_a_line_lands(self):
        import doors
        calls = []
        real = doors._read_room
        doors._read_room = lambda *a: calls.append(1) or real(*a)
        try:
            first = doors.read_room()
            self.assertIs(doors.read_room(), first)          # nothing moved: the same reading, no file opened
            self.say("a second line")
            again = doors.read_room()
        finally:
            doors._read_room = real
        self.assertEqual(len(calls), 2)
        self.assertEqual([ln["text"] for ln in again["lines"]], ["morning", "a second line"])


class SlowDoor(unittest.TestCase):
    """A door that hangs is asked less often: 2, 4, 8 … times its clock, at most every 10 minutes."""

    def setUp(self):
        import doors
        self.doors = doors
        self.answers = []
        doors.PANELS["slowpoke"] = {"title": "Slow", "every": 60, "depth": "section", "sources": [],
                                    "read": lambda: self.answers.pop(0)()}

    def tearDown(self):
        self.doors.PANELS.pop("slowpoke", None)

    def hang(self):
        raise self.doors.DoorError("down", "claim.sh did not answer within 30s")

    def test_a_hanging_door_backs_off_and_an_answer_resets_it(self):
        board = self.doors.Board("")
        self.answers = [self.hang, self.hang, self.hang, self.hang, self.hang, lambda: {"number": 1, "rows": []}]
        waits = []
        for _ in range(5):
            t = time.time()
            board.refresh("slowpoke")
            waits.append(round(board.fail["slowpoke"]["retry_at"] - t))
        self.assertEqual(waits, [120, 240, 480, 600, 600])
        self.assertIn("asked again in", board.view("slowpoke")["reason"])
        board.refresh("slowpoke")
        self.assertNotIn("slowpoke", board.slow)
        self.assertEqual(board.view("slowpoke")["state"], "live")

    def test_the_hall_waits_out_the_back_off(self):
        board = self.doors.Board("")
        self.answers = [self.hang]
        hall = server.Hall(board, start=False)
        hall._one("slowpoke")
        self.assertGreaterEqual(hall.next_at["slowpoke"], time.time() + 115)

    def test_a_door_that_refuses_does_not_back_off(self):
        board = self.doors.Board("")
        self.answers = [lambda: (_ for _ in ()).throw(self.doors.DoorError("down", "claim.sh exited 1"))]
        board.refresh("slowpoke")
        self.assertIsNone(board.fail["slowpoke"]["retry_at"])


class Budget(unittest.TestCase):
    """Plan 408 D8: under 150 MB and 2 % of a core at rest. The full ten minutes: `python3 tests/budget.py`.
    Here a short run on an empty home, set by VALASKJALF_BUDGET_MINUTES (default 1)."""

    def test_the_hall_at_rest_stays_within_its_budget(self):
        home = tempfile.mkdtemp(prefix="valaskjalf-budget-home-")
        minutes = os.environ.get("VALASKJALF_BUDGET_MINUTES", "1")
        proc = subprocess.run([sys.executable, os.path.join(HERE, "budget.py"), "--minutes", minutes,
                               "--settle", "20", "--home", home], capture_output=True, text=True, timeout=900)
        got = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(got.get("ok"), got)
        self.assertEqual(proc.returncode, 0, got)
        self.assertLess(got["peak_mb"], 150)
        self.assertLess(got["cpu_pct"], 2.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
