#!/usr/bin/env python3
"""doors.py — what Valaskjálf reads, and how it says what it could not read.

The hall's shell reads the doors that already answer on the machine it runs on. It does not invent a
collector (plan 334 builds the collector second). Every panel comes back in ONE of four states, and each
is drawn differently on the page:

  live          the door answered on this cycle
  cached        the door did not answer now; the last good answer is shown with its age and the reason
  down          the door did not answer and nothing good was ever read; the reason names the road
  unconfigured  the value the panel needs is not set; the reason names that value

A panel never shows a zero where a fault lives: a failed read is `down` or `cached`, never `0`.

Every panel can be replaced by a JSON door without touching this file: set `VALASKJALF_DOOR_<ID>` to a
command (split like a shell line, run WITHOUT a shell) that prints

    {"number": 3, "unit": "…", "rows": [{"text": "…", "meta": "…", "tone": "bronze|amber|red|"}]}

That is the seam the collector plugs into. No command is ever composed from text a panel shows.
"""
from __future__ import annotations

import datetime as _dt
import glob
import json
import os
import re
import shlex
import subprocess
import threading
import time

STATES = ("live", "cached", "down", "unconfigured")
TERMINAL = {"done", "failed", "resolved"}
LIVE_WORDS = {"working", "blocked", "needs-decision", "paused"}


class DoorError(Exception):
    """A door did not answer. `state` is `down` or `unconfigured`; `reason` names the road or the value."""

    def __init__(self, state: str, reason: str):
        super().__init__(reason)
        self.state = state
        self.reason = reason


# ── Redaction: no address leaves the hall (RULES/39, plan 334 part 2) ────────────────────────────────
_IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_IPV6 = re.compile(r"\b(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}\b", re.I)
_FQDN = re.compile(r"\b(?:[a-z0-9-]+\.){2,}[a-z]{2,}\b", re.I)
_PORT = re.compile(r"\bport\s+\d+\b", re.I)
_HOSTPORT = re.compile(r"\b[a-z0-9.-]+:\d{2,5}\b", re.I)
_HOMEPATH = re.compile(r"/(?:home|Users)/[^/\s]+")


