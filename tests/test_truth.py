#!/usr/bin/env python3
"""test_truth.py — the panels that lied (plan 408, part B): the helm, drift, Work, a silent seat, Vexa."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import doors   # noqa: E402
import wires   # noqa: E402


class Truth(unittest.TestCase):
    def setUp(self):
        self.saved_env = dict(os.environ)
        self.tmp = tempfile.mkdtemp(prefix="valaskjalf-truth-")
        for k in [k for k in os.environ if k.startswith(("VALASKJALF_", "VEXA_"))]:
            del os.environ[k]
        os.environ.update(HOME=self.tmp, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                          GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
        saved = (doors.COLLECTOR.result, doors.run_door, doors.ymir_root)
        self.addCleanup(lambda: (setattr(doors.COLLECTOR, "result", saved[0]), setattr(doors, "run_door", saved[1]),
                                 setattr(doors, "ymir_root", saved[2])))

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved_env)

    def git(self, cwd, *args):
        return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, check=True).stdout.strip()

    def test_drift_is_counted_here_against_a_fetched_origin(self):
        origin, checkout = os.path.join(self.tmp, "o.git"), os.path.join(self.tmp, "co")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True)
        subprocess.run(["git", "clone", "-q", origin, checkout], check=True, capture_output=True)
        shas = []
        for n in range(3):
            self.git(checkout, "commit", "-q", "--allow-empty", "-m", str(n))
            shas.append(self.git(checkout, "rev-parse", "--short=12", "HEAD"))
        self.git(checkout, "push", "-q", "origin", "HEAD:main")
        pin = os.path.join(self.tmp, shas[2])
        os.makedirs(pin)
        os.environ.update(VALASKJALF_PIN=pin, VALASKJALF_YMIR_CHECKOUT=checkout)
        doors._FETCH["at"] = 0.0
        seat = lambda name, sha: {"machine": name, "answer": "live", "doc": {"holder": {"pin": sha, "behind": "0"}}}
        doors.COLLECTOR.result = {"seats": [seat("old", shas[0]), seat("odd", "0123456789ab")]}
        rows = {r["text"].split()[0]: r for r in doors.read_drift()["rows"]}
        self.assertIn("2 behind", rows["old"]["meta"], "the seat said 0; the hall counts 2")
        self.assertEqual(rows["odd"]["text"], "odd — not checked")
        self.assertEqual(rows["odd"]["tone"], "amber")

    def test_work_counts_held_claims_not_leftovers(self):
        root = os.path.join(self.tmp, "rt")
        os.makedirs(os.path.join(root, "bin", "agents"))
        open(os.path.join(root, "bin", "agents", "claim.sh"), "w").close()
        doors.ymir_root = lambda: root
        doors.run_door = lambda *a, **k: ('claims[]{key,role,seat,errand,state,heartbeat_age}:\n'
                                          '  "pr:a/b#1","judge","x","e1","stale","300h"\n'
                                          '  "pr:a/b#2","judge","x","e2","held","1m"\n'
                                          '  "pr:a/b#3","coder","y","e3","stale","20h"\n')
        r = wires.read_work()
        self.assertEqual(r["number"], 1)
        self.assertEqual(r["unit"], "claims held now · 2 stale left behind")
        self.assertIn("#2", r["rows"][0]["text"])

    def test_a_silent_seat_names_the_road(self):
        row = doors.holder_row({"machine": "far", "answer": "silent", "reason": "its road did not open (ssh)",
                                "retry": "asked again in 5 min", "doc": None}, time.time())
        for words in ("its road did not open", "asked again in 5 min", "ssh to far", "fleet-status.sh far"):
            self.assertIn(words, row["meta"])

    def test_vexa_is_owed_until_it_runs_here(self):
        board = doors.Board("")
        for url in ("", "https://vexa.another-company.example"):
            os.environ.update(VEXA_URL=url, VEXA_ADMIN_KEY="k")
            board.refresh("vexa")
            v = board.view("vexa")
            self.assertEqual(v["state"], "unconfigured")
            self.assertIn("owed", v["reason"])


if __name__ == "__main__":
    unittest.main()
