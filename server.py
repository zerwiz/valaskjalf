#!/usr/bin/env python3
"""server.py — Valaskjálf, the fleet's command hall, behind Gimlé's gate.

    server.py --port 8495 [--bind 127.0.0.1]

What it is: one small loopback server (Python standard library only) that serves the hall's page and
four JSON doors. It trusts the identity the gate has already established, passed by the proxy as
`Remote-User`, and it lets in **one identity only**: the operator named by `VALASKJALF_OPERATOR`
(else `GIMLE_OPERATOR`). With neither set it lets in nobody and says which value it lacks.

    GET  /health               ok (no identity needed; it says nothing)
    GET  /                     the page (the rail · the glance · the room)
    GET  /api/glance           every panel in one of four states, and the morning sentence
    GET  /api/panel/<id>       one panel with every row (the side sheet)
    GET  /api/room             the council's lines, and its asks grouped with their answers
    GET  /api/stream           Server-Sent Events: a panel the moment its source changes (?topics=glance,room)
    GET  /api/merge-identity   whose hand a merge would be, shown on the button before he clicks
    POST /api/room/say         his line: to VALASKJALF_ROOM_DOOR, else written to his own room file
                               (VALASKJALF_ROOM_SPEAKER), each @mention handed to that seat's arm holder
    POST /api/report           {page, text}: a problem filed in the register, and the arm holder woken
    POST /api/act              one click: {kind, …} through an existing door, one Rune each (acts.py)

REAL TIME. The page holds one EventSource. While a page is open, a watcher looks at the home's records every 2 s
(the wake queue, the Runes, the status shelf, the room, the mail store, the fleet registry; a folder's own change
time first, its files only when they may have moved, see Watch) and re-reads exactly
the panels built from what changed; every other door is re-read on its own short clock. A panel whose content
changed is pushed whole (`event: panel`); one that only re-measured sends its new time (`event: measured`).
A comment line every 15 s keeps proxies from closing the stream. No framework, no dependency: the stdlib server
writes `text/event-stream` unbuffered, with `X-Accel-Buffering: no`, and the page falls back to polling only
while the stream is shut.

Reading is a glance; every write is his click. A click goes to `POST /api/act` (acts.py): one existing door with fixed
arguments, never a shell string, and one Rune for every act that hands, changes or merges something. His line in the
council goes to a declared door the same way. THE MERGE (his law, 2026-11-21, "Everything merges!"): a merge runs
`gh pr merge --match-head-commit <the sha he saw>` under HIS login only, read fresh for every merge, and refused under
any other identity. A PR whose gates are measured green and whose review is approved merges on one click; a red,
pending or unmeasured gate, a missing approval or a conflict needs a second, explicit "merge anyway"; a draft is never
merged; "merge all green" re-checks every PR on the server. Nothing here sends mail, deletes or fixes.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import ipaddress
import json
import mimetypes
import os
import queue
import re
import secrets
import shlex
import unicodedata
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acts   # noqa: E402
import doors  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
MAX_LINE = 2000
# A click runs through a door that may take minutes (a merge, a line to every seat), and a proxy in front of the hall
# cuts a request that stays silent too long: a Cloudflare tunnel answers 524 after about 125 s. So a click is answered
# within ACT_WAIT seconds; one still running then answers 202 with a job, which the page asks for at /api/job.
ACT_WAIT = float(os.environ.get("VALASKJALF_ACT_WAIT_SECONDS", "45") or 45)
JOB_KEEP = 3600.0
_JOBS: dict = {}
_JOBS_LOCK = threading.Lock()


def answer_in_time(work) -> tuple[int, dict]:
    """Run `work()` (which answers `(code, body)`); its answer if it comes within ACT_WAIT, else 202 and a job."""
    box: dict = {}
    done = threading.Event()

    def go() -> None:
        try:
            box["r"] = work()
        except Exception as exc:  # noqa: BLE001 — a bug in a click is a named refusal, never a dead request
            box["r"] = (500, {"state": "down", "reason": f"the action failed ({exc.__class__.__name__})"})
        done.set()

    threading.Thread(target=go, daemon=True, name="valaskjalf-click").start()
    if done.wait(ACT_WAIT):
        return box["r"]
    jid = secrets.token_hex(8)
    now = time.time()
    with _JOBS_LOCK:
        for k in [k for k, j in _JOBS.items() if now - j["at"] > JOB_KEEP]:
            _JOBS.pop(k, None)
        _JOBS[jid] = {"box": box, "done": done, "at": now}
    return 202, {"state": "running", "job": jid, "said": "still working — the answer comes when it is done"}


def job_answer(jid: str) -> tuple[int, dict]:
    with _JOBS_LOCK:
        j = _JOBS.get(jid)
    if j is None:
        return 404, {"state": "gone", "reason": "no such job (the hall may have restarted); look at the panel"}
    if not j["done"].is_set():
        return 202, {"state": "running", "job": jid}
    return j["box"]["r"]


def operator() -> str:
    return (os.environ.get("VALASKJALF_OPERATOR", "") or os.environ.get("GIMLE_OPERATOR", "")).strip()


def operator_name() -> str:
    """The name the morning sentence uses; read from config, never written in this repository."""
    return os.environ.get("VALASKJALF_OPERATOR_NAME", "").strip() or operator()


def state_dir() -> str:
    return os.environ.get("VALASKJALF_STATE", "").strip() or os.path.join(os.path.expanduser("~"), ".local", "state", "valaskjalf")


class Hub:
    """Every open stream's queue. publish() never blocks: a stream too slow to keep up loses its oldest event and
    gets a fresh `glance` on its next read, never a stale page."""

    def __init__(self):
        self.lock = threading.Lock()
        self.subs: list[queue.Queue] = []

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=200)
        with self.lock:
            self.subs.append(q)
        return q

    def drop(self, q) -> None:
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)

    def publish(self, event: str, data: dict) -> None:
        with self.lock:
            subs = list(self.subs)
        for q in subs:
            try:
                q.put_nowait((event, data))
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(("resync", {}))
                except (queue.Empty, queue.Full):
                    pass


# With no page open, only the panels that feed the alarms and the morning sentence are read, and rarely.
RESTING = ("fleet", "now", "workers", "mail", "prs")


def rest_every() -> float:
    return float(os.environ.get("VALASKJALF_REST_SECONDS", "300"))


def watch_targets() -> dict:
    """source name → the files whose change re-reads the panels built from it."""
    home = doors.ymir_home()
    out: dict = {"room": os.path.join(doors.room_dir(), "*.jsonl")} if doors.room_dir() else {}
    if home:
        out.update({
            "room-upstream": os.path.join(home, ".git", "refs", "remotes", "origin", "main"),
            "wakes": os.path.join(home, "state", ".wake-queue"),
            "runes": os.path.join(home, "hodd", "memory", "runes_audit.md"),
            "status": os.path.join(home, "state", "*.status"),
            "mail": os.path.join(home, "hodd", "memory", "mail", "*.jsonl"),
            "fleet": os.path.join(home, "hodd", "data", "fleet.json"),
        })
    return out


class Watch:
    """Has a source moved since the last look? Cheap enough to ask every 2 s for an empty room.

    A single file is one stat. A folder of many (`state/*.status`: 150 live among 2,000 entries) is not listed on
    every look: its own change time is read first, and it is listed again only when it moved (a file came or went)
    or every `VALASKJALF_WATCH_SWEEP_SECONDS` (60). Between sweeps only the files touched in the last
    `VALASKJALF_WATCH_HOT_SECONDS` (3600) are read, because an append in place does not move the folder. A file
    quiet for longer is still seen, at the next sweep. Measured on a busy seat: listing and reading every status
    file took 7 ms a look; this takes well under one."""

    def __init__(self, pattern: str):
        self.pattern = pattern
        self.many = any(c in pattern for c in "*?[")
        self.folder = os.path.dirname(pattern)
        self.marks: dict[str, tuple] = {}
        self.folder_mark = None
        self.swept = 0.0
        self.hot: list[str] = []

    @staticmethod
    def _mark(path: str):
        try:
            st = os.stat(path)
            return st.st_mtime_ns, st.st_size
        except OSError:
            return None

    def moved(self, now: float | None = None) -> bool:
        """True when anything under the pattern changed since the last call (the first call only learns)."""
        now = time.time() if now is None else now
        first = not self.swept
        if not self.many:
            mark = self._mark(self.pattern)
            changed = mark != self.marks.get(self.pattern)
            self.marks[self.pattern] = mark
            self.swept = self.swept or now
            return changed and not first
        import glob as _glob
        folder = self._mark(self.folder)
        sweep_every = float(os.environ.get("VALASKJALF_WATCH_SWEEP_SECONDS", "60"))
        if first or folder != self.folder_mark or now - self.swept >= sweep_every:
            self.folder_mark, self.swept = folder, now
            marks = {p: m for p in _glob.glob(self.pattern) if (m := self._mark(p)) is not None}
            changed = marks != self.marks
            self.marks = marks
            hot_after = (now - float(os.environ.get("VALASKJALF_WATCH_HOT_SECONDS", "3600"))) * 1e9
            self.hot = [p for p, m in marks.items() if m[0] >= hot_after]
            return changed and not first
        changed = False
        for p in self.hot:
            mark = self._mark(p)
            if mark != self.marks.get(p):
                changed = True
                if mark is None:
                    self.marks.pop(p, None)
                else:
                    self.marks[p] = mark
        return changed


def fetch_if_awaiting_an_answer(window: float = 3600) -> bool:
    """His ask from the last hour has no answer yet: fetch the home now rather than wait for the room's timer."""
    home, speaker = doors.ymir_home(), os.environ.get("VALASKJALF_ROOM_SPEAKER", "").strip()
    if not home or not speaker:
        return False
    try:
        room = doors.read_room()
    except doors.DoorError:
        return False
    answered = {ln["answers"] for ln in room["lines"] if ln["answers"]}
    since = _dt.datetime.fromtimestamp(time.time() - window, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not any(ln["from"] == speaker and ln["ask_id"] and ln["ask_id"] not in answered and ln["ts"] >= since
               for ln in room["lines"]):
        return False
    try:
        subprocess.run(["git", "-C", home, "fetch", "-q", "origin", "main"], capture_output=True, timeout=30,
                       stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return True


class Hall:
    """The board of panels, the background refresher, the source watcher and the event hub."""

    def __init__(self, board: doors.Board, start: bool = True):
        self.board = board
        self.hub = Hub()
        self.next_at = {pid: 0.0 for pid in doors.PANELS}
        self.busy: set[str] = set()
        self.again: set[str] = set()
        self.lock = threading.Lock()
        self.watches: dict[str, Watch] = {}
        self.room_version = 0
        self.seen = 0.0                  # when a page last asked for anything
        self.fetched = 0.0
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="valaskjalf-panel")
        board.listeners.append(self._changed)
        if start:
            threading.Thread(target=self._loop, daemon=True, name="valaskjalf-refresh").start()
            threading.Thread(target=self._watch, daemon=True, name="valaskjalf-watch").start()

    # ── is anybody looking? ──
    def watched(self) -> bool:
        return bool(self.hub.subs) or time.time() - self.seen < 60

    def touch(self) -> None:
        """A page asked. When it is the first after a rest, every panel is read at once."""
        resting = not self.watched()
        self.seen = time.time()
        if resting:
            doors.COLLECTOR.at = 0.0
            with self.lock:
                self.next_at = {pid: 0.0 for pid in doors.PANELS}

    # ── pushes ──
    def _changed(self, pid: str, changed: bool) -> None:
        view = self.board.view(pid)
        if changed:
            self.hub.publish("panel", view)
            self.hub.publish("sentence", self.sentence())
        else:
            self.hub.publish("measured", {"id": pid, "state": view["state"], "measured_at": view.get("measured_at"),
                                          "road": view.get("road")})

    def kick(self, *pids: str) -> None:
        """Re-read these panels now, out of their clock (a source changed, or he clicked)."""
        for pid in pids:
            if pid not in doors.PANELS:
                continue
            with self.lock:
                if pid in self.busy:
                    self.again.add(pid)
                    continue
                self.busy.add(pid)
                self.next_at[pid] = time.time() + doors.PANELS[pid]["every"]
            self.pool.submit(self._one, pid)

    def _watch(self) -> None:
        every = float(os.environ.get("VALASKJALF_WATCH_SECONDS", "2"))
        while True:
            if not self.watched():        # nobody to tell: the rest clock reads what the alarms need
                self.watches.clear()
                time.sleep(0.5)
                continue
            for name in self.look():
                self.source_changed(name)
            time.sleep(every)

    def look(self, now: float | None = None) -> list[str]:
        """The sources that moved since the last look. A source seen for the first time only learns its marks."""
        moved = []
        for name, pattern in watch_targets().items():
            w = self.watches.get(name)
            if w is None or w.pattern != pattern:
                w = self.watches[name] = Watch(pattern)
            if w.moved(now):
                moved.append(name)
        return moved

    def source_changed(self, name: str) -> None:
        if name in ("room", "room-upstream"):
            self.room_version += 1
            self.hub.publish("room-changed", {"version": self.room_version})
            self.hub.publish("sentence", self.sentence())
            return
        if name == "status":
            doors.COLLECTOR.stale_here()  # workers write status lines all day: re-read this seat, open no road
        if name == "fleet":
            doors.COLLECTOR.at = 0.0
        self.kick(*[pid for pid, meta in doors.PANELS.items() if name in meta.get("sources", [])])

    def _loop(self):
        while True:
            self.tick(time.time())
            time.sleep(1)

    def tick(self, now: float) -> list[str]:
        """Start every panel that is due. With a page open: each on its own clock. Resting: the alarm panels only."""
        watched, started = self.watched(), []
        for pid, meta in doors.PANELS.items():
            if not watched and pid not in RESTING:
                continue
            with self.lock:
                due = now >= self.next_at[pid] and pid not in self.busy
                if due:
                    self.busy.add(pid)
                    self.next_at[pid] = now + (meta["every"] if watched else max(meta["every"], rest_every()))
            if due:
                started.append(pid)
                self.pool.submit(self._one, pid)
        if watched and now - self.fetched >= 20:
            self.fetched = now
            self.pool.submit(fetch_if_awaiting_an_answer)
        return started

    def _one(self, pid):
        try:
            self.board.refresh(pid)
        finally:
            retry = (self.board.fail.get(pid) or {}).get("retry_at")
            with self.lock:
                if retry:                       # a door that hung waits its turn, out of the clock
                    self.next_at[pid] = max(self.next_at.get(pid, 0.0), retry)
                self.busy.discard(pid)
                again = pid in self.again
                self.again.discard(pid)
        if again:
            self.kick(pid)

    def council(self) -> dict:
        try:
            room = doors.read_room()
            return {"state": "live", "count": room["count"], "last": room["lines"][-3:],
                    "open_asks": room["open_asks"], "speakers": room["speakers"]}
        except doors.DoorError as exc:
            return {"state": exc.state, "reason": exc.reason, "count": None, "last": [], "speakers": []}

    def sentence(self) -> dict:
        views = {pid: self.board.view(pid) for pid in doors.PANELS}
        return {"sentence": doors.morning_sentence(views, operator_name(), _dt.datetime.now().hour),
                "council": self.council(), "measured_at": doors.now_iso()}

    def glance(self) -> dict:
        views = {pid: self.board.view(pid) for pid in doors.PANELS}
        hour = _dt.datetime.now().hour
        return {"sentence": doors.morning_sentence(views, operator_name(), hour), "panels": views,
                "council": self.council(), "measured_at": doors.now_iso(), "room_door": room_writer() != "",
                "operator": operator_name()}


HALL: Hall | None = None


SPEAKER = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


# ── wakes that wait: a seat whose arm is briefly not held (a watcher restarting) gets the wake when it returns ──
_PEND_LOCK = threading.Lock()


def _pending_path() -> str:
    return os.path.join(state_dir(), "pending-wakes.jsonl")


def queue_wake(machine: str, line: str, name: str) -> None:
    os.makedirs(state_dir(), exist_ok=True)
    with _PEND_LOCK, open(_pending_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": time.time(), "machine": machine, "line": line, "name": name}) + "\n")


def deliver_pending(max_age: float = 86400.0) -> tuple[int, int]:
    """Hand every waiting wake whose arm is back; keep the rest; drop what is older than a day (said in a Rune)."""
    path = _pending_path()
    with _PEND_LOCK:
        try:
            rows = [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]
        except (OSError, ValueError):
            return 0, 0
        keep, sent = [], 0
        for r in rows:
            if time.time() - r.get("ts", 0) > max_age:
                acts.rune("say", f"a waiting wake to @{r.get('name')} was dropped after a day: no arm came back on {r.get('machine')}")
                continue
            try:
                acts.arm_send(r["machine"], r["line"])
                sent += 1
                acts.rune("say", f"a waiting wake reached @{r.get('name')} on {r['machine']} when its arm returned")
            except acts.Refused:
                keep.append(r)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in keep)
        os.replace(tmp, path)
    return sent, len(keep)


def _pending_loop(every: float = 30.0) -> None:
    while True:
        time.sleep(every)
        try:
            deliver_pending()
        except Exception:  # noqa: BLE001 — the loop must outlive one bad turn
            pass


def room_writer() -> str:
    """Which road his line takes: `door` (VALASKJALF_ROOM_DOOR), `file` (VALASKJALF_ROOM_SPEAKER), or ''."""
    if os.environ.get("VALASKJALF_ROOM_DOOR", "").strip():
        return "door"
    if SPEAKER.match(os.environ.get("VALASKJALF_ROOM_SPEAKER", "").strip()) and doors.room_dir():
        return "file"
    return ""


def fold(name: str) -> str:
    """Þórr, thorr and THORR are one seat: fold case, œ/æ/ð/þ and accents before comparing names."""
    name = str(name).lower().replace("œ", "oe").replace("æ", "ae").replace("ð", "d").replace("þ", "th")
    return "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))


def mention_machines(mentions: list[str]) -> dict:
    """@name → machine, from the fleet panel (seat names and machine names) and the registry."""
    seats: dict = {}
    if HALL:
        for r in HALL.board.view("fleet").get("rows") or []:
            a = r.get("act") or {}
            if a.get("machine"):
                seats[fold(a["machine"])] = a["machine"]
                if a.get("seat"):
                    seats[fold(a["seat"])] = a["machine"]
    # the roster ($YMIR_HOME/hodd/identity/seats.yaml): each seat's primary and machine agent name its machine — @seat-a, @seat-b
    try:
        import yaml  # noqa: PLC0415
        roster = yaml.safe_load(open(os.path.join(doors.ymir_home(), "hodd", "identity", "seats.yaml"), encoding="utf-8")) or {}
        for machine, seat in (roster.get("seats") or {}).items():
            if not isinstance(seat, dict):
                continue
            for nm in (seat.get("primary"), (seat.get("machine_agent") or {}).get("name")):
                if nm:
                    seats.setdefault(fold(nm), machine)
    except Exception:  # noqa: BLE001 — a roster that cannot be read names nobody; the fleet panel still does
        pass
    for m in acts.machines():
        seats.setdefault(fold(m), m)
    return {m: seats.get(fold(m), "") for m in mentions}


def helm_name() -> str:
    """The name this seat's helm answers to, from the roster; the machine's own name when the roster has none."""
    here = acts.here()
    try:
        import yaml  # noqa: PLC0415
        roster = yaml.safe_load(open(os.path.join(doors.ymir_home(), "hodd", "identity", "seats.yaml"), encoding="utf-8")) or {}
        return str((roster.get("seats") or {}).get(here, {}).get("primary") or here)
    except Exception:  # noqa: BLE001
        return here


def wake_body(text: str, ask_id: str) -> str:
    """What the named seat reads. It must say where the answer goes: he is reading the room, not their terminal, and
    the wire appends its own `answer with one command` line, which reaches a wake queue and never the room."""
    head = "you were named in the council ($YMIR_HOME/hodd/rooms/the-fleet)"
    answer = f"answers {ask_id}: <your answer>" if ask_id else "<your answer>"
    how = ("ANSWER IN THE ROOM — he reads Valaskjálf, not your terminal, and a `tell` does not reach it. In your home, "
           "append one line to $YMIR_HOME/hodd/rooms/the-fleet/<your-seat>.jsonl: "
           f'{{"ts":"<now, UTC, ...Z>","from":"<your-seat>","text":"{answer}"}} '
           'then: bash $HOME/ymir-runtime/bin/vault/home-sync.sh ship "room: <your-seat> answers" '
           "hodd/rooms/the-fleet/<your-seat>.jsonl")
    return f"{head}: {text[:600]} — {how}"


_CARRY: dict = {"state": "", "at": ""}


def carry(argv: list[str]) -> None:
    """Take his line to the other seats. A push can take a minute, so it never holds his click."""
    try:
        subprocess.run(argv, capture_output=True, timeout=180, stdin=subprocess.DEVNULL, check=True)
        _CARRY.update(state="carried", at=doors.now_iso())
    except (OSError, subprocess.SubprocessError):
        _CARRY.update(state="failed", at=doors.now_iso())
        acts.rune("say", "his council line was NOT carried to the other seats: VALASKJALF_ROOM_SYNC failed")
    if HALL:
        HALL.source_changed("room")


def room_view() -> dict:
    try:
        return dict(doors.read_room(), state="live", room_door=room_writer() != "", room_road=room_writer(),
                    carry=dict(_CARRY))
    except doors.DoorError as exc:
        return {"state": exc.state, "reason": exc.reason, "lines": [], "asks": [], "speakers": [], "count": None}


def say(person: str, text: str, mentions: list[str], reply_to: str | None = None, ask: bool = False) -> tuple[int, dict]:
    """His line in the council. A declared door wins (VALASKJALF_ROOM_DOOR); else the hall is the one writer of his
    own room file (VALASKJALF_ROOM_SPEAKER) — one writer per file, so nothing collides — and each @mention is handed
    to that seat's arm holder through the arm wire. Without either, the composer keeps the draft and says why."""
    road = room_writer()
    unnamed = road == "file" and not mentions
    if unnamed:
        mentions = [helm_name()]       # a line with no name still reaches someone: this seat's own helm
    if mentions and road == "file":
        ask = True          # a line to a seat carries an ask id, so the holder's RECEIVED comes back as its answer (plan 334 E)
    if ask:
        text = f"{text}  [ask ask-{_dt.datetime.now(_dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(2)}]"
    if not road:
        return 409, {"state": "unconfigured",
                     "reason": "VALASKJALF_ROOM_SPEAKER (his own file in the room) or VALASKJALF_ROOM_DOOR — the "
                               "room has no writer here. Your line is kept here as a draft, not sent."}
    if road == "door":
        argv = shlex.split(os.environ["VALASKJALF_ROOM_DOOR"])
        payload = json.dumps({"from": person, "text": text, "mentions": mentions, "ts": doors.now_iso(),
                              "via": "valaskjalf", "reply_to": reply_to})
        try:
            proc = subprocess.run(argv, input=payload, capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return 502, {"state": "down", "reason": f"the room's door did not answer ({exc.__class__.__name__})"}
        if proc.returncode != 0:
            return 502, {"state": "down", "reason": f"the room's door refused (exit {proc.returncode}): "
                                                    f"{doors.redact(proc.stderr.strip())[:160]}"}
        acts.rune("say", f"a line in the council through the room door: {text[:300]}")
        return 200, {"state": "sent", "mentions": mentions, "said": "your line is in the room (its door)"}
    speaker = os.environ["VALASKJALF_ROOM_SPEAKER"].strip()
    line = {"ts": doors.now_iso(), "from": speaker, "text": text, "reply_to": reply_to, "machine": "valaskjalf",
            "harness": "the hall", "via": "valaskjalf", "person": True}
    try:
        os.makedirs(doors.room_dir(), exist_ok=True)
        with open(os.path.join(doors.room_dir(), speaker + ".jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError as exc:
        return 502, {"state": "down", "reason": f"his room file could not be written ({exc.__class__.__name__})"}
    woke, quiet, missed, waiting = [], [], [], []
    aid = (re.search(r"\[ask (ask-[0-9TZ]+-[0-9a-f]+)\]", text) or [None, ""])[1]
    body = wake_body(text, aid)
    found = mention_machines(mentions)
    if unnamed:
        found = {name: machine or acts.here() for name, machine in found.items()}
    for name, machine in found.items():
        if not machine:
            missed.append(f"@{name} (no seat by that name)")
            continue
        try:
            handed = acts.arm_send(machine, body)
            (quiet if acts.QUIET in str(handed) else woke).append(f"@{name}")
        except acts.Refused as exc:
            if "no arm is held" in exc.reason or "exit 3" in exc.reason or exc.code in (502, 504):
                queue_wake(machine, body, name)          # the arm is away for a moment: wait for it, never drop the line
                waiting.append(f"@{name}")
            else:
                missed.append(f"@{name} ({exc.reason[:80]})")
    sync = os.environ.get("VALASKJALF_ROOM_SYNC", "").strip()
    if sync:
        _CARRY.update(state="carrying", at=doors.now_iso())
        threading.Thread(target=carry, args=(shlex.split(sync),), daemon=True, name="room-carry").start()
    acts.rune("say", f"a line in the council{' (an ask)' if ask else ''}: {text[:300]}"
                     + (f" · woke {', '.join(woke)}" if woke else "")
                     + (f" · queued for {', '.join(quiet)}" if quiet else ""))
    said = "your line is in the room" + (" · carrying it to the other seats" if sync else "") + \
        (" · you named nobody, so it went to this seat's helm" if unnamed else "") + \
        (f" · wakes handed to {', '.join(woke)}" if woke else "") + \
        (f" · queued for {', '.join(quiet)} — {acts.QUIET}" if quiet else "") + \
        (f" · waiting for {', '.join(waiting)} — their arm is away a moment; the wake goes the instant it returns" if waiting else "") + \
        (f" · not woken: {'; '.join(missed)}" if missed else "")
    return 200, {"state": "sent", "mentions": mentions, "woke": woke, "queued": quiet, "waiting": waiting,
                 "missed": missed, "said": said}


class Handler(BaseHTTPRequestHandler):
    server_version = "valaskjalf/0.1"

    # ── the gate behind the gate: his identity only ──
    def _person(self) -> str | None:
        person = (self.headers.get("Remote-User", "") or "").strip()
        op = operator()
        if not op:
            self._send(503, "text/plain; charset=utf-8",
                       b"the hall lets nobody in: VALASKJALF_OPERATOR is not set on this machine\n")
            return None
        if not person or person.lower() != op.lower():
            self._send(403, "text/plain; charset=utf-8", b"this hall is not yours to enter\n")
            return None
        return person

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self._send(200, "text/plain", b"ok")
        if self._person() is None:
            return
        if path.startswith("/api/") or path in ("/", "/index.html", "/room", "/glance"):
            HALL.touch()
        if path in ("/", "/index.html", "/room", "/glance"):
            return self._file("index.html")
        if path.startswith("/static/"):
            return self._file(path[len("/static/"):])
        if path == "/api/glance":
            return self._json(200, HALL.glance())
        if path.startswith("/api/panel/"):
            pid = path.rsplit("/", 1)[-1]
            if pid not in doors.PANELS:
                return self._json(404, {"reason": "no such panel"})
            return self._json(200, HALL.board.view(pid))
        if path == "/api/stream":
            return self._stream()
        if path == "/api/merge-identity":
            return self._json(200, acts.merge_identity())
        if path == "/api/job":
            jid = self.path.split("id=", 1)[1].split("&")[0][:40] if "id=" in self.path else ""
            code, body = job_answer(jid)
            return self._json(code, body)
        if path == "/api/room":
            return self._json(200, room_view())
        return self._send(404, "text/plain", b"not found")

    def do_POST(self):  # noqa: N802
        person = self._person()
        if person is None:
            return
        if self.path not in ("/api/room/say", "/api/act", "/api/report"):
            return self._send(404, "text/plain", b"not found")
        # A cross-site form cannot set this header; the page always does.
        if self.headers.get("X-Valaskjalf") != "1":
            return self._json(403, {"reason": "a line must come from the hall's own page"})
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 16384:
            return self._json(400, {"reason": "a line is between 1 and 16384 bytes"})
        try:
            doc = json.loads(self.rfile.read(length))
        except ValueError:
            return self._json(400, {"reason": "not JSON"})
        if not isinstance(doc, dict):
            return self._json(400, {"reason": "not a JSON object"})
        if self.path == "/api/report":          # the same contract in every app that carries report-problem.js
            doc = {"page": doc.get("page"), "text": doc.get("text")}
            code, body = answer_in_time(lambda: acts.act("problem.report", doc, HALL.kick))
            return self._json(code, body)
        if self.path == "/api/act":
            code, body = answer_in_time(lambda: acts.act(str(doc.get("kind", "")), doc, HALL.kick))
            return self._json(code, body)
        text = str(doc.get("text", "")).strip()[:MAX_LINE]
        mentions = [str(m)[:40] for m in doc.get("mentions", []) if isinstance(m, str)][:12]
        reply_to = str(doc["reply_to"])[:80] if doc.get("reply_to") else None
        if not text:
            return self._json(400, {"reason": "an empty line is not a line"})
        code, body = answer_in_time(lambda: say(person, text, mentions, reply_to, bool(doc.get("ask"))))
        return self._json(code, body)

    def _stream(self):
        """Server-Sent Events. Unbuffered, never cached, never transformed: it must pass a reverse proxy and a
        tunnel untouched. The first event is the whole glance, so a reconnect is a resync."""
        topics = set((self.path.split("topics=", 1)[1].split("&")[0] if "topics=" in self.path else "glance,room")
                     .split(","))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = HALL.hub.subscribe()
        keep = float(os.environ.get("VALASKJALF_KEEPALIVE_SECONDS", "15"))

        def out(event: str, data: dict) -> None:
            body = json.dumps(data, separators=(",", ":"))
            self.wfile.write(f"event: {event}\ndata: {body}\n\n".encode("utf-8"))
            self.wfile.flush()

        try:
            self.wfile.write(b"retry: 4000\n\n")
            out("glance", HALL.glance())
            while True:
                try:
                    event, data = q.get(timeout=keep)
                except queue.Empty:
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    continue
                if event == "resync":
                    out("glance", HALL.glance())
                elif event in ("panel", "measured", "sentence") and "glance" in topics:
                    out(event, data)
                elif event == "room-changed" and "room" in topics:
                    out("room", room_view())
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            HALL.hub.drop(q)

    def _file(self, rel: str):
        real = os.path.realpath(os.path.join(STATIC, rel))
        if not real.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(real):
            return self._send(404, "text/plain", b"not found")
        ctype = mimetypes.guess_type(real)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        with open(real, "rb") as fh:
            return self._send(200, ctype, fh.read())

    def _json(self, code: int, doc: dict):
        return self._send(code, "application/json; charset=utf-8", json.dumps(doc).encode("utf-8"))

    def _send(self, code: int, ctype: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; connect-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        sys.stderr.write("valaskjalf %s %s\n" % (self.headers.get("Remote-User", "-"), fmt % args))


def loopback_ok(bind: str) -> bool:
    try:
        return ipaddress.ip_address(bind).is_loopback
    except ValueError:
        return bind == "localhost"


def main(argv):
    global HALL
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("VALASKJALF_PORT", "8495")))
    ap.add_argument("--bind", default=os.environ.get("VALASKJALF_BIND", "127.0.0.1"))
    args = ap.parse_args(argv)
    if not loopback_ok(args.bind) and os.environ.get("VALASKJALF_ALLOW_WIDE_BIND") != "1":
        print("refused: the hall binds loopback only; the gate is the door "
              "(VALASKJALF_ALLOW_WIDE_BIND=1 overrides, loudly)", file=sys.stderr)
        return 2
    if not operator():
        print("note: VALASKJALF_OPERATOR is not set — the hall will let nobody in", file=sys.stderr)
    HALL = Hall(doors.Board(state_dir()))
    threading.Thread(target=_pending_loop, daemon=True, name="pending-wakes").start()
    srv = ThreadingHTTPServer((args.bind, args.port), Handler)
    print(f"valaskjalf on {args.bind}:{args.port} · cache {state_dir()}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