def redact(text: str) -> str:
    """Strip what could locate a machine: addresses, full host names, ports, a home directory's owner."""
    text = str(text or "")
    text = _IPV4.sub("‹address›", text)
    text = _IPV6.sub("‹address›", text)
    text = _HOSTPORT.sub("‹address›", text)
    text = _FQDN.sub("‹host›", text)
    text = _PORT.sub("port ‹n›", text)
    text = _HOMEPATH.sub("~", text)
    return text


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(ts: str) -> float | None:
    try:
        return _dt.datetime.strptime(str(ts)[:19], "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=_dt.timezone.utc).timestamp()
    except (ValueError, TypeError):
        return None


def age_words(seconds: float) -> str:
    s = max(0, int(seconds))
    if s < 90:
        return f"{s}s"
    if s < 5400:
        return f"{s // 60} min"
    if s < 172800:
        return f"{s // 3600} h"
    return f"{s // 86400} d"


# ── Where things are: every value read from the environment, with one documented default ─────────────
def ymir_home() -> str:
    """The operator's home. `YMIR_HOME` when set; else the default the house documents."""
    env = os.environ.get("YMIR_HOME", "").strip()
    if env:
        return env
    default = os.path.join(os.path.expanduser("~"), "Documents", "ymirhome")
    return default if os.path.isdir(default) else ""


def ymir_root() -> str:
    """The Ymir runtime that holds the doors (`bin/…`). `GIMLE_YMIR_ROOT`, else `$HOME/ymir-runtime`."""
    for root in (os.environ.get("GIMLE_YMIR_ROOT", "").strip(), os.path.join(os.path.expanduser("~"), "ymir-runtime")):
        if root and os.path.isdir(os.path.join(root, "bin")):
            return root
    return ""


def run_door(argv: list[str], timeout: float, cwd: str | None = None) -> str:
    """Run one door with fixed arguments (never through a shell) and return its stdout.
    A missing binary, a timeout or a non-zero exit is a `down` DoorError naming which."""
    name = os.path.basename(argv[0])
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, cwd=cwd,
                              stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise DoorError("down", f"{name} is not installed on this machine") from None
    except subprocess.TimeoutExpired:
        raise DoorError("down", f"{name} did not answer within {int(timeout)}s") from None
    except OSError as exc:
        raise DoorError("down", f"{name} could not be run ({exc.__class__.__name__})") from None
    if proc.returncode != 0:
        tail = redact((proc.stderr or proc.stdout or "").strip().splitlines()[-1:] and
                      (proc.stderr or proc.stdout).strip().splitlines()[-1] or "")
        raise DoorError("down", f"{name} exited {proc.returncode}" + (f": {tail[:120]}" if tail else ""))
    return proc.stdout


def json_door(env_key: str, timeout: float = 20) -> dict:
    """A panel served by a declared JSON door (`VALASKJALF_DOOR_<ID>`)."""
    line = os.environ.get(env_key, "").strip()
    argv = shlex.split(line)
    out = run_door(argv, timeout)
    try:
        doc = json.loads(out)
    except ValueError:
        raise DoorError("down", f"{os.path.basename(argv[0])} answered, but not with JSON") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("rows", []), list):
        raise DoorError("down", f"{os.path.basename(argv[0])} answered JSON without a rows list")
    rows = [{"text": redact(r.get("text", "")), "meta": redact(r.get("meta", "")),
             "tone": r.get("tone", "") if r.get("tone") in ("bronze", "amber", "red") else ""}
            for r in doc.get("rows", []) if isinstance(r, dict)]
    number = doc.get("number")
    return {"number": number if isinstance(number, int) else len(rows),
            "unit": str(doc.get("unit", "")), "rows": rows, "note": f"read from {env_key}"}


# ── The panels ───────────────────────────────────────────────────────────────────────────────────────
def read_fleet() -> dict:
    root = ymir_root()
    if not root:
        raise DoorError("unconfigured", "GIMLE_YMIR_ROOT — the Ymir runtime that holds bin/fleet/arm-send.sh")
    door = os.path.join(root, "bin", "fleet", "arm-send.sh")
    if not os.path.isfile(door):
        raise DoorError("down", "bin/fleet/arm-send.sh is absent from the Ymir runtime")
    out = run_door(["bash", door, "--who"], timeout=float(os.environ.get("VALASKJALF_FLEET_TIMEOUT", "60")))
    rows, held = [], 0
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2 or not parts[0].strip():
            continue
        seat, state = parts[0].strip(), parts[1].strip()
        detail = parts[2].strip() if len(parts) > 2 else ""
        if state == "held":
            held += 1
            bits = [b.strip().strip('"') for b in detail.split(",")]
            holder = bits[0] if bits and bits[0] else "unnamed"
            harness = bits[1] if len(bits) > 1 and bits[1] else "unknown"
            rows.append({"text": f"{seat} — {holder}", "meta": f"arm held · {harness}", "tone": ""})
        else:
            rows.append({"text": seat, "meta": f"{state} — the seat's door did not open", "tone": "amber"})
    if not rows:
        raise DoorError("down", "arm-send.sh --who answered with no seats")
    rows.sort(key=lambda r: (r["tone"] != "", r["text"]))
    return {"number": held, "unit": f"of {len(rows)} seats hold an arm", "rows": rows,
            "note": "the door answers text, not --json; read as tab-separated rows"}


_ISO_HEAD = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z?)\s+(.*)$")


