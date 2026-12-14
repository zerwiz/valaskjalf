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
import datetime as _dt_quiet
import shlex
import subprocess
from concurrent.futures import ThreadPoolExecutor, wait
import threading
import time
import urllib.request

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
_HOSTPORT = re.compile(r"\b[a-z][a-z0-9.-]*:\d{2,5}\b", re.I)   # a host name leads; a clock (13:51) is not an address
_HOMEPATH = re.compile(r"/(?:home|Users)/[^/\s]+")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")


def redact(text: str) -> str:
    """Strip what could locate a machine: addresses, full host names, ports, a home directory's owner."""
    text = str(text or "")
    text = _EMAIL.sub("‹mail›", text)
    text = _IPV4.sub("‹address›", text)
    text = _IPV6.sub("‹address›", text)
    text = _HOSTPORT.sub("‹address›", text)
    text = _FQDN.sub("‹host›", text)
    text = _PORT.sub("port ‹n›", text)
    text = _HOMEPATH.sub("~", text)
    return re.sub(r"‹address›:\d{2,5}\b", "‹address›", text)


def read_tail(path: str, tail_bytes: int) -> list[str]:
    """The last `tail_bytes` of a file as lines (the first, possibly cut, line dropped when the file is longer)."""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - tail_bytes))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    return lines[1:] if size > tail_bytes else lines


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


def here_name() -> str:
    return os.uname().nodename.split(".")[0]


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


ACT_TYPES = {"alarm", "wake", "seat", "errand", "cron", "pr", "mail", "door", "drift", "panel"}


def clean_door(doc, source: str) -> dict:
    """A door's JSON answer made safe for the page: every row redacted, its tone and act checked. One cleaner for
    every door that answers in this shape — a declared `VALASKJALF_DOOR_<ID>` and the watchtower's own doors alike."""
    if not isinstance(doc, dict) or not isinstance(doc.get("rows", []), list):
        raise DoorError("down", f"{source} answered JSON without a rows list")
    rows = []
    for r in doc.get("rows", []):
        if not isinstance(r, dict):
            continue
        row = {"text": redact(r.get("text", "")), "meta": redact(r.get("meta", "")),
               "tone": r.get("tone", "") if r.get("tone") in ("bronze", "amber", "red") else ""}
        if r.get("state") in ("held", "idle", "working", "silent", "asked-to-stop", "asleep", "unmeasured", "wip", "finished",
                              "off"):
            row["state"] = r["state"]
        act = r.get("act")
        if isinstance(act, dict) and act.get("type") in ACT_TYPES:     # what the row IS; acts.py validates every field
            row["act"] = {str(k)[:20]: (v if isinstance(v, (int, float, bool)) or v is None else redact(str(v))[:200])
                          for k, v in list(act.items())[:16]}
        rows.append(row)
    number = doc.get("number")
    out = {"number": number if isinstance(number, int) else len(rows),
           "unit": str(doc.get("unit", "")), "rows": rows, "note": f"read from {source}"}
    if isinstance(doc.get("counts"), dict):
        out["counts"] = {str(k): v for k, v in doc["counts"].items() if isinstance(v, int)}
    return out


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
    return clean_door(doc, env_key)


# ── The collector: every seat's door, asked over the road the fleet already has ──────────────────────
SEAT_DOOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seatdoor.py")
SEAT_STATES = ("held", "idle", "working", "silent", "asked-to-stop", "asleep")


def wip_limit() -> int:
    try:
        return max(1, int(os.environ.get("VALASKJALF_WIP_LIMIT", "3")))
    except ValueError:
        return 3


def fleet_registry() -> dict:
    """hosts{} from the home's fleet registry. Only seats with a road (`user` + `tailnet`) can be asked."""
    home = ymir_home()
    if not home:
        raise DoorError("unconfigured", "YMIR_HOME — the home holding $YMIR_HOME/hodd/data/fleet.json")
    path = os.path.join(home, "hodd", "data", "fleet.json")
    try:
        with open(path, encoding="utf-8") as fh:
            hosts = json.load(fh).get("hosts") or {}
    except OSError:
        raise DoorError("down", "the fleet registry ($YMIR_HOME/hodd/data/fleet.json) is absent in the home") from None
    except ValueError:
        raise DoorError("down", "the fleet registry is not valid JSON") from None
    return hosts if isinstance(hosts, dict) else {}


