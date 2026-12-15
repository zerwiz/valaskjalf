#!/usr/bin/env python3
"""wires.py — the panels that were NOT SET, wired to the doors that already answer.

Each reader here reads a door that exists today, with fixed arguments, and says which door it read. When a door
does not exist yet, the reader says so by name (`unconfigured`) instead of drawing a number it cannot source.

  now · repeats · refusals   the notify Runes (plan 333's events store is not written yet), the wake queue, and the
                             hall's own acknowledgements and silences, which are Runes too
  mail                       Gná's lanes: `bin/mail/threads.sh --json` in the Ymir runtime
  prs                        open pull requests and their gates: `gh pr list --json` per repo in VALASKJALF_GITHUB_REPOS
  doors                      the services register (`bin/fleet/public-surfaces.py --json`) and a live probe of each
  crons                      every seat's clock, through the collector (seatdoor.py reads it on the seat)

Every row carries an `act` — what the row IS (an alarm, a seat, an errand, a PR …) — so the page can offer the
actions that row allows. The actions themselves live in acts.py.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import shlex
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request

import doors
from doors import DoorError, age_words, redact

LEVEL = re.compile(r"/(LOW|MEDIUM|HIGH|CRITICAL)\]")
LOUD = {"HIGH", "CRITICAL"}


# ── secrets, read by reference ───────────────────────────────────────────────────────────────────────
_SECRETS: dict = {"at": 0.0, "keys": {}}
ALLOWED_SECRETS: tuple = ()   # the board's two keys left with the board (Gimlé plan 359, 2026-12-11)


def _door_lines(line: str) -> str:
    """The door's `KEY=value` lines. The vault's `hodd.sh emit` prints no value: it writes them only to a private
    file named with `--out` (Ymir P-0105), read here and removed at once. A door that is not an `emit`, or an older
    one that still prints, is read from its output."""
    argv = shlex.split(line)
    if "emit" not in argv:
        return doors.run_door(argv, timeout=30)
    with tempfile.TemporaryDirectory(prefix="valaskjalf-door-") as tmp:
        out = os.path.join(tmp, "env")
        printed = doors.run_door(argv + ["--out", out], timeout=30)
        try:
            with open(out, encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except FileNotFoundError:
            return printed


def secret(name: str) -> str:
    """A secret by NAME: the environment first, else the declared secrets door (VALASKJALF_SECRETS_DOOR, e.g. the
    vault, through `hodd.sh emit`), read at most every 10 min and kept in memory only. Only the keys in
    ALLOWED_SECRETS are kept; every other line the door gives is dropped on the floor."""
    if os.environ.get(name, "").strip():
        return os.environ[name].strip()
    line = os.environ.get("VALASKJALF_SECRETS_DOOR", "").strip()
    if not line or name not in ALLOWED_SECRETS:
        return ""
    if time.time() - _SECRETS["at"] > 600:
        keys = {}
        try:
            out = _door_lines(line)
            for raw in out.splitlines():
                m = re.match(r"^\s*(?:export\s+)?([A-Z0-9_]+)=(.*)$", raw)
                if m and m.group(1) in ALLOWED_SECRETS:
                    v = m.group(2).strip()
                    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                        v = v[1:-1]
                    keys[m.group(1)] = v
        except DoorError:
            pass
        _SECRETS.update(at=time.time(), keys=keys)
    return _SECRETS["keys"].get(name, "")


# ── his switch is the truth (plan 404): what he switched off at the desk is off, never broken ─────────────
_SWITCH: dict = {"at": 0.0, "off": {}}
_SWITCH_LOCK = threading.Lock()


def _svc() -> str:
    """The desk's own switch door, the suite's `bin/gimle-svc`: GIMLE_SVC, else `gimle-svc` on the PATH, else the one
    beside this folder when the hall still runs from inside the suite's tree. '' when none is there."""
    import shutil
    for cand in (os.environ.get("GIMLE_SVC", "").strip(), shutil.which("gimle-svc") or "",
                 os.path.normpath(os.path.join(os.path.dirname(doors.SEAT_DOOR), "..", "..", "bin", "gimle-svc"))):
        if cand and os.path.isfile(cand):
            return cand
    return ""


def _host(url: str) -> str:
    m = re.match(r"^[a-z]+://([^/:?#]+)", str(url or "").strip(), re.I)
    return m.group(1).lower() if m else ""


def switched_off(now: float | None = None) -> dict:
    """service name → {"url", "host", "at"} for every service he switched off at the desk. Read at most every 30 s.

    Three roads, all his switch: the marks `gimle-svc stop` leaves (GIMLE_SWITCH_DIR, else
    ~/.local/state/gimle/switched-off/<name>, the content is when), `gimle-svc off --json` for each one's address,
    and the desk's `desk-switches.json` (plan 404, `$YMIR_HOME/state/`, or VALASKJALF_DESK_SWITCHES) once the desk
    writes it, where a later `on` wins. A road that cannot be read adds nothing; it never makes a service look off."""
    now = time.time() if now is None else now
    with _SWITCH_LOCK:
        if now - _SWITCH["at"] < 30:
            return _SWITCH["off"]
    off: dict = {}
    folder = os.path.expanduser(os.environ.get("GIMLE_SWITCH_DIR", "").strip() or "~/.local/state/gimle/switched-off")
    try:
        for name in os.listdir(folder):
            if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
                try:
                    with open(os.path.join(folder, name), encoding="utf-8") as fh:
                        at = fh.read(64).strip()
                except OSError:
                    at = ""
                off[name] = {"url": "", "host": "", "at": at}
    except OSError:
        pass
    if off and _svc():
        try:
            doc = json.loads(doors.run_door([_svc(), "off", "--json"], timeout=15))
            for r in doc.get("off") or []:
                if isinstance(r, dict) and r.get("name") in off:
                    off[r["name"]].update(url=str(r.get("url") or ""), host=_host(r.get("url", "")))
        except (DoorError, ValueError, AttributeError):
            pass
    home = doors.ymir_home()
    desk = os.environ.get("VALASKJALF_DESK_SWITCHES", "").strip() or \
        (os.path.join(home, "state", "desk-switches.json") if home else "")
    try:
        with open(desk, encoding="utf-8") as fh:
            doc = json.load(fh)
        rows = doc.get("services", doc) if isinstance(doc, dict) else doc
        if isinstance(rows, dict):
            rows = [dict(v, service=k) for k, v in rows.items() if isinstance(v, dict)]
        for r in rows if isinstance(rows, list) else []:
            name = str(r.get("service") or r.get("name") or "") if isinstance(r, dict) else ""
            if not name:
                continue
            if str(r.get("state", "")).lower() in ("off", "stopped", "switched off"):
                url = str(r.get("url") or off.get(name, {}).get("url", ""))
                off[name] = {"url": url, "host": _host(url), "at": str(r.get("at") or "")}
            else:
                off.pop(name, None)
    except (OSError, ValueError, AttributeError):
        pass
    with _SWITCH_LOCK:
        _SWITCH.update(at=now, off=off)
    return off