def parse_wake(line: str) -> dict | None:
    """The wake queue holds three line shapes (plan 334 part 1): an ISO-stamped notify line, a
    tab-separated row led by an epoch, and `lock-ask key=value` lines. Each is read; none is guessed."""
    line = line.rstrip("\n")
    if not line.strip():
        return None
    m = _ISO_HEAD.match(line)
    if m:
        return {"ts": parse_iso(m.group(1)), "text": m.group(2)}
    parts = line.split("\t")
    if parts and parts[0].strip().isdigit() and len(parts[0].strip()) >= 9:
        return {"ts": float(parts[0]), "text": " · ".join(p for p in parts[1:] if p.strip())}
    if line.startswith("lock-ask") or "=" in line.split(" ", 1)[0]:
        kv = dict(re.findall(r"(\w+)=(\S+)", line))
        ts = parse_iso(kv.get("at") or kv.get("ts") or "")
        return {"ts": ts, "text": line}
    return {"ts": None, "text": line}


def read_now() -> dict:
    home = ymir_home()
    if not home:
        raise DoorError("unconfigured", "YMIR_HOME — the operator's home, where state/.wake-queue lives")
    path = os.path.join(home, "state", ".wake-queue")
    if not os.path.isfile(path):
        raise DoorError("down", "the wake queue (state/.wake-queue) is absent in the home")
    with open(path, encoding="utf-8", errors="replace") as fh:
        wakes = [w for w in (parse_wake(x) for x in fh) if w]
    wakes.sort(key=lambda w: w["ts"] or 0, reverse=True)
    now = time.time()
    rows = []
    for w in wakes:
        loud = bool(re.search(r"\b(HIGH|CRITICAL)\b", w["text"]))
        when = f"{age_words(now - w['ts'])} ago" if w["ts"] else "time unread"
        rows.append({"text": redact(w["text"])[:180], "meta": when, "tone": "bronze" if loud else ""})
    return {"number": len(rows), "unit": "waiting in the wake queue", "rows": rows,
            "note": "the events store (plan 333) is not written yet; Now reads the wake queue"}


def _last_status(path: str) -> tuple[str, str]:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 4096))
            tail = fh.read().decode("utf-8", "replace").strip().splitlines()
    except OSError:
        return "", ""
    for line in reversed(tail):
        m = re.match(r"^\s*([a-z-]+):\s*(.*)$", line)
        if m:
            return m.group(1), m.group(2)
    return "", tail[-1] if tail else ""


def read_workers() -> dict:
    home = ymir_home()
    if not home:
        raise DoorError("unconfigured", "YMIR_HOME — the operator's home, where state/*.status lives")
    window = float(os.environ.get("VALASKJALF_WORKERS_HOURS", "72")) * 3600
    now = time.time()
    files = []
    for path in glob.glob(os.path.join(home, "state", "*.status")):
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if now - mtime <= window:
            files.append((mtime, path))
    files.sort(reverse=True)
    rows, live = [], 0
    for mtime, path in files:
        word, line = _last_status(path)
        errand = os.path.basename(path)[: -len(".status")]
        if word in LIVE_WORDS:
            live += 1
        tone = {"needs-decision": "bronze", "blocked": "bronze", "failed": "red"}.get(word, "")
        rows.append({"text": f"{errand} — {word or 'no state word'}",
                     "meta": f"{age_words(now - mtime)} ago · {redact(line)[:110]}", "tone": tone})
    panes = ""
    try:
        doc = json.loads(run_door(["herdr", "agent", "list"], timeout=10))
        agents = (doc.get("result") or {}).get("agents") or []
        working = sum(1 for a in agents if a.get("agent_status") == "working")
        panes = f"herdr: {len(agents)} panes, {working} working"
    except DoorError as exc:
        panes = f"herdr skip — {exc.reason}"
    except ValueError:
        panes = "herdr skip — it answered, but not with JSON"
    return {"number": live, "unit": f"errands not finished · {len(rows)} reported in "
                                    f"{int(window // 3600)} h", "rows": rows,
            "note": f"state/*.status answers free text; {panes}"}


