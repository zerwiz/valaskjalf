#!/usr/bin/env python3
"""test_switch.py — his switch is the truth (plan 408 B6, plan 404): what he switched off at the desk is *off by
you*, in no alarm colour, and counted nowhere as broken. A real failure still rings."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import wires    # noqa: E402


class Switch(unittest.TestCase):
    def setUp(self):
        self.saved = dict(os.environ)
        self.tmp = tempfile.mkdtemp(prefix="valaskjalf-switch-")
        self.marks = os.path.join(self.tmp, "switched-off")
        os.makedirs(self.marks)
        os.makedirs(os.path.join(self.tmp, "home", "state"))
        os.makedirs(os.path.join(self.tmp, "home", "hodd", "memory"))
        svc = os.path.join(self.tmp, "gimle-svc")
        with open(svc, "w") as fh:        # the desk's door, answering as `gimle-svc off --json` does
            fh.write("#!/bin/sh\necho '{\"ok\": true, \"off\": [{\"name\": \"board\", "
                     "\"url\": \"https://board.example.org\"}]}'\n")
        os.chmod(svc, 0o755)
        os.environ.update(GIMLE_SWITCH_DIR=self.marks, GIMLE_SVC=svc, YMIR_HOME=os.path.join(self.tmp, "home"))
        os.environ.pop("VALASKJALF_DESK_SWITCHES", None)
        self.off("board")
        wires._SWITCH.update(at=0.0, off={})
        wires._RCACHE.update(key=None, file=None, offset=0)
        self.patched = (wires.probe, wires.read_tower, wires.doors.run_door)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)
        wires._SWITCH.update(at=0.0, off={})
        wires.probe, wires.read_tower, wires.doors.run_door = self.patched

    def off(self, name):
        with open(os.path.join(self.marks, name), "w") as fh:
            fh.write("2026-12-04T09:00:00+0200\n")

    def test_the_marks_and_the_desk_name_what_is_off(self):
        off = wires.switched_off()
        self.assertEqual(set(off), {"board"})
        self.assertEqual(off["board"]["host"], "board.example.org")
        self.assertEqual(wires.off_by_him(name="board")["service"], "board")
        self.assertEqual(wires.off_by_him(url="https://board.example.org/x")["service"], "board")
        self.assertIsNone(wires.off_by_him(name="whiteboard"))

    def test_an_alarm_is_matched_by_the_host_it_names_never_a_bare_word(self):
        self.assertIsNotNone(wires.off_by_him(text="[tunnels/HIGH] board.example.org answers 502"))
        self.assertIsNone(wires.off_by_him(text="[garmr/HIGH] the board sync failed"))
        self.assertIsNone(wires.off_by_him(text="[tunnels/HIGH] notboard.example.org answers 502"))

    def test_the_desk_file_of_plan_404_is_read_and_a_later_on_wins(self):
        path = os.path.join(self.tmp, "home", "state", "desk-switches.json")
        with open(path, "w") as fh:
            json.dump([{"service": "board", "state": "on", "by": "op", "at": "now"},
                       {"service": "mautic", "state": "off", "by": "op", "at": "2026-12-10T08:00:00Z",
                        "url": "https://mautic.example.org"}], fh)
        off = wires.switched_off()
        self.assertEqual(set(off), {"mautic"})
        self.assertEqual(off["mautic"]["host"], "mautic.example.org")

    def test_a_door_he_switched_off_is_off_by_you_and_a_real_failure_still_rings(self):
        wires.probe = lambda url, timeout=6: ("absent", "nothing answers")
        wires.read_tower = lambda door, timeout=8: (_ for _ in ()).throw(wires.DoorError("down", "no tower"))
        import doors
        doors.run_door = (lambda real: (lambda argv, timeout, cwd=None: json.dumps(
            {"board": "https://board.example.org", "gate": "https://gate.example.org"})
            if argv[-1] == "--json" and "public-surfaces" in argv[1] else real(argv, timeout, cwd)))(doors.run_door)
        os.environ["GIMLE_YMIR_ROOT"] = self.tmp
        os.makedirs(os.path.join(self.tmp, "bin", "fleet"), exist_ok=True)
        open(os.path.join(self.tmp, "bin", "fleet", "public-surfaces.py"), "w").close()
        got = wires.read_doors()
        board = next(r for r in got["rows"] if r["text"].startswith("board"))
        self.assertEqual(board["text"], "board — off by you")
        self.assertEqual(board["tone"], "")
        self.assertEqual(board["state"], "off")
        self.assertIn("not a fault", board["meta"])
        gate = next(r for r in got["rows"] if r["text"].startswith("gate"))
        self.assertEqual(gate["tone"], "red")                  # a door he left on and that is shut still rings
        self.assertEqual(got["number"], 1)                     # his switch is counted nowhere as broken
        self.assertIn("1 off by you", got["unit"])

    def test_now_shows_his_switch_quietly_and_counts_only_real_alarms(self):
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60))
        with open(os.path.join(self.tmp, "home", "hodd", "memory", "runes_audit.md"), "w") as fh:
            for msg in ("[tunnels/HIGH] board.example.org answers 502", "[garmr/HIGH] a new listener on a port"):
                fh.write(json.dumps({"timestamp": ts, "event": "notify", "actor": "w", "message": msg}) + "\n")
        with open(os.path.join(self.tmp, "home", "state", ".wake-queue"), "w") as fh:
            fh.write("")
        got = wires.read_now()
        self.assertEqual(got["number"], 1)
        quiet = [r for r in got["rows"] if r.get("state") == "off"]
        self.assertEqual(len(quiet), 1)
        self.assertEqual(quiet[0]["tone"], "")
        self.assertIn("off by you", quiet[0]["meta"])
        self.assertIn("1 about what you switched off", got["unit"])

    def test_a_tower_row_about_a_switched_off_service_is_quiet(self):
        doc = {"number": 2, "unit": "down", "rows": [
            {"text": "board — down", "meta": "unit inactive", "tone": "red"},
            {"text": "gate — down", "meta": "unit failed", "tone": "red"}]}
        got = wires.quiet_off(doc)
        self.assertEqual(got["number"], 1)
        self.assertEqual(got["rows"][0]["tone"], "")
        self.assertEqual(got["rows"][1]["tone"], "red")

    def test_with_no_switch_road_nothing_is_off(self):
        os.environ["GIMLE_SWITCH_DIR"] = os.path.join(self.tmp, "absent")
        wires._SWITCH.update(at=0.0, off={})
        self.assertEqual(wires.switched_off(), {})
        self.assertIsNone(wires.off_by_him(name="board"))


class Cloth(unittest.TestCase):
    """The house cloth: the state marks wear tokens only, and the page's script carries no colour or font."""
    STATIC = os.path.join(os.path.dirname(HERE), "static")
    RAW = __import__("re").compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(|font-family:\s*[^v;]")

    def test_the_state_marks_use_tokens_only(self):
        import re
        css = open(os.path.join(self.STATIC, "hall.css"), encoding="utf-8").read()
        rules = re.findall(r"(\.st(?:-[a-z-]+)?(?:,\.st-[a-z-]+)*)\{([^}]*)\}", css)
        self.assertTrue(any(".st-off" in sel for sel, _ in rules), "the off mark has its rule")
        for sel, body in rules:
            self.assertIsNone(self.RAW.search(body), f"{sel} carries a raw colour or font: {body}")

    def test_the_script_carries_no_colour_or_font(self):
        js = open(os.path.join(self.STATIC, "hall.js"), encoding="utf-8").read()
        self.assertIsNone(self.RAW.search(js))


if __name__ == "__main__":
    unittest.main(verbosity=2)