def off_by_him(name: str = "", url: str = "", text: str = "") -> dict | None:
    """The switched-off service this door, row or alarm is about, or None. A name matches a name exactly; an
    address matches by its host; free text (an alarm) matches only by a host it names, never by a bare word, so a
    real alarm is never hidden by a service that happens to share a word with it."""
    off = switched_off()
    if not off:
        return None
    name, host, low = str(name or "").strip().lower(), _host(url), str(text or "").lower()
    for svc, v in off.items():
        if name and name == svc.lower():
            return dict(v, service=svc)
        if v["host"] and (host == v["host"] or (low and re.search(rf"(?<![\w.-]){re.escape(v['host'])}(?![\w-])", low))):
            return dict(v, service=svc)
    return None


def off_words(hit: dict, lead: bool = True) -> str:
    at = f" ({hit['at'][:16].replace('T', ' ')})" if hit.get("at") else ""
    return ("off by you: " if lead else "") + f"{hit['service']} switched off at the desk{at}; not a fault"


# ── the Runes: notify lines, refusals, and the hall's own acks ───────────────────────────────────────
def runes_path() -> str:
    home = doors.ymir_home()
    if not home:
        raise DoorError("unconfigured", "YMIR_HOME — the home holding $YMIR_HOME/hodd/memory/runes_audit.md")
    path = os.path.join(home, "hodd", "memory", "runes_audit.md")
    if not os.path.isfile(path):
        raise DoorError("down", "the Runes ledger ($YMIR_HOME/hodd/memory/runes_audit.md) is absent in the home")
    return path


_RCACHE: dict = {"key": None, "file": None, "offset": 0, "rows": [], "sizes": [], "bytes": 0, "snap": []}
_RLOCK = threading.Lock()


def _parse_rune(raw: str) -> dict | None:
    if not raw.startswith("{"):
        return None
    try:
        d = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(d, dict):
        return None
    d["epoch"] = doors.parse_iso(d.get("timestamp", "")) or 0
    if d.get("event") == "notify":          # what the alarm panels ask of every notify line, worked out once
        msg = str(d.get("message", ""))
        m = LEVEL.search(msg[:80])
        d["_notify"] = (m.group(1) if m else "", alarm_key(f"{d.get('actor', '')} {msg}"), is_pr_notice(msg))
    return d


def runes(tail_bytes: int = 4 << 20) -> list[dict]:
    """The ledger's JSON lines, a window of its last `tail_bytes` (4 MB).

    The ledger is append-only, so it is read from where the last read stopped: only the new lines are parsed, and
    the oldest fall out of the window as new ones come in. A file that shrank or was replaced (a new inode: a
    checkout, a merge, a move) is read again from its tail. A line still being written (no newline yet) waits for
    the next read. Measured on the hall's machine (plan 408 D): the whole 4.6 MB parse took 0.36 s on every change."""
    path = runes_path()
    st = os.stat(path)
    key = (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size)
    with _RLOCK:
        c = _RCACHE
        if c["key"] == key:
            return c["snap"]
        start = c["offset"]
        if c["file"] != (st.st_dev, st.st_ino) or st.st_size < start or not start:
            start = max(0, st.st_size - tail_bytes)        # a new file, or one that shrank: read its tail again
            c.update(file=(st.st_dev, st.st_ino), rows=[], sizes=[], bytes=0)
            cut = start > 0                                # the first line of a tail is cut in two: drop it
        else:
            cut = False
        try:
            with open(path, "rb") as fh:
                fh.seek(start)
                data = fh.read(st.st_size - start)
        except OSError:
            return c["snap"]
        end = data.rfind(b"\n") + 1                        # only whole lines; a half-written one waits
        data = data[:end]
        if cut:
            nl = data.find(b"\n") + 1
            data, start = data[nl:], start + nl
        rows, sizes = c["rows"], c["sizes"]
        for raw in data.split(b"\n"):
            if not raw:
                continue
            d = _parse_rune(raw.decode("utf-8", "replace"))
            if d is not None:
                rows.append(d)
                sizes.append(len(raw) + 1)
                c["bytes"] += len(raw) + 1
        drop = 0
        while c["bytes"] > tail_bytes and drop < len(sizes):
            c["bytes"] -= sizes[drop]
            drop += 1
        if drop:
            del rows[:drop], sizes[:drop]
        c.update(key=key, offset=start + len(data), snap=list(rows))
        return c["snap"]


def alarm_key(text: str) -> str:
    """What makes two alarms the same alarm: the actor and the words, with numbers, ids and times taken out."""
    t = re.sub(r"\b[0-9a-f]{7,}\b", "#", str(text).lower())
    t = re.sub(r"\d+", "#", t)
    t = re.sub(r"\s+", " ", t).strip()[:160]
    return hashlib.sha1(t.encode()).hexdigest()[:12]