class Collector:
    """Asks every seat's door (seatdoor.py) and keeps each seat's last good answer.

    Here: the door runs in this process. Elsewhere: `ssh -o BatchMode=yes <user>@<tailnet> python3 -` with the
    door handed on stdin — fixed arguments, the same road arm-send.sh takes, and nothing the page shows ever
    becomes part of the command. A seat that does not answer is SILENT with its last good answer and its age,
    never a zero and never the ssh error text (which carries an address). A seat the registry marks `dark` is
    asked once an hour, not every cycle, and a seat whose road failed is asked again after 2, then 5, then every
    10 minutes."""

    BACKOFF = (120, 300, 600)

    def __init__(self):
        self.lock = threading.Lock()
        self.reading = threading.Lock()        # one collection at a time: a second reader takes its answer
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="valaskjalf-seat")
        self.failed: dict[str, dict] = {}      # seat → {"n": failures in a row, "until": epoch, "reason": …}
        self.here_stale = False
        self.here_at = 0.0
        self.good: dict[str, dict] = {}
        self.last: dict[str, dict] = {}
        self.asked: dict[str, float] = {}
        self.at = 0.0
        self.result: dict | None = None

    def _ask(self, name: str, host: dict, here: str) -> dict:
        timeout = float(os.environ.get("VALASKJALF_SEAT_TIMEOUT", "25"))
        if name == here:
            import importlib.util
            spec = importlib.util.spec_from_file_location("valaskjalf_seatdoor", SEAT_DOOR)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            doc = mod.report()
            doc["road"] = "local"
            return doc
        road = f"{host.get('user')}@{host.get('tailnet')}"
        with open(SEAT_DOOR, encoding="utf-8") as fh:
            src = fh.read()
        try:
            proc = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", road, "python3", "-"],
                                  input=src, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise DoorError("down", f"did not answer within {int(timeout)}s") from None
        except OSError:
            raise DoorError("down", "ssh could not be run on this machine") from None
        if proc.returncode == 255:
            raise DoorError("down", "its road did not open (ssh)")
        if proc.returncode != 0:
            raise DoorError("down", f"its door exited {proc.returncode}")
        try:
            doc = json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise DoorError("down", "its door answered, but not with JSON") from None
        doc["road"] = "door"
        return doc

    def stale_here(self) -> None:
        """This seat's records moved. Only this seat is read again; no road is opened for it."""
        self.here_stale = True

    def _reread_here(self, here: str) -> None:
        gap = float(os.environ.get("VALASKJALF_HERE_SECONDS", "10"))
        if not self.here_stale or time.time() - self.here_at < gap:
            return
        self.here_stale, self.here_at = False, time.time()
        try:
            doc = self._ask(here, {}, here)
        except Exception:  # noqa: BLE001 — the last answer stands until the next full read
            return
        with self.lock:
            self.good[here] = doc
            seats = [dict(s, doc=doc, answer="live") if s["machine"] == here else s for s in self.result["seats"]]
            self.result = dict(self.result, seats=seats)

    def read(self) -> dict:
        with self.reading:
            return self._read()

    def _read(self) -> dict:
        every = float(os.environ.get("VALASKJALF_COLLECT_SECONDS", "30"))
        if self.result and time.time() - self.at < every:
            self._reread_here(here_name())
            return self.result
        hosts = fleet_registry()
        here = os.uname().nodename.split(".")[0]
        names = [n for n, h in hosts.items() if isinstance(h, dict) and
                 (n == here or (h.get("user") and h.get("tailnet")))]
        if here not in names:
            names.append(here)
        now = time.time()
        seats: dict = {}

        def one(n):
            h = hosts.get(n) or {}
            dark = h.get("state") == "dark"
            if dark and n != here and now - self.asked.get(n, 0) < 3600:
                seats[n] = {"answer": "skip", "reason": "the registry marks it dark; asked once an hour"}
                return
            fail = self.failed.get(n)
            if fail and n != here and now < fail["until"]:
                seats[n] = {"answer": "silent", "reason": fail["reason"],
                            "retry": f"asked again in {age_words(fail['until'] - now)}"}
                return
            self.asked[n] = now
            try:
                doc = self._ask(n, h, here)
                with self.lock:
                    self.good[n] = doc
                self.failed.pop(n, None)
                seats[n] = {"answer": "live"}
                return
            except DoorError as exc:
                reason = exc.reason
            except Exception as exc:  # noqa: BLE001 — a seat's bug is a silent seat, never a dead hall
                reason = f"its answer could not be read ({exc.__class__.__name__})"
            seats[n] = {"answer": "silent", "reason": reason}
            if n != here:
                k = (fail or {}).get("n", 0)
                self.failed[n] = {"n": k + 1, "reason": reason,
                                  "until": time.time() + self.BACKOFF[min(k, len(self.BACKOFF) - 1)]}
                seats[n]["retry"] = f"asked again in {age_words(self.BACKOFF[min(k, len(self.BACKOFF) - 1)])}"

        wait([self.pool.submit(one, n) for n in names],
             timeout=2 * float(os.environ.get("VALASKJALF_SEAT_TIMEOUT", "25")) + 5)
        self.here_stale, self.here_at = False, time.time()
        out = []
        for n in sorted(names):
            got = seats.get(n) or {"answer": "silent", "reason": "the ask did not return"}
            with self.lock:
                good = self.good.get(n)
            out.append(dict(got, machine=n, dark=(hosts.get(n) or {}).get("state") == "dark", doc=good))
        result = {"seats": out, "measured": time.time()}
        with self.lock:
            self.result, self.at = result, time.time()
        return result