def read_drift() -> dict:
    pin_link = os.environ.get("VALASKJALF_PIN", "").strip() or os.path.join(os.path.expanduser("~"), "ymir-runtime")
    checkout = os.environ.get("VALASKJALF_YMIR_CHECKOUT", "").strip() or os.path.join(os.path.expanduser("~"), "ymir")
    if not os.path.exists(pin_link):
        raise DoorError("unconfigured", "VALASKJALF_PIN — the release link the apps run from")
    if not os.path.isdir(os.path.join(checkout, ".git")) and not os.path.isfile(os.path.join(checkout, ".git")):
        raise DoorError("unconfigured", "VALASKJALF_YMIR_CHECKOUT — a Ymir checkout to count commits in")
    real = os.path.realpath(pin_link)
    m = re.search(r"([0-9a-f]{7,40})$", os.path.basename(real))
    if not m:
        raise DoorError("down", "the pin does not end in a release sha (it is a plain directory)")
    pin = m.group(1)
    fetched = _fetch_origin(checkout)
    out = run_door(["git", "-C", checkout, "rev-list", "--count", f"{pin}..origin/main"], timeout=15)
    behind = int(out.strip() or "0")
    head = run_door(["git", "-C", checkout, "rev-parse", "--short=12", "origin/main"], timeout=10).strip()
    rows = [
        {"text": f"this seat's pin {pin[:12]}", "meta": f"{behind} behind origin/main",
         "tone": "amber" if behind else ""},
        {"text": f"origin/main {head}", "meta": fetched, "tone": "amber" if "failed" in fetched else ""},
        {"text": "the other seats", "meta": "not measured from here — the collector reads them (plan 334 phase 2)",
         "tone": ""},
    ]
    return {"number": behind, "unit": "commits behind origin/main", "rows": rows,
            "note": "counted with git rev-list against origin/main, never local main"}


_FETCH = {"at": 0.0, "ok": False, "lock": threading.Lock()}


def _fetch_origin(checkout: str) -> str:
    """Fetch origin/main at most once per `VALASKJALF_FETCH_SECONDS` (default 900)."""
    every = float(os.environ.get("VALASKJALF_FETCH_SECONDS", "900"))
    with _FETCH["lock"]:
        if time.time() - _FETCH["at"] >= every:
            try:
                run_door(["git", "-C", checkout, "fetch", "-q", "origin", "main"], timeout=45)
                _FETCH["ok"] = True
            except DoorError:
                _FETCH["ok"] = False
            _FETCH["at"] = time.time()
        age = age_words(time.time() - _FETCH["at"])
        return f"fetched {age} ago" if _FETCH["ok"] else f"fetch failed {age} ago — counted against the last fetch"


def read_crons() -> dict:
    root = ymir_root()
    if not root:
        raise DoorError("unconfigured", "GIMLE_YMIR_ROOT — the Ymir runtime that holds bin/time/nornir-cron-start.sh")
    door = os.path.join(root, "bin", "time", "nornir-cron-start.sh")
    if not os.path.isfile(door):
        raise DoorError("down", "bin/time/nornir-cron-start.sh is absent from the Ymir runtime")
    out = run_door(["bash", door, "--status"], timeout=20).strip()
    line = out.splitlines()[-1] if out else ""
    refused = re.search(r'"refused","([^"]*)"', out)
    if refused:
        raise DoorError("down", "the clock door refused: " + redact(refused.group(1))[:140])
    jobs = re.search(r"jobs=(\d+)", line)
    invalid = re.search(r"invalid=(\d+)", line)
    if not jobs:
        raise DoorError("down", "nornir-cron-start.sh --status answered without a job count")
    bad = int(invalid.group(1)) if invalid else 0
    running = line.split(":", 1)[-1].strip().split(" ")[0] if ":" in line else "unread"
    rows = [{"text": f"the clock is {running}", "meta": redact(line)[:140], "tone": "" if running == "running" else "red"},
            {"text": f"{bad} invalid cron lines", "meta": "declared but not runnable", "tone": "red" if bad else ""},
            {"text": "next run · last run · exit code", "meta": "not exposed by the door yet (plan 334 phase 1)",
             "tone": ""}]
    return {"number": int(jobs.group(1)), "unit": "cron jobs on this seat", "rows": rows,
            "note": "the door prints one line, not --json"}