def muted(rows: list[dict] | None = None, now: float | None = None) -> dict:
    """key → {"how": "ack"|"silence", "until": epoch|None} from the hall's own Runes (hall.ack · hall.silence ·
    hall.unack). The latest line for a key wins, so an undo is one more Rune, never an erased one."""
    now = time.time() if now is None else now
    state: dict = {}
    for r in rows if rows is not None else runes():
        ev = r.get("event", "")
        if ev not in ("hall.ack", "hall.silence", "hall.unack"):
            continue
        # only the part before the first " · " is the act; what follows is his words and names no key
        kv = dict(re.findall(r"(\w+)=(\S+)", str(r.get("message", "")).split(" · ")[0]))
        k = kv.get("key")
        if not k:
            continue
        if ev == "hall.unack":
            state.pop(k, None)
            continue
        until = float(kv["until"]) if kv.get("until", "").replace(".", "", 1).isdigit() else None
        state[k] = {"how": "ack" if ev == "hall.ack" else "silence", "until": until, "at": r["epoch"]}
    return {k: v for k, v in state.items() if v["until"] is None or v["until"] > now}


# A notice about a pull request (the PR watcher: "new PR #n", "PR #n still open after …", "PR #n left the queue") is
# news the Work panel already carries, not an alarm. Measured 2026-11-25: 37 of the 39 "loud alarms" on Now and 20
# of the 41 rows on Repeats were these notices, sent HIGH so they reach his phone. Now and Repeats leave them out.
PR_NOTICE = re.compile(r"\]\s*(?:•\s*)?(?:new PR #\d+|PR #\d+ (?:still open after|left the queue))")


def is_pr_notice(text: str) -> bool:
    return bool(PR_NOTICE.search(str(text)[:200]))


def notify_rows(rows: list[dict], *, pr_notices: bool = False) -> list[dict]:
    """The notify Runes, parsed. PR notices are left out unless `pr_notices` asks for them."""
    out = []
    for r in rows:
        if r.get("event") != "notify":
            continue
        msg = str(r.get("message", ""))
        level, key, pr = r.get("_notify") or (None, None, None)
        if level is None:                    # a row not read through runes() (a test hands its own)
            m = LEVEL.search(msg[:80])
            level, key, pr = m.group(1) if m else "", alarm_key(f"{r.get('actor', '')} {msg}"), is_pr_notice(msg)
        if not pr_notices and pr:
            continue
        out.append({"epoch": r["epoch"], "level": level, "actor": str(r.get("actor", "")), "text": msg, "key": key})
    return out


URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
SHORT_PR = re.compile(r"\b([\w-]+/[\w.-]+)#(\d{1,6})\b")


def pr_url(text: str) -> str:
    """The pull request a line names, as an address he can open: a full URL, or owner/repo#n."""
    m = URL.search(text)
    if m:
        return m.group(0)
    m = SHORT_PR.search(text)
    return f"https://github.com/{m.group(1)}/pull/{m.group(2)}" if m else ""


def grouped_alarms() -> dict | None:
    """The runtime's alarm door (bin/ward/alarms.py): one line per kind per machine. None when the runtime has no
    such door yet, or it did not answer; Now then lists every alarm on its own, as before."""
    root = doors.ymir_root()
    path = os.path.join(root, "bin", "ward", "alarms.py") if root else ""
    if not path or not os.path.isfile(path):
        return None
    try:
        doc = json.loads(doors.run_door(["python3", path, "list", "--json"], timeout=30))
    except (DoorError, ValueError):
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("groups"), list) else None


def group_row(g: dict, members: list, now: float) -> dict:
    latest = members[0]
    level = g.get("level", "HIGH")
    text = latest["text"] if len(members) == 1 else f"{g['machine']} · {g['kind']} ×{len(members)} — {latest['text']}"
    meta = f"{level} · {latest.get('actor', '')} · {age_words(now - latest['epoch'])} ago"
    if len(members) > 1:
        meta = f"{len(members)} alarms in one line · {meta}"
    return {"text": redact(text)[:200], "meta": meta, "tone": "bronze" if level == "CRITICAL" else "amber",
            "act": {"type": "alarm", "key": latest["key"], "keys": [m["key"] for m in members][:200], "level": level,
                    "actor": latest.get("actor", ""), "source": "runes", "at": latest["epoch"],
                    "machine": g.get("machine", ""), "count": len(members), "url": pr_url(latest["text"]),
                    "members": [redact(m["text"])[:240] for m in members][:60]}}


def alarm_rows(rows: list, gone: dict, now: float) -> tuple[list, list, int]:
    """(loud rows, quiet rows, how many alarms the loud rows stand for)."""
    doc = grouped_alarms()
    if doc is None:
        groups = []
        seen = set()
        window = float(os.environ.get("VALASKJALF_NOW_HOURS", "24")) * 3600
        for a in sorted(notify_rows(rows), key=lambda a: -a["epoch"]):
            if a["level"] not in LOUD or now - a["epoch"] > window or a["key"] in gone or a["key"] in seen:
                continue
            seen.add(a["key"])
            groups.append({"machine": "", "kind": "", "level": a["level"], "members": [a]})
        low = []
    else:
        groups, low = doc["groups"], doc.get("low") or []
    loud, quiet, count = [], [], 0
    for g in groups:
        members = [m for m in g["members"] if m["key"] not in gone]
        live = [m for m in members if not off_by_him(text=m["text"])]
        for m in members:
            if m in live:
                continue
            hit = off_by_him(text=m["text"])
            row = group_row(g, [m], now)          # about a service he switched off: shown, quiet, never counted
            row.update(tone="", state="off", meta=f"{row['meta']} · {off_words(hit)}")
            quiet.append(row)
        if live:
            loud.append(group_row(g, live, now))
            count += len(live)
    for g in low:
        members = [m for m in g["members"] if m["key"] not in gone]
        if members:
            row = group_row(g, members, now)
            row.update(tone="", meta=f"low: idle-burn under a few percent of a core, not counted · {row['meta']}")
            quiet.append(row)
    return loud, quiet, count


