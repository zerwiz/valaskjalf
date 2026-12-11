#!/usr/bin/env python3
"""test_rest.py — the hall is light: it rests when nobody looks, a status file opens no road, a dead road backs
off, and refreshes run on a fixed pool (plan 408, part D)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import doors    # noqa: E402
import server   # noqa: E402


class Light(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        self.tmp = tempfile.mkdtemp(prefix="valaskjalf-light-")
        os.makedirs(os.path.join(self.tmp, "hodd", "data"))
        with open(os.path.join(self.tmp, "hodd", "data", "fleet.json"), "w") as fh:
            json.dump({"hosts": {"away": {"user": "u", "tailnet": "away.invalid"},
                                 doors.here_name(): {}}}, fh)
        os.environ.update(HOME=self.tmp, YMIR_HOME=self.tmp)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)

    def hall(self):
        hall = server.Hall(doors.Board(""), start=False)
        self.started = []
        hall.pool.submit = lambda fn, *a: self.started.extend(a)
        return hall

    def test_resting_reads_only_the_alarm_panels_every_five_minutes(self):
        hall = self.hall()
        now = time.time()
        self.assertEqual(sorted(hall.tick(now)), sorted(server.RESTING))
        hall.busy.clear()
        self.assertEqual(hall.tick(now + 299), [])
        self.assertEqual(sorted(hall.tick(now + 301)), sorted(server.RESTING))

    def test_a_page_opening_reads_every_panel_at_once(self):
        hall = self.hall()
        now = time.time()
        hall.tick(now)
        hall.busy.clear()
        hall.touch()
        self.assertEqual(sorted(hall.tick(time.time())), sorted(doors.PANELS))

    def collector(self):
        col, asked = doors.Collector(), []

        def ask(name, host, here):
            asked.append(name)
            if name != here:
                raise doors.DoorError("down", "its road did not open (ssh)")
            return {"holder": None, "errands": [], "finished": [], "measured_epoch": time.time(), "road": "local"}
        col._ask = ask
        return col, asked

    def test_a_status_file_never_opens_a_road(self):
        os.environ["VALASKJALF_HERE_SECONDS"] = "0"
        col, asked = self.collector()
        col.read()
        asked.clear()
        col.stale_here()
        col.read()
        self.assertEqual(asked, [doors.here_name()])

    def test_a_dead_road_backs_off_two_five_ten_minutes(self):
        col, asked = self.collector()
        for wait_s in (120, 300, 600, 600):
            col.at = 0
            before = time.time()
            col.read()
            self.assertIn("away", asked)
            self.assertAlmostEqual(col.failed["away"]["until"] - before, wait_s, delta=5)
            asked.clear()
            col.at = 0
            seat = [s for s in col.read()["seats"] if s["machine"] == "away"][0]
            self.assertNotIn("away", asked, "inside the back-off the road is not opened")
            self.assertEqual((seat["answer"], seat["reason"]), ("silent", "its road did not open (ssh)"))
            col.failed["away"]["until"] = 0
            asked.clear()

    def test_refreshes_run_on_four_threads(self):
        os.environ["VALASKJALF_DOOR_NOW"] = "true"
        hall = server.Hall(doors.Board(""), start=False)
        before = threading.active_count()
        for _ in range(40):
            hall.kick("now")
            time.sleep(0.005)
        self.assertLessEqual(threading.active_count() - before, 4)


if __name__ == "__main__":
    unittest.main()