def unconfigured(env_key: str, what: str):
    def reader() -> dict:
        raise DoorError("unconfigured", f"{env_key} — {what}")
    return reader


PANELS: dict[str, dict] = {
    "fleet":    {"title": "The fleet", "read": read_fleet, "every": 90, "depth": "glance"},
    "now":      {"title": "Now", "read": read_now, "every": 20, "depth": "glance"},
    "workers":  {"title": "Workers", "read": read_workers, "every": 30, "depth": "glance"},
    "drift":    {"title": "Drift", "read": read_drift, "every": 120, "depth": "glance"},
    "refusals": {"title": "Refusals", "every": 60, "depth": "glance",
                 "read": unconfigured("VALASKJALF_DOOR_REFUSALS",
                                      "a JSON door listing what the wards refused in 24 h (none exists yet)")},
    "unwired":  {"title": "Unwired", "every": 60, "depth": "glance",
                 "read": unconfigured("VALASKJALF_DOOR_UNWIRED",
                                      "a JSON door measuring every door and wire (none exists yet)")},
    "crons":    {"title": "Crons", "read": read_crons, "every": 120, "depth": "section"},
    "board":    {"title": "His board", "every": 120, "depth": "section",
                 "read": unconfigured("VALASKJALF_DOOR_BOARD", "a JSON door over the board (plan 334 phase 5)")},
    "mail":     {"title": "Mail", "every": 120, "depth": "section",
                 "read": unconfigured("VALASKJALF_DOOR_MAIL",
                                      "a JSON door over the mail lanes; mail state does not travel yet (plan 334 phase 5)")},
}


def read_panel(pid: str) -> dict:
    """One panel's reading: a declared JSON door wins over the built-in reader."""
    env_key = f"VALASKJALF_DOOR_{pid.upper()}"
    if os.environ.get(env_key, "").strip():
        return json_door(env_key)
    return PANELS[pid]["read"]()