def read_now() -> dict:
    """Unacknowledged HIGH and CRITICAL alarms of the last 24 h, then the wake queue (plan 334's Now)."""
    rows, now = runes(), time.time()
    gone = muted(rows, now)
    window = float(os.environ.get("VALASKJALF_NOW_HOURS", "24")) * 3600
    alarms, off, count = alarm_rows(rows, gone, now)
    try:
        wakes = doors.read_now()["rows"]
    except DoorError as exc:
        wakes = [{"text": "the wake queue", "meta": f"not read — {exc.reason}", "tone": "amber"}]
    for w in wakes:
        w["act"] = {"type": "wake", "key": alarm_key(w["text"]), "source": "wake-queue"}
    acked = sum(1 for v in gone.values() if v["how"] == "ack")
    pr_news = sum(1 for a in notify_rows(rows, pr_notices=True)
                  if a["level"] in LOUD and now - a["epoch"] <= window and is_pr_notice(a["text"]))
    switched = sum(1 for r in off if r.get("state") == "off")
    return {"number": len(alarms), "unit": "loud alarm lines unacknowledged"
                                           + (f" ({count} alarms)" if count != len(alarms) else "")
                                           + f" · {len(wakes)} wakes waiting"
                                           + (f" · {switched} about what you switched off" if switched else "")
                                           + (f" · {len(off) - switched} low" if len(off) > switched else ""),
            "rows": alarms + [w for w in wakes if w["act"]["key"] not in gone] + off,
            "note": "one line per kind per machine (bin/ward/alarms.py); every alarm is inside its line. Reads "
                    f"the notify Runes (HIGH · CRITICAL, 24 h) and the wake queue; {acked} acknowledged here, {len(gone) - acked} silenced; "
                    f"{pr_news} pull-request notices are left to the Work panel, which shows the PRs themselves"}


def read_repeats() -> dict:
    """What keeps ringing: one row per alarm key seen 3+ times in 7 days, with first seen, last seen and count."""
    rows, now = runes(), time.time()
    gone = muted(rows, now)
    window = float(os.environ.get("VALASKJALF_REPEATS_DAYS", "7")) * 86400
    groups: dict = {}
    for a in notify_rows(rows):
        if now - a["epoch"] > window:
            continue
        g = groups.setdefault(a["key"], {"n": 0, "first": a["epoch"], "last": a["epoch"], "a": a})
        g["n"] += 1
        g["first"], g["last"] = min(g["first"], a["epoch"]), max(g["last"], a["epoch"])
        if a["epoch"] >= g["last"]:
            g["a"] = a
    reps = sorted((g for g in groups.values() if g["n"] >= 3), key=lambda g: -g["n"])
    out = []
    for g in reps:
        a = g["a"]
        silenced = a["key"] in gone
        hit = off_by_him(text=a["text"])
        out.append({"text": f"×{g['n']} · {redact(a['text'])[:170]}",
                    "meta": f"{a['level'] or 'notice'} · first {age_words(now - g['first'])} ago · last "
                            f"{age_words(now - g['last'])} ago" + (" · silenced" if silenced else "")
                            + (f" · {off_words(hit)}" if hit else ""),
                    "tone": "" if silenced or hit else ("amber" if g["n"] >= 20 else ""),
                    "act": {"type": "alarm", "key": a["key"], "level": a["level"], "actor": a["actor"],
                            "source": "runes", "at": a["epoch"], "repeat": g["n"]}})
    return {"number": len(out), "unit": f"alarms ringing 3+ times in {int(window // 86400)} days",
            "rows": out, "note": "grouped from the notify Runes by their words, numbers taken out"}


def read_refusals() -> dict:
    """What the wards said no to in 24 h: `gate-refused` Runes, and notify lines that report a refusal."""
    rows, now = runes(), time.time()
    gone = muted(rows, now)
    out, seen = [], {}
    for r in sorted(rows, key=lambda r: -r["epoch"]):
        if now - r["epoch"] > 86400:
            continue
        msg, ev = str(r.get("message", "")), str(r.get("event", ""))
        if ev.endswith("refused") or ev == "gate-refused" or (ev == "notify" and re.search(r"\brefus", msg, re.I)):
            key = alarm_key(f"{r.get('actor', '')} {msg}")
            if key in gone:
                continue
            if key in seen:
                seen[key]["n"] += 1
                continue
            row = {"text": redact(msg)[:180], "meta": f"{ev} · {r.get('actor', '')} · {age_words(now - r['epoch'])} ago",
                   "tone": "red" if ev == "gate-refused" else "", "n": 1,
                   "act": {"type": "alarm", "key": key, "actor": str(r.get("actor", "")), "source": "runes",
                           "at": r["epoch"], "url": pr_url(msg)}}
            seen[key] = row
            out.append(row)
    total = 0
    for row in out:
        total += row["n"]
        if row["n"] > 1:
            row["meta"] += f" · ×{row['n']}"
    return {"number": len(out), "unit": "kinds of refusal in 24 h" + (f" ({total} lines)" if total != len(out) else ""),
            "rows": out,
            "note": "read from the Runes: gate-refused, and notify lines that say refused"}


# ── mail: Gná's lanes ────────────────────────────────────────────────────────────────────────────────
def leftover_rows(rows: list) -> list:
    """The stale and released claims as one line per seat, every key inside it."""
    by: dict = {}
    for r in rows:
        by.setdefault(r["act"]["seat"], []).append(r)
    out = []
    for seat, group in by.items():
        out.append({"text": f"{len(group)} stale claim{'s' if len(group) != 1 else ''} left on {seat}",
                    "meta": "stale or released · offered, never stolen · tap for the list", "tone": "amber",
                    "act": {"type": "leftovers", "seat": seat, "count": len(group),
                            "members": [r["text"] for r in group][:200]}})
    return sorted(out, key=lambda r: -r["act"]["count"])