COLLECTOR = Collector()


def holder_row(seat: dict, now: float) -> dict:
    """One machine's arm holder as a panel row, in one of the five states (or `unmeasured`)."""
    n, doc = seat["machine"], seat.get("doc")
    if seat["answer"] == "skip" and not doc:
        return {"text": f"{n} — dark", "meta": f"silent · {seat['reason']}", "tone": "amber", "state": "silent",
                "machine": n, "act": {"type": "seat", "machine": n, "seat": "", "pane": "", "state": "silent"}}
    if seat["answer"] != "live":
        age = f"; last answer {age_words(now - doc['measured_epoch'])} ago" if doc else "; never answered"
        if seat.get("retry"):
            age += f"; {seat['retry']}"
        who = (doc or {}).get("holder") or {}
        road = f"road: ssh to {n}, as the fleet registry names it (bin/fleet/fleet-status.sh {n} says why)"
        return {"text": f"{n} — {who.get('seat') or 'unnamed'}", "meta": f"silent · {seat['reason']}{age} · {road}",
                "tone": "amber", "state": "silent", "machine": n, "seat": who.get("seat", ""),
                "act": {"type": "seat", "machine": n, "seat": who.get("seat", ""), "pane": who.get("pane", ""),
                        "state": "silent"}}
    h = doc.get("holder")
    if not h:
        why = "; ".join(doc.get("faults") or []) or "the seat answered without an arm"
        return {"text": f"{n} — unmeasured", "meta": redact(why)[:140], "tone": "amber", "state": "unmeasured",
                "machine": n, "act": {"type": "seat", "machine": n, "seat": "", "pane": "", "state": "unmeasured"}}
    tone = {"silent": "amber", "asked-to-stop": "bronze", "asleep": "red", "unmeasured": "amber"}.get(h["state"], "")
    return {"text": f"{n} — {h.get('seat') or 'unnamed'}", "meta": f"{h['state']} · {redact(h['why'])}",
            "tone": tone, "state": h["state"], "machine": n, "seat": h.get("seat", ""),
            "act": {"type": "seat", "machine": n, "seat": h.get("seat", ""), "pane": h.get("pane", ""),
                    "state": h["state"]}}


def read_seats_fleet() -> dict:
    """The fleet panel from the collector: one row per machine, its arm holder in one of five states."""
    col = COLLECTOR.read()
    now = time.time()
    rows = [holder_row(s, now) for s in col["seats"]]
    if not any(s["answer"] == "live" for s in col["seats"]):
        raise DoorError("down", "no seat's door answered this cycle")
    order = {"asked-to-stop": 0, "silent": 1, "asleep": 2, "unmeasured": 3, "working": 4, "idle": 5, "held": 6}
    rows.sort(key=lambda r: (order.get(r["state"], 9), r["text"]))
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in SEAT_STATES + ("unmeasured",)}
    held = sum(1 for r in rows if r["state"] in ("held", "idle", "working", "asked-to-stop"))
    roads = sorted({s["doc"].get("road", "?") for s in col["seats"] if s["answer"] == "live" and s.get("doc")})
    return {"number": held, "unit": "arm holders at the helm · " +
            " · ".join(f"{v} {k}" for k, v in counts.items() if v),
            "rows": rows, "counts": counts, "road": " + ".join(roads) or "door",
            "note": "read from each seat's door (seatdoor.py); local here, door over ssh elsewhere"}