# ── The cache: last good answer per panel, kept on disk so a restart shows `cached`, never blank ────
class Board:
    """Holds each panel's last good reading and last failure, and composes the four states."""

    def __init__(self, state_dir: str = ""):
        self.lock = threading.Lock()
        self.good: dict[str, dict] = {}
        self.fail: dict[str, dict] = {}
        self.last_ok: dict[str, bool] = {}
        self.path = os.path.join(state_dir, "cache.json") if state_dir else ""
        if self.path:
            try:
                with open(self.path, encoding="utf-8") as fh:
                    self.good = json.load(fh).get("good", {})
            except (OSError, ValueError):
                self.good = {}

    def refresh(self, pid: str) -> None:
        try:
            result = read_panel(pid)
        except DoorError as exc:
            with self.lock:
                self.fail[pid] = {"state": exc.state, "reason": exc.reason, "at": time.time()}
                self.last_ok[pid] = False
            return
        except Exception as exc:  # noqa: BLE001 — a reader's bug is a down panel, never a dead hall
            with self.lock:
                self.fail[pid] = {"state": "down", "reason": f"the reader failed ({exc.__class__.__name__})",
                                  "at": time.time()}
                self.last_ok[pid] = False
            return
        with self.lock:
            self.good[pid] = dict(result, measured=time.time())
            self.last_ok[pid] = True
            self.fail.pop(pid, None)
        self._save()

    def _save(self) -> None:
        if not self.path:
            return
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with self.lock:
                body = json.dumps({"good": self.good})
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(body)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def view(self, pid: str, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        meta = PANELS[pid]
        with self.lock:
            good, fail, ok = self.good.get(pid), self.fail.get(pid), self.last_ok.get(pid)
        base = {"id": pid, "title": meta["title"], "depth": meta["depth"]}
        if ok and good:
            return dict(base, state="live", **_shape(good, now), road="local")
        if fail and fail["state"] == "unconfigured":
            return dict(base, state="unconfigured", reason=fail["reason"], number=None, rows=[], total=0,
                        road="skip — unconfigured")
        if good:
            why = fail["reason"] if fail else "not read yet since the hall started"
            return dict(base, state="cached", reason=why, **_shape(good, now), road="local · cache")
        if fail:
            return dict(base, state="down", reason=fail["reason"], number=None, rows=[], total=0,
                        road="skip — down")
        return dict(base, state="down", reason="not read yet — the first reading is on its way", number=None,
                    rows=[], total=0, road="skip — waiting")


def _shape(good: dict, now: float) -> dict:
    measured = good.get("measured", now)
    return {"number": good.get("number"), "unit": good.get("unit", ""), "rows": good.get("rows", []),
            "total": len(good.get("rows", [])), "note": good.get("note", ""),
            "measured_at": _dt.datetime.fromtimestamp(measured, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "age": age_words(now - measured)}


# ── The morning sentence: composed from the counts, never typed ─────────────────────────────────────
def morning_sentence(views: dict[str, dict], name: str, hour: int) -> dict:
    greet = "Good morning" if 4 <= hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    who = f"{greet}, {name}." if name else f"{greet}."
    clauses: list[dict] = []
    glance = [v for v in views.values() if v["depth"] == "glance"]
    blind = [v for v in glance if v["state"] in ("down", "cached")]
    unset = [v for v in glance if v["state"] == "unconfigured"]
    if blind:   # a source that failed is said first, before any count it would have changed
        parts = [f"{v['title'].lower()} ({v['state']})" for v in blind]
        clauses.append({"text": f"The hall cannot see {len(parts)} panel{'s' if len(parts) != 1 else ''} live: "
                                f"{', '.join(parts)}; what follows is missing {'them' if len(parts) != 1 else 'it'}.",
                        "panel": blind[0]["id"], "tone": "amber"})
    if unset:
        names = ", ".join(v["title"].lower() for v in unset)
        clauses.append({"text": f"{len(unset)} panel{'s are' if len(unset) != 1 else ' is'} not wired yet ({names}).",
                        "panel": unset[0]["id"], "tone": ""})

    def rows_of(pid, tone):
        v = views.get(pid)
        if not v or v["state"] not in ("live", "cached"):
            return None
        return sum(1 for r in v["rows"] if r.get("tone") == tone)

    asks = rows_of("workers", "bronze")
    loud = rows_of("now", "bronze")
    need = (asks or 0) + (loud or 0)
    if need:
        bits = []
        if asks:
            bits.append(f"{asks} errand{'s' if asks != 1 else ''} asking")
        if loud:
            bits.append(f"{loud} loud wake{'s' if loud != 1 else ''}")
        clauses.append({"text": f"{need} thing{'s' if need != 1 else ''} need you ({', '.join(bits)}).",
                        "panel": "workers" if asks else "now", "tone": "bronze"})
    fleet = views.get("fleet")
    if fleet and fleet["state"] in ("live", "cached") and fleet["number"] is not None:
        silent = sum(1 for r in fleet["rows"] if r.get("tone") == "amber")
        text = f"{fleet['number']} seat{'s' if fleet['number'] != 1 else ''} hold an arm"
        if silent:
            text += f", {silent} {'are' if silent != 1 else 'is'} silent"
        clauses.append({"text": text + ".", "panel": "fleet", "tone": "amber" if silent else ""})
    workers = views.get("workers")
    if workers and workers["state"] in ("live", "cached") and workers["number"]:
        clauses.append({"text": f"{workers['number']} errand{'s' if workers['number'] != 1 else ''} not finished.",
                        "panel": "workers", "tone": ""})
    drift = views.get("drift")
    if drift and drift["state"] in ("live", "cached") and drift["number"]:
        clauses.append({"text": f"This seat is {drift['number']} behind main.", "panel": "drift", "tone": "amber"})
    if not clauses:
        clauses.append({"text": "Nothing needs you. A quiet night.", "panel": "", "tone": ""})
    return {"greeting": who, "clauses": clauses}


# ── The council: the git-carried room, read; asks grouped with their answers ────────────────────────
_ASK = re.compile(r"\[ask (ask-[0-9TZ]+-[0-9a-f]+)\]")
_ANSWER = re.compile(r"answers (ask-[0-9TZ]+-[0-9a-f]+)(?: \(asked by ([^)]+)\))?:\s*(.*)$", re.S)


def room_dir() -> str:
    env = os.environ.get("VALASKJALF_ROOM_DIR", "").strip()
    if env:
        return env
    home = ymir_home()
    return os.path.join(home, "hodd", "rooms", "the-fleet") if home else ""


def read_room(limit: int = 300) -> dict:
    path = room_dir()
    if not path:
        raise DoorError("unconfigured", "VALASKJALF_ROOM_DIR or YMIR_HOME — where the room's files live")
    if not os.path.isdir(path):
        raise DoorError("down", "the room's directory ($YMIR_HOME/hodd/rooms/the-fleet) is absent")
    lines = []
    for file in sorted(glob.glob(os.path.join(path, "*.jsonl"))):
        speaker_file = os.path.basename(file)[: -len(".jsonl")]
        try:
            with open(file, encoding="utf-8", errors="replace") as fh:
                for n, raw in enumerate(fh, 1):
                    try:
                        doc = json.loads(raw)
                    except ValueError:
                        continue
                    if not isinstance(doc, dict):
                        continue
                    lines.append(_room_line(doc, speaker_file, n))
        except OSError:
            continue
    lines.sort(key=lambda x: x["ts"] or "")
    asks: dict[str, dict] = {}
    for ln in lines:
        if ln["ask_id"]:
            asks[ln["ask_id"]] = {"ask_id": ln["ask_id"], "from": ln["from"], "ts": ln["ts"], "text": ln["text"],
                                  "answers": []}
    for ln in lines:
        if ln["answers"] and ln["answers"] in asks:
            asks[ln["answers"]]["answers"].append({"from": ln["from"], "ts": ln["ts"], "text": ln["text"],
                                                   "verdict": ln["verdict"]})
    answered = [a for a in asks.values() if a["answers"]]
    for a in answered:
        verdicts = {x["verdict"] for x in a["answers"] if x["verdict"]}
        a["differ"] = len(verdicts) > 1
    answered.sort(key=lambda a: a["ts"] or "", reverse=True)
    speakers = sorted({ln["from"] for ln in lines if ln["from"]})
    return {"lines": lines[-limit:], "count": len(lines), "asks": answered[:20], "speakers": speakers,
            "open_asks": sum(1 for a in asks.values() if not a["answers"])}


def _room_line(doc: dict, speaker_file: str, n: int) -> dict:
    text = redact(doc.get("text", ""))
    ask = _ASK.search(text)
    ans = _ANSWER.search(text)
    verdict = ""
    if ans:
        first = (ans.group(3) or "").strip().split(" ", 1)[0].lower().strip(".,;:")
        verdict = first if first in {"yes", "no", "agree", "agreed", "refuse", "refused", "approve", "deny"} else ""
    return {"id": f"{speaker_file}:{n}", "ts": str(doc.get("ts") or ""), "from": str(doc.get("from") or speaker_file),
            "machine": str(doc.get("machine") or doc.get("seat") or ""),
            "harness": str(doc.get("harness") or ""),
            "text": text, "reply_to": doc.get("reply_to"),
            "ask_id": ask.group(1) if ask and not ans else "", "answers": ans.group(1) if ans else "",
            "verdict": verdict, "mentions": re.findall(r"@([\wæœøåöäþðáéíóúý-]+)", text, re.I)}
