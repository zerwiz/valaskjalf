#!/usr/bin/env python3
"""fixture_hall.py — a whole hall of invented names, for screenshots that may be published.

    python3 tests/fixture_hall.py <dir>                 # writes <dir>, prints the env lines to raise the hall on it
    python3 tests/fixture_hall.py <dir> --serve <port>  # writes <dir> and serves the hall on it (loopback)

The real hall carries machine names, people, mail subjects and the council's lines; a screenshot of it must never
reach a public pull request. This writes a fixture home (a room, a wake queue) and one JSON door per panel, all with
invented names (Ada, Bo, host-a …), served through the hall's own seam (`VALASKJALF_DOOR_<ID>`), so every panel is
live and every row carries its actions. HOME is pointed at the fixture, so no default path reaches a real home or a
real runtime: an action clicked here is refused by name, never carried out.
"""
from __future__ import annotations

import json
import os
import sys
import time

NOW = time.time()


def iso(ago: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - ago))


def main(out: str, port: str = "") -> int:
    home = os.path.join(out, "home")
    room = os.path.join(home, "hodd", "rooms", "the-fleet")
    doors_dir = os.path.join(out, "doors")
    for d in (room, os.path.join(home, "state"), doors_dir):
        os.makedirs(d, exist_ok=True)
    lines = {
        "ada": [(3600, "Morning all. What landed overnight? @bo @cy"),
                (600, "may I merge #41 once its gates are green?  [ask ask-20260101T090000Z-ab12]")],
        "bo": [(3400, "Bo here, from host-b: the board sync ran clean; two cards moved to Done."),
               (500, "answers ask-20260101T090000Z-ab12 (asked by ada): yes, the gates are green and it is approved.")],
        "cy": [(3300, "Cy on host-c: the release build is 2 behind main, flipping after the call."),
               (450, "answers ask-20260101T090000Z-ab12 (asked by ada): no, wait for the heart to judge it first.")],
    }
    for who, rows in lines.items():
        with open(os.path.join(room, who + ".jsonl"), "w", encoding="utf-8") as fh:
            for ago, text in rows:
                fh.write(json.dumps({"ts": iso(ago), "from": who, "text": text, "machine": f"host-{who[0]}",
                                     "harness": "pi"}) + "\n")
    with open(os.path.join(home, "state", ".wake-queue"), "w", encoding="utf-8") as fh:
        fh.write(f"{iso(300)} notify calendar HIGH in 10 min: the weekly call\n")

    def seat(m, s, st, why, tone=""):
        return {"text": f"{m} — {s}", "meta": f"{st} · {why}", "tone": tone, "state": st,
                "act": {"type": "seat", "machine": m, "seat": s, "pane": "w1:p1" if st != "silent" else "", "state": st}}

    def errand(i, m, st, why, tone="", asks=False):
        return {"text": f"{i} — {'done, not pushed' if st == 'finished' else st}", "meta": f"{m} · pi · {why}",
                "tone": tone, "state": st, "act": {"type": "errand", "id": i, "machine": m, "state": st, "asks": asks}}

    def alarm(text, meta, tone, key):
        return {"text": text, "meta": meta, "tone": tone, "act": {"type": "alarm", "key": key, "actor": "garmr"}}

    def pr(n, title, gates, gate_tone, review, tone, head):
        return {"text": f"#{n} {title}", "meta": f"gimle · {gates} · {review} · {n % 7 + 1} h ago", "tone": tone,
                "act": {"type": "pr", "repo": "example/gimle", "number": n, "url": f"https://github.com/example/gimle/pull/{n}",
                        "title": title, "head": head * 40, "gates": gates, "gate_tone": gate_tone, "review": review,
                        "draft": False, "mergeable": "mergeable",
                        "why": ([] if gate_tone == "" and review == "approved" else
                                ([f"gates: {gates}"] if gate_tone else []) + ([] if review == "approved" else [f"not approved (review: {review})"]))}}

    panels = {
        "fleet": {"number": 2, "unit": "arm holders at the helm · 1 working · 1 idle · 1 silent",
                  "counts": {"working": 1, "idle": 1, "silent": 1},
                  "rows": [seat("host-c", "Cy", "silent", "its road did not open; last answer 12 min ago", "amber"),
                           seat("host-a", "Ada", "working", "the session is in a turn"),
                           seat("host-b", "Bo", "idle", "the session is open and not in a turn")]},
        "now": {"number": 2, "unit": "loud alarms unacknowledged · 1 wake waiting",
                "rows": [alarm("[garmr/CRITICAL] a new listener on a hall port", "CRITICAL · garmr · 4 min ago", "bronze", "a1b2c3d4e5f6"),
                         alarm("[cron/HIGH] job failed (rc=1): the nightly backup", "HIGH · cron · 2 h ago", "amber", "0f1e2d3c4b5a"),
                         {"text": "notify calendar HIGH in 10 min: the weekly call", "meta": "5 min ago", "tone": "",
                          "act": {"type": "wake", "key": "aaaabbbbcccc"}}]},
        "workers": {"number": 3, "unit": "errands not finished · 2 working · 1 asked-to-stop",
                    "rows": [errand("board-sync", "host-a", "asked-to-stop", "asked to stop at 08:12 UTC, still working", "bronze"),
                             errand("docs-sweep", "host-b", "finished", "done: committed on eindri/docs-sweep (not pushed)", "bronze"),
                             errand("release-notes", "host-a", "working", "needs-decision: which version?", "bronze", True),
                             errand("mail-lanes", "host-b", "working", "the session is in a turn")]},
        "mail": {"number": 2, "unit": "need you · 5 waiting on them · 3 answered",
                 "rows": [{"text": "Ada Byron — The engine's next run", "meta": "needs you · 2 msg · last 1 d ago · unread",
                           "tone": "bronze", "act": {"type": "mail", "thread": "fixture0001", "lane": "needs-you", "subject": "The engine's next run"}},
                          {"text": "Bo Example — Invoice for November", "meta": "needs you · 1 msg · last 3 d ago",
                           "tone": "bronze", "act": {"type": "mail", "thread": "fixture0002", "lane": "needs-you", "subject": "Invoice for November"}},
                          {"text": "Cy Example — Re: the hall's first light", "meta": "waiting on them · 4 msg · last 2 d ago",
                           "tone": "", "act": {"type": "mail", "thread": "fixture0003", "lane": "waiting-on-them", "subject": "Re: the hall's first light"}}]},
        "prs": {"number": 3, "unit": "open pull requests in 1 repo",
                "rows": [pr(42, "board: the sync keeps label colours", "5 pass · 1 fail", "red", "review required", "red", "b"),
                         pr(41, "hall: the stream reconnects on its own", "6 pass", "", "approved", "bronze", "a"),
                         pr(43, "desk: phone layout for the day view", "3 pass · 2 running", "amber", "no review", "amber", "c")]},
        "drift": {"number": 2, "unit": "commits behind origin/main",
                  "rows": [{"text": "this seat's pin 3f2a9c1d0e7b", "meta": "2 behind origin/main", "tone": "amber",
                            "act": {"type": "drift", "machine": "host-a", "behind": 2}},
                           {"text": "host-b pin 8c1d4e2f9a0b", "meta": "0 behind", "tone": "",
                            "act": {"type": "drift", "machine": "host-b", "behind": 0}}]},
        "repeats": {"number": 1, "unit": "alarms ringing 3+ times in 7 days",
                    "rows": [alarm("×41 · [garmr/MEDIUM] esbuild executed from a cache directory", "MEDIUM · first 6 d ago · last 1 h ago", "amber", "123456789abc")]},
        "refusals": {"number": 1, "unit": "refused in 24 h",
                     "rows": [alarm("REFUSED: a push to main without a fix note", "gate-refused · fixes-guard · 3 h ago", "red", "cba987654321")]},
        "unwired": {"number": 1, "unit": "of 5 doors not answering · 1 off by you",
                    "rows": [{"text": "board — listening but unrouted", "meta": "HTTP 404 — the road answers, the route does not", "tone": "amber", "act": {"type": "door", "id": "board"}},
                             {"text": "desk — answering", "meta": "HTTP 302 (behind its door)", "tone": "", "act": {"type": "door", "id": "desk"}},
                             {"text": "docs — answering", "meta": "HTTP 302 (behind its door)", "tone": "", "act": {"type": "door", "id": "docs"}},
                             {"text": "whiteboard — answering", "meta": "HTTP 200", "tone": "", "act": {"type": "door", "id": "whiteboard"}},
                             {"text": "plane — off by you", "meta": "plane switched off at the desk (2026-01-01 09:00); not a fault", "tone": "", "state": "off", "act": {"type": "door", "id": "plane"}}]},
        "crons": {"number": 12, "unit": "cron jobs across the fleet · 2 clocks running",
                  "rows": [{"text": "host-a — the clock is running", "meta": "8 jobs · last ran backup.sh 2 h ago", "tone": "", "act": {"type": "cron", "machine": "host-a"}},
                           {"text": "  backup.sh", "meta": "host-a · ran 2 h ago · said failed", "tone": "red", "act": {"type": "cron", "machine": "host-a", "job": "backup.sh"}},
                           {"text": "host-b — the clock is running", "meta": "4 jobs · last ran mail-scan.sh 10 min ago", "tone": "", "act": {"type": "cron", "machine": "host-b"}}]},
    }
    # a stand-in runtime: the Runes door writes into the fixture's own ledger, and the arm wire only says it was handed
    runtime = os.path.join(out, "runtime")
    for rel, body in ((("records", "runes-append.sh"),
                       f'#!/bin/sh\nprintf \'{{"actor":"%s","event":"%s","message":"%s"}}\\n\' "$1" "$2" "$4" '
                       f'>> "{home}/hodd/memory/runes_audit.md"\n'),
                      (("fleet", "arm-send.sh"), '#!/bin/sh\necho "fixture: handed to $1"\n'),
                      (("records", "report-problem.sh"), '#!/bin/sh\necho "filed P-0001"\necho "arm woken on this machine"\n')):
        path = os.path.join(runtime, "bin", *rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)
        os.chmod(path, 0o755)
    os.makedirs(os.path.join(home, "hodd", "memory"), exist_ok=True)
    os.makedirs(os.path.join(home, "hodd", "data"), exist_ok=True)
    with open(os.path.join(home, "hodd", "data", "fleet.json"), "w", encoding="utf-8") as fh:
        json.dump({"hosts": {"host-a": {}, "host-b": {}, "host-c": {"state": "dark"}}}, fh)
    env = {"HOME": out, "YMIR_HOME": home, "GIMLE_YMIR_ROOT": runtime, "VALASKJALF_ROOM_DIR": room, "VALASKJALF_STATE": os.path.join(out, "cache"),
           "VALASKJALF_OPERATOR": "ada", "VALASKJALF_OPERATOR_NAME": "Ada"}
    for pid, doc in panels.items():
        path = os.path.join(doors_dir, pid + ".json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        env[f"VALASKJALF_DOOR_{pid.upper()}"] = f"cat {path}"
    if port:
        os.environ.update(env)
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import server
        return server.main(["--port", port, "--bind", "127.0.0.1"])
    for k, v in env.items():
        print(f"{k}={v}")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    serve = args[2] if len(args) == 3 and args[1] == "--serve" else ""
    if not (len(args) == 1 or serve):
        print("usage: fixture_hall.py <dir> [--serve <port>]", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(args[0], serve))