def read_seats_workers() -> dict:
    """Every errand across the fleet, its state, and whether a finished one landed; WIP is held to a limit."""
    col = COLLECTOR.read()
    if not any(s["answer"] == "live" for s in col["seats"]):
        raise DoorError("down", "no seat's door answered this cycle")
    now, limit = time.time(), wip_limit()
    rows, live, over = [], 0, []
    for s in col["seats"]:
        doc = s.get("doc")
        if not doc:
            continue
        stale = "" if s["answer"] == "live" else f" (seat silent; as of {age_words(now - doc['measured_epoch'])} ago)"
        working = sum(1 for e in doc.get("errands", []) if e["state"] in ("working", "asked-to-stop"))
        if working > limit:
            over.append((s["machine"], working))
        for e in doc.get("errands", []):
            live += 1
            tone = {"asked-to-stop": "bronze", "asleep": "red", "unmeasured": "amber"}.get(e["state"], "")
            if stale:
                tone = "amber"
            rows.append({"text": f"{e['id']} — {e['state']}",
                         "meta": f"{s['machine']} · {e.get('harness') or 'harness unread'}"
                                 f"{' · ' + e['model'] if e.get('model') else ''} · {redact(e['why'])}{stale}",
                         "tone": tone, "state": e["state"], "machine": s["machine"],
                         "act": {"type": "errand", "id": e["id"], "machine": s["machine"], "pane": e.get("pane", ""),
                                 "state": e["state"], "word": e.get("word", ""),
                                 "asks": bool(e.get("question"))}})
        for e in doc.get("finished", []):
            if e.get("pushed") is False and e.get("status_epoch") and now - e["status_epoch"] < 86400:
                rows.append({"text": f"{e['id']} — done, not pushed",
                             "meta": f"{s['machine']} · {redact(e.get('line', ''))[:110]}",
                             "tone": "bronze", "state": "finished", "machine": s["machine"],
                             "act": {"type": "errand", "id": e["id"], "machine": s["machine"],
                                     "pane": e.get("pane", ""), "state": "finished", "word": e.get("word", "")}})
    for machine, n in over:
        rows.insert(0, {"text": f"{machine}: {n} working — over the WIP limit of {limit}",
                        "meta": "an arm holder does fast work only; more than this many errands at once is a queue",
                        "tone": "bronze", "state": "wip", "machine": machine})
    order = {"wip": 0, "asked-to-stop": 1, "finished": 2, "asleep": 3, "unmeasured": 4, "working": 5, "idle": 6}
    rows.sort(key=lambda r: order.get(r["state"], 9))
    counts = {k: sum(1 for r in rows if r["state"] == k) for k in SEAT_STATES + ("unmeasured",)}
    return {"number": live, "unit": "errands not finished · " + " · ".join(f"{v} {k}" for k, v in counts.items() if v),
            "rows": rows, "counts": counts, "wip": {"limit": limit, "over": [m for m, _ in over]},
            "road": " + ".join(sorted({s["doc"].get("road", "?") for s in col["seats"]
                                       if s["answer"] == "live" and s.get("doc")})) or "door",
            "note": f"every seat's errands, read from its own door; WIP limit {limit} per seat (VALASKJALF_WIP_LIMIT)"}


def with_fallback(primary, fallback, label: str):
    """The collector first; when no seat answers, the old local door — and the note says which road answered."""
    def reader() -> dict:
        try:
            return primary()
        except DoorError as first:
            doc = fallback()
            doc["note"] = f"{label} — the collector did not answer ({first.reason}); " + doc.get("note", "")
            doc["road"] = "local · fallback"
            return doc
    return reader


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
                     "meta": f"{age_words(now - mtime)} ago · {redact(line)[:110]}", "tone": tone,
                     "act": {"type": "errand", "id": errand, "machine": os.uname().nodename.split(".")[0],
                             "word": word, "state": word, "asks": word == "needs-decision"}})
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
         "tone": "amber" if behind else "", "act": {"type": "drift", "machine": here_name(), "behind": behind}},
        {"text": f"origin/main {head}", "meta": fetched, "tone": "amber" if "failed" in fetched else "",
         "act": {"type": "drift", "machine": here_name(), "behind": behind}},
    ]
    here = here_name()
    others = [s for s in (COLLECTOR.result or {}).get("seats", []) if s["machine"] != here]
    for seat in others:
        h = (seat.get("doc") or {}).get("holder") or {}
        name, theirs = seat["machine"], str(h.get("pin") or "")
        stale = "" if seat["answer"] == "live" else "seat silent, its last known pin · "
        count = None
        if re.fullmatch(r"[0-9a-f]{7,40}", theirs):
            try:
                count = int(run_door(["git", "-C", checkout, "rev-list", "--count", f"{theirs}..origin/main"],
                                     timeout=15).strip())
            except (DoorError, ValueError):
                count = None
        if count is None:
            why = (f"its pin {theirs[:12]} is not a commit this checkout knows" if theirs
                   else "it reported no pin")
            rows.append({"text": f"{name} — not checked", "meta": f"{stale}{why}", "tone": "amber",
                         "act": {"type": "panel", "panel": "fleet"}})
            continue
        rows.append({"text": f"{name} pin {theirs[:12]}", "meta": f"{stale}{count} behind origin/main",
                     "tone": "amber" if count or stale else "",
                     "act": {"type": "drift", "machine": name, "behind": count}})
    if not others:
        rows.append({"text": "the other seats", "meta": "not measured yet — the collector has not read them",
                     "tone": "", "act": {"type": "panel", "panel": "fleet"}})
    return {"number": behind, "unit": "commits behind origin/main, this seat", "rows": rows,
            "note": "every seat's pin counted here against the origin/main this hall fetched, never a seat's own count"}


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