def read_work() -> dict:
    root = doors.ymir_root()
    if not root:
        raise DoorError("unconfigured", "GIMLE_YMIR_ROOT — the Ymir runtime that holds bin/agents/claim.sh")
    door = os.path.join(root, "bin", "agents", "claim.sh")
    if not os.path.isfile(door):
        raise DoorError("down", "bin/agents/claim.sh is absent from the Ymir runtime")
    out = doors.run_door(["bash", door, "list", "--fleet"], timeout=30)
    rows = []
    for line in out.splitlines():
        m = re.match(r'^\s*"([^"]+)","([^"]+)","([^"]+)","([^"]+)","([^"]+)","([^"]+)"\s*$', line)
        if not m:
            continue
        key, role, seat, errand, state, age = m.groups()
        stale = state in ("stale", "released")
        rows.append({"text": f"{key} — {role} on {seat}",
                     "meta": f"errand {errand} · {state}" + (f" · {age} ago" if age and age != "—" else "")
                             + (" · stale — offered, not stolen" if stale else ""),
                     "tone": "amber" if stale else "",
                     "act": {"type": "work", "key": key, "role": role, "seat": seat, "state": state}})
    if not rows:
        raise DoorError("down", "claim.sh listed no claims")
    # a claim nobody has touched in hours is a leftover, not work: it is listed after, and never counted as held
    rows.sort(key=lambda r: r["act"]["state"] in ("stale", "released"))
    held = sum(1 for r in rows if r["act"]["state"] not in ("stale", "released"))
    left = len(rows) - held
    return {"number": held,
            "unit": "claims held now" + (f" · {left} stale left behind" if left else ""),
            "rows": rows[:held] + leftover_rows(rows[held:]),
            "note": "one claim per task, shared by the fleet (plan 343.12); a stale claim is offered, never stolen"}


# ── vexa: meeting bots and transcription on the heart ─────────────────────────────────────────────────────
def read_vexa() -> dict:
    return doors.read_vexa()


def _who(name: str) -> str:
    """The other party, readable: a bare address becomes its local part ("ada.byron@…" → "Ada Byron"),
    because the hall redacts every address and "‹mail›" names nobody."""
    name = str(name or "").strip()
    m = re.match(r"^([^@\s]+)@[^@\s]+$", name)
    if m:
        name = " ".join(w.capitalize() for w in re.split(r"[._+-]+", m.group(1)) if w) or "someone"
    return name or "someone"


def _pulled() -> dict:
    """When the mailbox was last read (the import job's own record), so the hall can say how fresh mail is."""
    home = doors.ymir_home()
    if not home:
        return {}
    try:
        with open(os.path.join(home, "state", "gna-mail-last-run.json"), encoding="utf-8") as fh:
            doc = json.load(fh)
        return {"pulled_at": str(doc.get("at") or ""), "pull_rc": doc.get("rc")}
    except (OSError, ValueError):
        return {}


MAIL_LANES = {"needs-you": 0, "no-reply": 1, "waiting-on-them": 2, "answered": 3, "done": 4}
MAIL_NEW_DAYS = 14       # an incoming letter that asks nothing still shows in the Inbox this long
MAIL_DONE_DAYS = 30      # a thread marked done stays in the Done lane this long, so it can be undone


def read_mail() -> dict:
    root = doors.ymir_root()
    if not root:
        raise DoorError("unconfigured", "GIMLE_YMIR_ROOT — the Ymir runtime that holds bin/mail/threads.sh")
    door = os.path.join(root, "bin", "mail", "threads.sh")
    if not os.path.isfile(door):
        raise DoorError("down", "bin/mail/threads.sh is absent from the Ymir runtime")
    out = doors.run_door(["bash", door, "--json"], timeout=60)
    try:
        doc = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise DoorError("down", "threads.sh answered, but not with JSON") from None
    counts = dict(doc.get("counts") or {})
    threads = []
    for t in doc.get("threads") or []:
        lane = t.get("lane")
        if lane == "closed" and t.get("lane_reason") == "done" and (t.get("age_days") or 0) <= MAIL_DONE_DAYS:
            lane = "done"
        elif (lane == "closed" and t.get("lane_reason") == "nothing-owed" and t.get("last_direction") == "in"
              and (t.get("age_days") or 0) <= MAIL_NEW_DAYS):
            lane = "no-reply"       # it owes no answer, but it arrived: hiding it read as "no new mail"
        if lane in MAIL_LANES:
            threads.append(dict(t, lane=lane))
    counts["done"] = sum(1 for t in threads if t["lane"] == "done")
    counts["no-reply"] = sum(1 for t in threads if t["lane"] == "no-reply")
    threads.sort(key=lambda t: str(t.get("last_at") or ""), reverse=True)     # newest first inside a lane
    threads.sort(key=lambda t: (MAIL_LANES[t["lane"]], -(t.get("unanswered_days") or 0) if t["lane"] == "needs-you"
                                else (t.get("age_days") or 0)))
    rows = []
    marks = os.path.isfile(os.path.join(root, "bin", "mail", "handle.sh"))
    for t in threads[:400]:
        lane = t["lane"]
        handled = bool(t.get("evidence_kind") or t.get("answered_elsewhere"))
        who = redact(_who(t.get("correspondent")))[:80]
        subject = redact(t.get("subject") or "(no subject)")[:140]
        age = t.get("age_days")
        rows.append({"text": f"{who} — {subject}"[:160],
                     "meta": ("done · " + redact(t.get("done_how") or "handled")[:80] + " · " if lane == "done"
                              else lane.replace("-", " ") + " · ")
                             + f"{t.get('messages', 0)} msg · last {'?' if age is None else age} d ago"
                             + (" · unread" if t.get("unread") else "") + (" · handled" if handled else ""),
                     "tone": "bronze" if (lane == "needs-you" and not handled) else "",
                     "act": {"type": "mail", "thread": str(t.get("thread_key", ""))[:64], "lane": lane,
                             "who": who, "subject": subject, "age_days": age, "unread": bool(t.get("unread")),
                             "messages": t.get("messages", 0), "handled": handled,
                             "how": redact(t.get("done_how") or "")[:120] if lane == "done" else "",
                             "inbound": lane != "done" and (lane == "needs-you" or t.get("last_direction") == "in"),
                             "at": str(t.get("last_at") or ""), "marks": marks}})
    return dict({"number": counts.get("needs-you", 0),
                 "unit": f"need you · {counts.get('waiting-on-them', 0)} waiting on them · "
                         f"{counts.get('answered', 0)} answered",
                 "rows": rows, "counts": counts,
                 "note": f"Gná's lanes from bin/mail/threads.sh; {(doc.get('totals') or {}).get('unread_threads', 0)} "
                         "threads unread; Done and Read are marks through bin/mail/handle.sh; a reply is drafted by "
                         "the arm holder and waits for approval"}, **_pulled())


