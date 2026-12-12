#!/usr/bin/env python3
"""test_room_chat.py — the council works end to end: his line wakes a seat, the seat's answer reaches the room.

A real bare origin, the hall's clone of the home (with its own uncommitted Rune log, the thing that blocked every
pull), and a second seat's clone that answers and pushes. Invented names; nothing leaves the temporary directory.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import acts        # noqa: E402
import doors       # noqa: E402
import room_sync   # noqa: E402
import server      # noqa: E402

ROOM = "hodd/rooms/the-fleet"
RUNES = "hodd/memory/runes_audit.md"
ASK = "ask-20260101T100000Z-abcd"


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, check=True).stdout


def append(repo, path, line):
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def commit(repo, *paths):
    git(repo, "add", *paths)
    git(repo, "commit", "-qm", "x")


class Council(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        self.tmp = tempfile.mkdtemp(prefix="valaskjalf-chat-")
        os.environ.update(HOME=self.tmp, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                          GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1")
        origin = os.path.join(self.tmp, "origin.git")
        self.heart, self.seat = os.path.join(self.tmp, "heart"), os.path.join(self.tmp, "seat")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True)
        subprocess.run(["git", "clone", "-q", origin, self.heart], check=True, capture_output=True)
        append(self.heart, ".gitattributes", f"{RUNES} merge=union")
        append(self.heart, RUNES, "rune 1")
        append(self.heart, "names.yaml", "a: 1")
        append(self.heart, f"{ROOM}/ada.jsonl",
               json.dumps({"ts": "2026-01-01T10:00:00Z", "from": "ada", "text": f"@bo hi  [ask {ASK}]"}))
        commit(self.heart, ".gitattributes", RUNES, "names.yaml", ROOM)
        git(self.heart, "push", "-q", "origin", "HEAD:main")
        subprocess.run(["git", "clone", "-q", origin, self.seat], check=True, capture_output=True)
        # the seat answers and pushes; its Rune log moved too
        append(self.seat, f"{ROOM}/bo.jsonl",
               json.dumps({"ts": "2026-01-01T10:01:00Z", "from": "bo", "text": f"answers {ASK}: here I am"}))
        append(self.seat, RUNES, "rune from the seat")
        commit(self.seat, ROOM, RUNES)
        git(self.seat, "push", "-q", "origin", "HEAD:main")
        # the hall's own machine has written a Rune nobody committed
        append(self.heart, RUNES, "rune from the hall")
        os.environ["YMIR_HOME"] = self.heart
        os.environ.pop("VALASKJALF_ROOM_DIR", None)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)

    def runes(self):
        with open(os.path.join(self.heart, RUNES)) as fh:
            return fh.read().splitlines()

    def test_the_answer_shows_before_the_tree_can_merge(self):
        append(self.heart, "names.yaml", "b: 2")                     # a file that is not append-only …
        append(self.seat, "names.yaml", "c: 3")                      # … changed on both sides
        commit(self.seat, "names.yaml")
        git(self.seat, "push", "-q", "origin", "HEAD:main")
        git(self.heart, "fetch", "-q", "origin")
        room = doors.read_room()
        self.assertEqual(room["open_asks"], 0)
        self.assertEqual(room["asks"][0]["answers"][0]["from"], "bo")
        self.assertFalse(os.path.exists(os.path.join(self.heart, ROOM, "bo.jsonl")), "reading changes nothing")

    def test_pull_heals_the_rune_log_and_keeps_both_sides(self):
        git(self.heart, "fetch", "-q", "origin")
        merged, healed, blockers = room_sync.bring_current(self.heart)
        self.assertEqual((merged, healed, blockers), (True, [RUNES], []))
        self.assertEqual(sorted(self.runes()), ["rune 1", "rune from the hall", "rune from the seat"])
        self.assertTrue(os.path.exists(os.path.join(self.heart, ROOM, "bo.jsonl")))
        self.assertEqual(len(doors.read_room()["lines"]), 2, "a line on both sides is shown once")

    def test_a_file_that_is_not_append_only_leaves_the_tree_alone(self):
        append(self.heart, "names.yaml", "b: 2")
        append(self.seat, "names.yaml", "c: 3")
        commit(self.seat, "names.yaml")
        git(self.seat, "push", "-q", "origin", "HEAD:main")
        git(self.heart, "fetch", "-q", "origin")
        merged, healed, blockers = room_sync.bring_current(self.heart)
        self.assertEqual((merged, healed, blockers), (False, [], ["names.yaml"]))
        self.assertEqual(self.runes(), ["rune 1", "rune from the hall"])


class Say(unittest.TestCase):
    def setUp(self):
        self.saved_env = dict(os.environ)
        self.tmp = tempfile.mkdtemp(prefix="valaskjalf-say-")
        os.environ.update(HOME=self.tmp, YMIR_HOME=self.tmp, VALASKJALF_ROOM_DIR=self.tmp,
                          VALASKJALF_ROOM_SPEAKER="ada", VALASKJALF_STATE=self.tmp)
        os.environ.pop("VALASKJALF_ROOM_SYNC", None)
        saved = (acts.arm_send, acts.rune, acts.machines, acts.here, acts.run, acts.door)
        self.addCleanup(lambda: [setattr(acts, n, v) for n, v in
                                 zip(("arm_send", "rune", "machines", "here", "run", "door"), saved)])
        acts.rune = lambda *a, **k: True
        acts.machines = lambda: {"hearth"}
        acts.here = lambda: "hearth"
        server.HALL = None

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved_env)

    def test_a_line_with_no_name_reaches_this_seats_helm(self):
        handed = []
        acts.arm_send = lambda m, line: handed.append((m, line)) or "handed"
        code, out = server.say("ada", "Hi", [])
        self.assertEqual(code, 200)
        self.assertEqual([m for m, _ in handed], ["hearth"])
        self.assertIn("this seat's helm", out["said"])
        self.assertIn("ANSWER IN THE ROOM", handed[0][1])
        self.assertRegex(handed[0][1], r'"text":"answers ask-\d{8}T\d{6}Z-[0-9a-f]{4}: ')
        self.assertLess(len(acts.signed(handed[0][1] + "x" * 0)), 1800, "the how-to-answer is not cut off")

    def test_a_queued_line_nobody_will_see_is_not_called_a_wake(self):
        acts.door = lambda *p: "arm-send.sh"
        acts.run = lambda *a, **k: '"tell","yes","rodd-1","…","no","no wake road for harness \'unknown\'"'
        code, out = server.say("ada", "@hearth hi", ["hearth"])
        self.assertEqual((out["woke"], out["queued"]), ([], ["@hearth"]))
        self.assertIn("no wake road", out["said"])


if __name__ == "__main__":
    unittest.main()