def read_vexa() -> dict:
    """Vexa (meeting bots and transcription), only when it runs on this server. Another company's server is never
    asked; with no Vexa of our own the panel says it is owed, never red."""
    url = os.environ.get("VEXA_URL", "").strip().rstrip("/")
    if not url:
        raise DoorError("unconfigured", "VEXA_URL — owed: where Gimlé's own Vexa runs is not decided yet "
                                        "(plan 408, question 4)")
    if not re.match(r"^http://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$", url):
        raise DoorError("unconfigured", "VEXA_URL — owed: the hall reads only a Vexa on this server (loopback)")
    key = os.environ.get("VEXA_ADMIN_KEY", "").strip()
    if not key:
        raise DoorError("unconfigured", "VEXA_ADMIN_KEY — Vexa's admin key (in the vault, by name)")
    try:
        req = urllib.request.Request(url + "/health", headers={"X-API-Key": key})
        with urllib.request.urlopen(req, timeout=10) as r:
            doc = json.loads(r.read())
    except Exception as exc:  # noqa: BLE001
        raise DoorError("down", f"Vexa did not answer: {exc.__class__.__name__}") from None
    return {"number": doc.get("bots", 0) or 0,
            "unit": f"Vexa {doc.get('service', 'gateway')} · {doc.get('status', 'unknown')}",
            "rows": [{"text": f"Vexa {doc.get('status', 'unknown')}",
                      "meta": f"service {doc.get('service', '?')} · bots {doc.get('bots', 0)} · transcripts {doc.get('transcripts', 0)}",
                      "tone": "" if doc.get("status") == "ok" else "red",
                      "act": {"type": "vexa", "status": doc.get("status")}}],
            "note": "Vexa on the heart, read through its gateway (port 8056). Admin key from the vault."}


def unconfigured(env_key: str, what: str):
    def reader() -> dict:
        raise DoorError("unconfigured", f"{env_key} — {what}")
    return reader


def _wired(name):
    """A reader from wires.py, imported late so wires can import this module."""
    def reader():
        import wires
        return getattr(wires, name)()
    return reader


def _local_crons_fallback():
    return with_fallback(_wired("read_crons_fleet"), read_crons, "nornir-cron-start.sh --status here")()