# ── work: pull requests and their gates ─────────────────────────────────────────────────────────────
def _gates(rollup: list) -> tuple[str, str]:
    """The gate word and its tone. Only a MEASURED green is green (tone ""): at least one check, none failing, none
    running. No checks at all is amber, never green — a green that was not measured is not a green."""
    ok = bad = wait = 0
    for c in rollup or []:
        verdict = (c.get("conclusion") or c.get("state") or "").upper()
        if verdict in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            ok += 1
        elif verdict in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"):
            bad += 1
        else:
            wait += 1
    if not (ok or bad or wait):
        return "no gates", "amber"
    word = f"{ok} pass" + (f" · {bad} fail" if bad else "") + (f" · {wait} running" if wait else "")
    return word, "red" if bad else "amber" if wait else ""


def second_click_reasons(pr: dict) -> tuple[str, list]:
    """Why a PR is NOT green and approved, read from the PR as gh answers it now. An empty list is the one case a
    single click merges (his law, 2026-11-21): every gate measured and passing, and the review approved. A red, a
    pending or an unmeasured gate, a missing approval or a conflict each need the second, explicit click."""
    gates, tone = _gates(pr.get("statusCheckRollup"))
    why = []
    if tone == "red":
        why.append(f"a red gate: {gates}")
    elif gates == "no gates":
        why.append("no gates were measured")
    elif tone:
        why.append(f"gates still running: {gates}")
    review = str(pr.get("reviewDecision") or "").upper()
    if review != "APPROVED":
        why.append(f"not approved (review: {review.lower().replace('_', ' ') or 'none'})")
    if str(pr.get("mergeable") or "").upper() == "CONFLICTING":
        why.append("it conflicts with its base")
    return gates, why


def read_prs() -> dict:
    repos = [r.strip() for r in os.environ.get("VALASKJALF_GITHUB_REPOS", "").split(",") if r.strip()]
    if not repos:
        raise DoorError("unconfigured", "VALASKJALF_GITHUB_REPOS — the repositories whose open PRs he watches "
                                        "(owner/name, comma-separated)")
    rows, failed = [], []
    for repo in repos:
        if not re.match(r"^[\w.-]+/[\w.-]+$", repo):
            failed.append(f"{repo}: not owner/name")
            continue
        try:
            out = doors.run_door(["gh", "pr", "list", "-R", repo, "--state", "open", "--limit", "50", "--json",
                                  "number,title,url,isDraft,reviewDecision,statusCheckRollup,updatedAt,headRefName,headRefOid,mergeable"],
                                 timeout=30)
            prs = json.loads(out or "[]")
        except DoorError as exc:
            failed.append(f"{repo}: {exc.reason}")
            continue
        except ValueError:
            failed.append(f"{repo}: gh answered, but not with JSON")
            continue
        for p in prs:
            gates, tone = _gates(p.get("statusCheckRollup"))
            review = (p.get("reviewDecision") or "no review").lower().replace("_", " ")
            if not tone and review == "approved":
                tone = "bronze"     # green and approved: it waits for his word
            ts = doors.parse_iso(p.get("updatedAt", "")) or time.time()
            rows.append({"text": f"#{p['number']} {redact(p.get('title', ''))[:140]}",
                         "meta": f"{repo.split('/')[-1]} · {gates} · {review}" + (" · draft" if p.get("isDraft") else "")
                                 + f" · {age_words(time.time() - ts)} ago",
                         "tone": tone, "updated": ts,
                         "act": {"type": "pr", "repo": repo, "number": p["number"],
                                 "url": p.get("url", "") if str(p.get("url", "")).startswith("https://github.com/") else "",
                                 "title": redact(p.get("title", ""))[:120], "head": str(p.get("headRefOid", ""))[:40],
                                 "gates": gates, "gate_tone": _gates(p.get("statusCheckRollup"))[1],
                                 "review": review, "draft": bool(p.get("isDraft")),
                                 "mergeable": str(p.get("mergeable", "")).lower(),
                                 # empty: measured green and approved, one click merges; else each reason the page
                                 # shows before the second, explicit "merge anyway" click
                                 "why": second_click_reasons(p)[1]}})
    if failed and not rows:
        raise DoorError("down", "gh did not answer: " + "; ".join(failed)[:200])
    rows.sort(key=lambda r: ({"red": 0, "bronze": 1, "amber": 2}.get(r["tone"], 3), -r["updated"]))
    return {"number": len(rows), "unit": f"open pull requests in {len(repos)} repo{'s' if len(repos) != 1 else ''}",
            "rows": rows, "note": "gh pr list per repo; gates from the status rollup" +
                                  (f"; not read: {'; '.join(failed)}" if failed else "")}