# `sources` names what each panel is built from, so the watcher can re-read a panel the moment its source changes.
PANELS: dict[str, dict] = {
    "fleet":    {"title": "The fleet", "every": 30, "depth": "glance", "sources": ["fleet", "seats"],
                 "read": with_fallback(read_seats_fleet, read_fleet, "arm-send.sh --who")},
    "now":      {"title": "Now", "every": 20, "depth": "glance", "sources": ["wakes", "runes"],
                 "read": _wired("read_now")},
    "workers":  {"title": "Workers", "every": 30, "depth": "glance", "sources": ["status", "seats"],
                 "read": with_fallback(read_seats_workers, read_workers, "state/*.status here")},
    "mail":     {"title": "Mail", "every": 120, "depth": "glance", "sources": ["mail"], "read": _wired("read_mail")},
    "work":     {"title": "Work", "every": 60, "depth": "glance", "sources": ["claims"], "read": _wired("read_work")},
    "vexa":     {"title": "Vexa", "every": 60, "depth": "glance", "sources": ["vexa"], "read": read_vexa},
    "prs":      {"title": "Pull requests", "every": 60, "depth": "glance", "sources": [], "read": _wired("read_prs")},
    "drift":    {"title": "Drift", "read": read_drift, "every": 120, "depth": "glance", "sources": ["seats"]},
    "repeats":  {"title": "Repeats", "every": 60, "depth": "section", "sources": ["runes"],
                 "read": _wired("read_repeats")},
    "refusals": {"title": "Refusals", "every": 60, "depth": "section", "sources": ["runes"],
                 "read": _wired("read_refusals")},
    "unwired":  {"title": "Doors", "every": 300, "depth": "section", "sources": [], "read": _wired("read_doors")},
    "services": {"title": "Services", "every": 60, "depth": "section", "sources": [], "read": _wired("read_services")},
    "crons":    {"title": "Crons", "every": 120, "depth": "section", "sources": ["seats"],
                 "read": _local_crons_fallback},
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
        self.sig: dict[str, str] = {}
        self.listeners: list = []          # f(pid, changed: bool) — the event stream listens here
        self.slow: dict[str, int] = {}      # pid → timeouts in a row: a door that hangs is asked less often
        self.path = os.path.join(state_dir, "cache.json") if state_dir else ""
        if self.path:
            try:
                with open(self.path, encoding="utf-8") as fh:
                    self.good = json.load(fh).get("good", {})
            except (OSError, ValueError):
                self.good = {}

    def refresh(self, pid: str) -> None:
        self._read(pid)
        view = self.view(pid)
        sig = json.dumps({k: view.get(k) for k in ("state", "number", "unit", "rows", "reason", "road")},
                         sort_keys=True, default=str)
        changed = sig != self.sig.get(pid)
        self.sig[pid] = sig
        for fn in list(self.listeners):
            try:
                fn(pid, changed)
            except Exception:  # noqa: BLE001 — a listener's fault never stops a reading
                pass

    def _read(self, pid: str) -> None:
        try:
            result = read_panel(pid)
        except DoorError as exc:
            reason, retry = exc.reason, None
            with self.lock:
                if "did not answer within" in reason:
                    # a door that hangs costs its whole timeout every turn (claim.sh: 3 s of CPU, 30 s, each minute):
                    # it is asked again after 2, 4, 8 … times its clock, at most every 10 minutes
                    n = self.slow[pid] = self.slow.get(pid, 0) + 1
                    wait = min(600.0, PANELS[pid]["every"] * 2 ** n)
                    retry = time.time() + wait
                    reason += f"; asked again in {age_words(wait)}"
                else:
                    self.slow.pop(pid, None)
                self.fail[pid] = {"state": exc.state, "reason": reason, "at": time.time(), "retry_at": retry}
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
            self.slow.pop(pid, None)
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
            return _put_away(pid, dict(base, state="live", **_shape(good, now), road=good.get("road") or "local"))
        if fail and fail["state"] == "unconfigured":
            return dict(base, state="unconfigured", reason=fail["reason"], number=None, rows=[], total=0,
                        road="skip — unconfigured")
        if good:
            why = fail["reason"] if fail else "not read yet since the hall started"
            return _put_away(pid, dict(base, state="cached", reason=why, **_shape(good, now),
                                       road=(good.get("road") or "local") + " · cache"))
        if fail:
            return dict(base, state="down", reason=fail["reason"], number=None, rows=[], total=0,
                        road="skip — down")
        return dict(base, state="down", reason="not read yet — the first reading is on its way", number=None,
                    rows=[], total=0, road="skip — waiting")


def _put_away(pid: str, view: dict) -> dict:
    """Give every row a `ref` (its words, numbers taken out) and leave out the rows he acknowledged or silenced
    (the same Runes the alarms use). Mail has its own Done; the alarm panels already leave their muted keys out."""
    if pid == "mail":
        return view
    import wires
    try:
        gone = wires.muted()
    except DoorError:
        gone = {}
    keep, hidden, counted = [], 0, 0
    for r in view["rows"]:
        r = dict(r, ref=wires.alarm_key(f"row {pid} {r.get('text', '')}"))
        if r["ref"] in gone:
            hidden += 1
            counted += 1 if r.get("tone") in ("red", "amber", "bronze") else 0
            continue
        keep.append(r)
    view["rows"] = keep
    if hidden:
        if isinstance(view.get("number"), int):
            view["number"] = max(0, view["number"] - counted)
        view["unit"] = f"{view.get('unit', '')} · {hidden} put away by you"
    return view


def _shape(good: dict, now: float) -> dict:
    measured = good.get("measured", now)
    return {"number": good.get("number"), "unit": good.get("unit", ""), "rows": good.get("rows", []),
            "counts": good.get("counts"), "wip": good.get("wip"),
            "states": good.get("states"), "members": good.get("members"),
            "pulled_at": good.get("pulled_at"),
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

    def num(pid):
        v = views.get(pid)
        return v["number"] if v and v["state"] in ("live", "cached") and isinstance(v.get("number"), int) else 0

    wv = views.get("workers")
    wrows = wv["rows"] if wv and wv["state"] in ("live", "cached") else []
    stops = sum(1 for r in wrows if r.get("state") == "asked-to-stop")
    unpushed = sum(1 for r in wrows if r.get("state") == "finished")
    wip_over = [r for r in wrows if r.get("state") == "wip"]
    loud = num("now")
    asks = sum(1 for r in wrows if r.get("tone") == "bronze" and not r.get("state")) + \
        sum(1 for r in wrows if (r.get("act") or {}).get("asks") and r.get("state"))
    mail = num("mail")
    pv = views.get("prs")
    prows = pv["rows"] if pv and pv["state"] in ("live", "cached") else []
    ready = sum(1 for r in prows if r.get("tone") == "bronze")
    broken = sum(1 for r in prows if r.get("tone") == "red")
    need = asks + loud + stops + unpushed + len(wip_over) + mail + ready
    if need:
        bits, first = [], ""
        for n, word, pid in ((loud, f"loud alarm{'s' if loud != 1 else ''}", "now"),
                             (mail, f"mail{'s' if mail != 1 else ''} waiting on you", "mail"),
                             (ready, f"PR{'s' if ready != 1 else ''} green and approved, waiting for your merge", "prs"),
                             (asks, f"errand{'s' if asks != 1 else ''} asking", "workers"),
                             (stops, "asked to stop and still working", "workers"),
                             (unpushed, "done but not pushed", "workers")):
            if n:
                bits.append(f"{n} {word}")
                first = first or pid
        if wip_over:
            bits.append("over the WIP limit on " + ", ".join(r.get("machine", "?") for r in wip_over))
            first = first or "workers"
        clauses.append({"text": f"{need} thing{'s' if need != 1 else ''} need you: {', '.join(bits)}.",
                        "panel": first, "tone": "bronze"})
    if broken:
        clauses.append({"text": f"{broken} pull request{'s have' if broken != 1 else ' has'} a red gate.",
                        "panel": "prs", "tone": "red"})
    fleet = views.get("fleet")
    if fleet and fleet["state"] in ("live", "cached") and fleet.get("counts"):
        c = fleet["counts"]
        parts = [f"{c[k]} {k}" for k in ("working", "idle", "held") if c.get(k)]
        hard = [f"{c[k]} {'are' if c[k] != 1 else 'is'} {k}" for k in ("silent", "asleep") if c.get(k)]
        text = (", ".join(parts) or "no seat at the helm") + (" at the helm" if parts else "")
        if c.get("unmeasured"):
            hard.append(f"{c['unmeasured']} cannot be measured")
        if hard:
            text += ", " + (", ".join(hard[:-1]) + " and " + hard[-1] if len(hard) > 1 else hard[0])
        clauses.append({"text": text[0].upper() + text[1:] + ".", "panel": "fleet",
                        "tone": "amber" if hard else ""})
    elif fleet and fleet["state"] in ("live", "cached") and fleet["number"] is not None:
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


_UPSTREAM: dict = {}


def room_upstream(path: str) -> dict:
    """speaker file → its raw lines on origin/main. A seat's answer is pushed there; this machine's tree may be
    behind it (its own logs stand in the way of a merge), and the room must not wait for that. Read-only, and
    re-read only when origin/main moved."""
    def git(*args: str) -> str:
        p = subprocess.run(["git", "-C", path, *args], capture_output=True, timeout=15, stdin=subprocess.DEVNULL)
        if p.returncode != 0:
            raise OSError("git")
        return p.stdout.decode("utf-8", "replace")
    try:
        sha = git("rev-parse", "--verify", "-q", "refs/remotes/origin/main").strip()
        hit = _UPSTREAM.get(path)
        if hit and hit[0] == sha:
            return hit[1]
        files = {}
        for name in git("ls-tree", "--name-only", sha, "./").splitlines():
            if name.endswith(".jsonl") and "/" not in name:
                files[name] = git("show", f"{sha}:./{name}").split("\n")
        _UPSTREAM[path] = (sha, files)
        return files
    except (OSError, subprocess.TimeoutExpired):
        return {}                                    # not a clone, or no origin: this machine's files are the room


_ROOM: dict = {"key": None, "out": None}
_ROOM_LOCK = threading.Lock()


def _room_key(path: str, limit: int) -> tuple:
    """What the room's reading depends on: each speaker file, the fetched origin/main (its ref, by stat, so no git
    runs to learn it has not moved), the quiet settings, and the minute (the quiet speakers fade by the clock)."""
    marks = []
    for f in sorted(glob.glob(os.path.join(path, "*.jsonl"))):
        try:
            st = os.stat(f)
            marks.append((f, st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    refs = []
    d = path
    while d and d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, ".git")):
            for ref in (os.path.join(d, ".git", "refs", "remotes", "origin", "main"), os.path.join(d, ".git", "packed-refs")):
                try:
                    st = os.stat(ref)
                    refs.append((st.st_mtime_ns, st.st_size))
                except OSError:
                    refs.append(None)
            break
        d = os.path.dirname(d)                       # not in a clone: there is no origin/main to follow
    return (path, limit, tuple(marks), tuple(refs), int(time.time() // 60),
            os.environ.get("VALASKJALF_ROOM_QUIET", ""), os.environ.get("VALASKJALF_ROOM_QUIET_HOURS", ""))


def read_room(limit: int = 300) -> dict:
    """The council's lines and asks. Read again only when a speaker file or origin/main moved, or the minute turned.
    Measured with a page open (plan 408 D): every panel change re-read the room for the morning sentence, and that
    was half of the hall's own CPU."""
    path = room_dir()
    if not path:
        raise DoorError("unconfigured", "VALASKJALF_ROOM_DIR or YMIR_HOME — where the room's files live")
    if not os.path.isdir(path):
        raise DoorError("down", "the room's directory ($YMIR_HOME/hodd/rooms/the-fleet) is absent")
    key = _room_key(path, limit)
    with _ROOM_LOCK:
        if _ROOM["key"] == key:
            return _ROOM["out"]
    out = _read_room(path, limit)
    with _ROOM_LOCK:
        _ROOM.update(key=key, out=out)
    return out


def _read_room(path: str, limit: int) -> dict:
    lines = []
    local = {os.path.basename(f) for f in glob.glob(os.path.join(path, "*.jsonl"))}
    upstream = room_upstream(path)
    for name in sorted(local | set(upstream)):
        speaker_file = name[: -len(".jsonl")]
        raws: list[str] = []
        if name in local:
            try:
                with open(os.path.join(path, name), encoding="utf-8", errors="replace") as fh:
                    raws = fh.read().split("\n")
            except OSError:
                pass
        seen = set(raws)
        raws += [r for r in upstream.get(name, []) if r not in seen]
        for n, raw in enumerate(raws, 1):
            try:
                doc = json.loads(raw)
            except ValueError:
                continue
            if isinstance(doc, dict):
                lines.append(_room_line(doc, speaker_file, n))
    lines.sort(key=lambda x: x["ts"] or "")
    # the quiet speakers (machine chatter, e.g. review-watch's 'asks the lock owner'): shown only while fresh, and their
    # asks never count as his open asks (2026-11-22, the Allfather: 565 stale lines buried the room)
    quiet = {q.strip() for q in os.environ.get("VALASKJALF_ROOM_QUIET", "review-watch").split(",") if q.strip()}
    hours = float(os.environ.get("VALASKJALF_ROOM_QUIET_HOURS", "6") or 6)
    cut = (_dt_quiet.datetime.now(_dt_quiet.timezone.utc) - _dt_quiet.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    folded = sum(1 for ln in lines if ln["from"] in quiet and (ln["ts"] or "") < cut)
    lines = [ln for ln in lines if not (ln["from"] in quiet and (ln["ts"] or "") < cut)]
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
            "open_asks": sum(1 for a in asks.values() if not a["answers"] and a["from"] not in quiet), "folded": folded}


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
            "text": text, "reply_to": doc.get("reply_to"), "person": bool(doc.get("person")),
            "ask_id": ask.group(1) if ask and not ans else "", "answers": ans.group(1) if ans else "",
            "verdict": verdict, "mentions": re.findall(r"@([\wæœøåöäþðáéíóúý-]+)", text, re.I)}