# ── doors: the services register, probed ────────────────────────────────────────────────────────────
PROBE_AGENT = os.environ.get("VALASKJALF_PROBE_AGENT", "").strip() or "valaskjalf-door-probe/1"


def edge_refused(exc: urllib.error.HTTPError) -> bool:
    """True when a 403 came from the edge in front of the door (a bot or browser-signature block), not from the
    service behind it. The edge marks its own refusals: a `cf-mitigated` header, or an `error code: 10xx` body."""
    try:
        if (exc.headers.get("cf-mitigated") or "").strip():
            return True
        body = exc.read(2048).decode("utf-8", "replace").lower()
    except Exception:  # noqa: BLE001 — a body that cannot be read is not proof of an edge block
        return False
    return bool(re.search(r"error code:\s*10\d\d", body))


def probe(url: str, timeout: float = 6) -> tuple[str, str]:
    """One live probe, no redirect followed. The four words (plan 334, its appended panel 1):
    answering · listening but unrouted (the road answers 404) · configured but stale (5xx: the upstream is gone)
    · absent (no name, no road)."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    # The probe names itself. Measured 2026-11-25: with the library's default agent ("Python-urllib/…") the edge in
    # front of every door answered 403 before the request reached the service, so all eight doors read "answering"
    # whether or not anything stood behind them. With a named agent the same doors answer 200, 307, 401 and 404.
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": PROBE_AGENT})
    try:
        with opener.open(req, timeout=timeout) as resp:
            return "answering", f"HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        if exc.code == 403 and edge_refused(exc):
            return "refused at the edge", "HTTP 403 from the edge — the probe never reached the service"
        if exc.code in (301, 302, 303, 307, 308, 401, 403):
            return "answering", f"HTTP {exc.code} (behind its door)"
        if exc.code == 404:
            return "listening but unrouted", "HTTP 404 — the road answers, the route does not"
        if exc.code >= 500:
            return "configured but stale", f"HTTP {exc.code} — declared, but what is behind it is gone"
        return "answering", f"HTTP {exc.code}"
    except (urllib.error.URLError, OSError) as exc:
        return "absent", f"no answer ({exc.__class__.__name__})"


# ── the watchtower: Himinbjörg measures, the hall shows (plan 370 in the operator's ledger) ─────────────
# Himinbjörg is Ymir's watcher app. On the machine it stands on it probes every service and container in the
# register, the Cloudflare tunnels and the host, and publishes what it measured as JSON doors in this hall's own
# shape, on loopback. The hall reads those doors; it never measures the same thing twice.
def tower_url() -> str:
    return (os.environ.get("VALASKJALF_HIMINBJORG_URL", "").strip() or "http://127.0.0.1:3896").rstrip("/")


def read_tower(door: str, timeout: float = 8) -> dict:
    """One of the watchtower's doors (`/doors/<door>`), cleaned like any JSON door."""
    url = f"{tower_url()}/doors/{door}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            doc = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        try:
            why = json.loads(exc.read()).get("error", "")
        except ValueError:
            why = ""
        finally:
            exc.close()
        raise DoorError("down", f"the watchtower cannot say yet: {redact(why)[:140] or f'HTTP {exc.code}'}") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise DoorError("down", "the watchtower (Himinbjörg) does not answer on loopback — install it with "
                                f"bin/apps/apps.sh install himinbjorg ({exc.__class__.__name__})") from None
    return doors.clean_door(doc, f"the watchtower's {door} door")


def quiet_off(doc: dict) -> dict:
    """A watchtower row about a service he switched off is off by him: no alarm colour, and not in the count."""
    for r in doc.get("rows", []):
        act = r.get("act") or {}
        name = act.get("id") or act.get("name") or act.get("service") or r.get("text", "").split(" — ", 1)[0].strip()
        hit = off_by_him(name=name)
        if not hit:
            continue
        if r.get("tone") in ("red", "amber") and isinstance(doc.get("number"), int) and doc["number"] > 0:
            doc["number"] -= 1
        r.update(tone="", state="off", meta=(r.get("meta", "") + " · " if r.get("meta") else "") + off_words(hit))
    return doc


def read_services() -> dict:
    out = quiet_off(read_tower("services"))
    out["note"] = ("every service and container on the watchtower's machine, judged there (unit, container or "
                   "port); the address is never shown")
    return out


def read_doors() -> dict:
    root = doors.ymir_root()
    if not root:
        raise DoorError("unconfigured", "GIMLE_YMIR_ROOT — the Ymir runtime that holds bin/fleet/public-surfaces.py")
    door = os.path.join(root, "bin", "fleet", "public-surfaces.py")
    if not os.path.isfile(door):
        raise DoorError("down", "bin/fleet/public-surfaces.py is absent from the Ymir runtime")
    try:
        surfaces = json.loads(doors.run_door(["python3", door, "--json"], timeout=20))
    except ValueError:
        raise DoorError("down", "public-surfaces.py answered, but not with JSON") from None
    if isinstance(surfaces, dict) and isinstance(surfaces.get("services"), (dict, list)):
        surfaces = surfaces["services"]
    if isinstance(surfaces, list):
        surfaces = {s.get("id"): s.get("public_url") for s in surfaces if isinstance(s, dict)}
    items = sorted((k, v) for k, v in (surfaces or {}).items() if k and isinstance(v, str) and v.startswith("http"))
    # A register with no public door still has tunnels to show, so an empty register no longer returns early.
    results: dict = {}

    def one(k, url):
        results[k] = probe(url)
    jobs = [threading.Thread(target=one, args=kv, daemon=True) for kv in items]
    for t in jobs:
        t.start()
    for t in jobs:
        t.join(10)
    tone = {"answering": "", "listening but unrouted": "amber", "refused at the edge": "amber",
            "configured but stale": "red", "absent": "red"}
    rows, quiet = [], 0
    for k, url in items:
        word, why = results.get(k, ("absent", "the probe did not return"))
        hit = off_by_him(name=k, url=url)
        if hit and word != "answering":          # his switch is the truth: off is off, never red (plan 404)
            quiet += 1
            rows.append({"text": f"{k} — off by you", "meta": off_words(hit, lead=False), "tone": "", "word": "off",
                         "state": "off", "act": {"type": "door", "id": k}})
            continue
        rows.append({"text": f"{k} — {word}", "meta": redact(why) + (" · marked off at the desk, yet it answers"
                                                                    if hit else ""),
                     "tone": tone[word], "word": word, "act": {"type": "door", "id": k}})
    rows.sort(key=lambda r: (r["tone"] == "", r["text"]))
    bad = sum(1 for r in rows if r["tone"])
    unit = (f"of {len(rows)} doors not answering" + (f" · {quiet} off by you" if quiet else "")) if rows \
        else "doors declared"
    note = ("the services register (public-surfaces.py), each door probed live; the address is never shown" if rows
            else "the services register declares no public door")
    # The Cloudflare tunnels behind those doors, as the watchtower measured them: connected or dead, and whether
    # anything answers behind each. A tower that does not answer is one amber row, never a silent omission.
    try:
        tun = quiet_off(read_tower("tunnels"))
        # Counted apart: tunnels added into `bad` made the header read "18 of 5 doors".
        if rows:
            unit += f" · tunnels: {tun['number']} {tun['unit']}"
        else:
            bad, unit = tun["number"], f"{tun['unit']} · tunnels: the register declares no door"
        rows += tun["rows"]
        note += " · tunnels from the watchtower"
    except DoorError as exc:
        rows.append({"text": "tunnels — unmeasured", "meta": exc.reason, "tone": "amber"})
    rank = {"red": 0, "amber": 1, "bronze": 2, "": 3}
    rows.sort(key=lambda r: rank.get(r.get("tone", ""), 3))      # stable: doors keep their order within a tone
    return {"number": bad, "unit": unit, "rows": rows, "note": note}


# ── crons: every seat's clock, through the collector ────────────────────────────────────────────────
def clock_seats() -> set:
    """The machines that keep the house clock: those with the role `heart` in the fleet registry. Empty when the
    registry names none, and then every seat is judged as a clock seat (the old reading)."""
    try:
        return {n for n, h in doors.fleet_registry().items()
                if isinstance(h, dict) and "heart" in (h.get("roles") or [])}
    except DoorError:
        return set()


def read_crons_fleet() -> dict:
    """The number is what is FAILING on the house clock, not how many jobs exist.

    Measured 2026-11-25: the rail read 147, which was the same 49 declared jobs counted once on each of three seats.
    The house clock runs on the heart only; a worker seat's clock stays stopped on purpose, so a stopped worker clock
    is not a fault, and its old runs are history. What counts: a clock seat whose clock is not running, each job whose
    latest run on a clock seat said failed, and each cron line the clock cannot read."""
    col = doors.COLLECTOR.read()
    keepers = clock_seats()
    rows, running, jobs, failing = [], 0, 0, 0
    for s in col["seats"]:
        doc = s.get("doc") or {}
        c = doc.get("cron")
        if not c:
            continue
        stale = s["answer"] != "live"
        state = c.get("state", "unread")
        keeps = not keepers or s["machine"] in keepers
        running += state == "running"
        last = c.get("last") or []
        latest: dict = {}
        for run in last:
            latest[run["job"]] = run
        failed_jobs = sorted(j for j, r in latest.items() if r.get("mark")) if keeps else []
        invalid = int(c.get("invalid") or 0) if keeps else 0
        if keeps:
            jobs += int(c.get("jobs") or 0)
            failing += len(failed_jobs) + invalid + (state not in ("running",) and not stale)
        if keeps:
            text = f"{s['machine']} — the house clock is {state}"
            tone = "amber" if stale else ("" if state == "running" else "red")
        else:
            text = f"{s['machine']} — a worker seat; the house clock runs on " + (", ".join(sorted(keepers)) or "the heart")
            tone = "amber" if stale else ("amber" if state == "running" else "")
        rows.append({"text": text,
                     "meta": (f"{c.get('jobs', '?')} jobs declared" + (f" · {invalid} unreadable" if invalid else "")
                              + (f" · {len(failed_jobs)} failing" if failed_jobs else "")
                              + (f" · last ran {last[-1]['job']} {age_words(time.time() - last[-1]['epoch'])} ago"
                                 if last else "") + (" · " + redact(c.get("why", ""))[:80] if c.get("why") else "")
                              + (" · its clock runs here, which a worker seat should not" if not keeps and state == "running" else "")
                              + (" · seat silent, last answer" if stale else "")),
                     "tone": tone, "act": {"type": "cron", "machine": s["machine"]}})
        for run in reversed(last[-4:]):
            rows.append({"text": f"  {run['job']}", "meta": f"{s['machine']} · ran {age_words(time.time() - run['epoch'])} ago"
                                                            + (f" · {run['mark']}" if run.get("mark") else ""),
                         "tone": "red" if run.get("mark") and keeps else "",
                         "act": {"type": "cron", "machine": s["machine"], "job": run["job"]}})
    if not rows:
        raise DoorError("down", "no seat's door reported its clock this cycle")
    return {"number": failing,
            "unit": f"failing on the house clock · {jobs} jobs declared on it · {running} clock{'s' if running != 1 else ''} running",
            "rows": rows, "note": "each seat's nornir-cron-start.sh --status and its cron.log, read by its own door; the "
                                  "house clock is the heart's (the fleet registry's role heart). Failing counts a stopped "
                                  "house clock, each job whose latest run said failed, and each unreadable cron line; "
                                  "next run and exit codes are not written by the clock yet"}
