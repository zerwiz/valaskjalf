#!/usr/bin/env python3
"""seatdoor.py — one seat's honest report for Valaskjálf: who holds the arm, every errand, and the state of each.

    python3 seatdoor.py            # on the seat itself
    ssh <seat> python3 - < seatdoor.py   # how the collector asks a seat that does not carry Gimlé

It is a DOOR, not a collector: it runs on the seat it reports, reads only the doors that already answer there,
writes nothing, takes no arguments that reach a shell, and prints ONE JSON document. It needs Python 3 and
nothing else, so a seat with no Gimlé checkout can still answer (the script is handed to it on stdin).

What it reads, all on the seat:

  rodd-arm.sh who                      the arm lease: holder, heartbeat age (bin/voice/ in the Ymir runtime)
  <state>/.arm.pane                    the pane the arm holder declared
  herdr agent list                     every pane and its agent_status (working · idle · done · blocked)
  <state>/*.meta + <state>/*.status    every errand: its pane, harness, model, launch, and its last status word
  <state>/fleet/messages.jsonl         the lines sent to panes — where a stop ask is found
  <state>/.wake-queue                  the arm holder's queue — its length, its oldest line, stop asks to it

The arm is what `rodd-arm.sh who` says it is. A holder whose session is not a herdr pane is `held`.

Every seat — the arm holder and each errand — is in one of these states (plan 334, its appended panel 2 and the
appended *asleep*):

  held            the arm is held and its heartbeat is fresh, by a session with no herdr pane (holder only)
  idle            the session is open and not in a turn (herdr idle or done)
  working         the session is in a turn (herdr working)
  silent          the seat's heartbeat is stale, or the seat did not answer at all (the collector says that one)
  asked-to-stop   a stop was asked after the turn began, and it is still working
  asleep          the session has closed with its errand unfinished (no pane, or no live arm lease)

A seat whose pane cannot be found is `unmeasured`, never guessed into one of the five. A finished errand is not
a seat; it is reported under `finished` with whether it says it was pushed. A failed read is a fault named in
`faults`, never a zero.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import socket
import subprocess
import time

TERMINAL = {"done", "failed", "resolved", "abandoned"}
STATES = ("idle", "working", "silent", "asked-to-stop", "asleep")
# A stop ask is a line whose own words ask the receiver to stop; "do not stop" and "non-stop" are not asks.
STOP = re.compile(r"(?<![\w-])(?:please\s+)?(?:stop(?:\s+(?:now|work|working|the\s+errand|what\s+you\s+are\s+doing))?|halt|stand\s+down)"
                  r"(?![\w-])", re.I)
NOT_STOP = re.compile(r"\b(?:do\s+not|don't|never|without|no\s+need\s+to)\s+(?:\w+\s+){0,2}stop", re.I)


def env_float(key: str, default: float) -> float:
    try:
        return float(os.environ.get(key, "") or default)
    except ValueError:
        return default


def home() -> str:
    env = os.environ.get("YMIR_HOME", "").strip()
    if env:
        return env
    default = os.path.join(os.path.expanduser("~"), "Documents", "ymirhome")
    return default if os.path.isdir(default) else ""


def runtime() -> str:
    for root in (os.environ.get("YMIR_RUNTIME_DIR", "").strip(), os.path.join(os.path.expanduser("~"), "ymir-runtime"),
                 os.path.join(os.path.expanduser("~"), "ymir")):
        if root and os.path.isfile(os.path.join(root, "bin", "voice", "rodd-arm.sh")):
            return root
    return ""


_HOMEPATH = re.compile(r"/(?:home|Users)/[^/\s]+")
_IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_FQDN = re.compile(r"\b(?:[a-z0-9-]+\.){2,}[a-z]{2,}\b", re.I)


def scrub(text: str) -> str:
    """No address leaves the seat: home owners, addresses and full host names are cut before printing."""
    text = _HOMEPATH.sub("~", str(text or ""))
    text = _IPV4.sub("‹address›", text)
    return _FQDN.sub("‹host›", text)


def run(argv: list[str], timeout: float = 15, both: bool = False) -> tuple[int, str]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return p.returncode, (p.stdout + p.stderr) if both else p.stdout
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, ""
    except OSError:
        return 126, ""


# ── the doors ─────────────────────────────────────────────────────────────────────────────────────────────
def herdr_panes(faults: list) -> dict | None:
    """pane id → {status, agent, title}. None when herdr cannot be read (a fault, not an empty seat)."""
    exe = shutil.which("herdr") or next((p for p in (os.path.join(os.path.expanduser("~"), ".local", "bin", "herdr"), "/usr/bin/herdr",
                                                      "/usr/local/bin/herdr") if os.path.isfile(p)), "")
    if not exe:
        faults.append("herdr is not installed on this seat — pane states are not measured here")
        return None
    rc, out = run([exe, "agent", "list"], timeout=10)
    if rc != 0:
        faults.append(f"herdr agent list exited {rc}")
        return None
    try:
        agents = (json.loads(out).get("result") or {}).get("agents") or []
    except ValueError:
        faults.append("herdr agent list answered, but not with JSON")
        return None
    return {a.get("pane_id", ""): {"status": a.get("agent_status", ""), "agent": a.get("agent", ""),
                                   "tab": a.get("tab_id", ""), "title": a.get("terminal_title_stripped", "")}
            for a in agents if a.get("pane_id")}


def herdr_seats(state: str) -> dict:
    """tab id → errand id, from <state>/herdr-seats (written by herdr-run.sh: a `<tab>\t<errand>` line, then the
    brief). The last line for a tab wins, because herdr reuses tab ids."""
    seats = {}
    for ln in read_lines(os.path.join(state, "herdr-seats"), 4 << 20):
        m = re.match(r"^(w[A-Za-z0-9]+:t[A-Za-z0-9]+)\t([A-Za-z0-9._-]+)$", ln)
        if m:
            seats[m.group(1)] = m.group(2)
    return seats


def parse_toon_row(text: str) -> dict:
    """`name[1]{a,b,c}:` then one quoted CSV row — the shape rodd-arm.sh who prints."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return {}
    m = re.search(r"\{([^}]*)\}", lines[0])
    if not m:
        return {}
    keys = m.group(1).split(",")
    vals = re.findall(r'"((?:[^"\\]|\\.)*)"', lines[1])
    return dict(zip(keys, vals))


def arm_lease(root: str, faults: list) -> dict:
    """The arm as rodd-arm.sh who resolves it. {held: bool, ...}; vacant is a fact, a failed door is a fault."""
    if not root:
        faults.append("the Ymir runtime (bin/voice/rodd-arm.sh) is not on this seat")
        return {"held": None}
    rc, out = run(["bash", os.path.join(root, "bin", "voice", "rodd-arm.sh"), "who"], timeout=20)
    if rc == 3:
        return {"held": False}
    if rc != 0:
        faults.append(f"rodd-arm.sh who exited {rc}")
        return {"held": None}
    row = parse_toon_row(out)
    if not row:
        faults.append("rodd-arm.sh who answered in a shape this door does not read")
        return {"held": None}
    try:
        hb = float(row.get("heartbeat_age_s", ""))
    except ValueError:
        hb = None
    return {"held": True, "seat": row.get("seat", ""), "role": row.get("role", ""),
            "heartbeat_age_s": hb, "pin": row.get("pin", ""), "behind": row.get("behind", "")}


def read_lines(path: str, tail_bytes: int = 262144) -> list[str]:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - tail_bytes))
            return fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []


def messages(state: str) -> list[dict]:
    out = []
    for raw in read_lines(os.path.join(state, "fleet", "messages.jsonl")):
        try:
            doc = json.loads(raw)
        except ValueError:
            continue
        if isinstance(doc, dict):
            out.append(doc)
    return out


def is_stop(text: str) -> bool:
    head = str(text or "")[:400]
    return bool(STOP.search(head)) and not NOT_STOP.search(head)


def wake_queue(state: str) -> dict:
    path = os.path.join(state, ".wake-queue")
    if not os.path.isfile(path):
        return {"read": False}
    lines = [ln for ln in read_lines(path, 1 << 20) if ln.strip()]
    stamps, stops = [], []
    for ln in lines:
        ts = None
        m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})Z?\s", ln)
        if m:
            ts = time.mktime(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S")) - time.timezone
        elif re.match(r"^\d{9,}\t", ln):
            ts = float(ln.split("\t", 1)[0])
        if ts:
            stamps.append(ts)
            body = ln.split("\t")[-1] if "\t" in ln else ln
            if "arm holder" in body and is_stop(body.split(":", 1)[-1]):
                stops.append(ts)
    return {"read": True, "length": len(lines), "oldest_epoch": min(stamps) if stamps else None,
            "stop_asks": sorted(stops)[-3:]}


def last_status(path: str) -> tuple[str, str, float]:
    lines = [ln for ln in read_lines(path, 8192) if ln.strip()]
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = 0.0
    for ln in reversed(lines):
        m = re.match(r"^\s*([a-z-]+):\s*(.*)$", ln)
        if m:
            return m.group(1), m.group(2), mtime
    return "", lines[-1] if lines else "", mtime


def has_report(h: str, eid: str) -> bool:
    return bool(h) and os.path.isfile(os.path.join(h, "state", "eindri-reports", eid + ".md"))


def read_meta(path: str) -> dict:
    meta = {}
    for ln in read_lines(path, 16384):
        k, sep, v = ln.partition("=")
        if sep and re.match(r"^[a-z_]+$", k):
            meta[k] = v
    return meta


def cron_status(root: str, state: str) -> dict:
    """The seat's clock: nornir-cron-start.sh --status (one line), and the last runs its cron.log names."""
    out: dict = {"state": "unread", "jobs": None, "invalid": 0, "last": [], "tail": []}
    if root:
        rc, text = run(["bash", os.path.join(root, "bin", "time", "nornir-cron-start.sh"), "--status"], timeout=20, both=True)
        line = (text.strip().splitlines() or [""])[-1]
        refused = re.search(r'"refused","([^"]*)"', text)
        if refused:
            out.update(state="refused", why=scrub(refused.group(1))[:160])
        elif line.startswith("cron:"):
            out["state"] = line.split(":", 1)[1].strip().split(" ")[0]
            m = re.search(r"jobs=(\d+)", line)
            out["jobs"] = int(m.group(1)) if m else None
            m = re.search(r"invalid=(\d+)", line)
            out["invalid"] = int(m.group(1)) if m else 0
        else:
            out.update(state="unread", why=f"nornir-cron-start.sh --status exited {rc}")
    else:
        out["why"] = "no Ymir runtime on this seat"
    lines = read_lines(os.path.join(state, "cron.log"), 131072)
    runs = []
    for i, ln in enumerate(lines):
        m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})Z?\s+cron run:\s+(\S+)", ln)
        if m:
            ep = time.mktime(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S")) - time.timezone
            after = " ".join(lines[i + 1:i + 6]).lower()
            mark = "said failed" if re.search(r"\bfail(ed|ure)?\b|exit(ed)? [1-9]|traceback", after) else ""
            runs.append({"job": os.path.basename(m.group(2)), "epoch": ep, "mark": mark})
        elif re.match(r"^\d{4}-\d{2}-\d{2}T.*cron retired", ln):
            out["retired"] = scrub(ln)[:160]
    out["last"] = runs[-8:]
    out["tail"] = [scrub(x)[:200] for x in lines[-40:]]
    return out


# ── the five states ───────────────────────────────────────────────────────────────────────────────────────
def classify(pane: dict | None, panes_read: bool, *, finished: bool = False, stop_after: float | None = None,
             turn_began: float | None = None, heartbeat_age: float | None = None, silent_after: float = 300,
             holder: bool = False, lease_held: bool | None = True) -> tuple[str, str]:
    """(state, why) for one seat. Pure: every input is a measured value, so the rules can be tested.

    Order matters, and is the order of honesty: a seat that is gone is asleep before it is anything else; a
    holder whose heartbeat is stale is silent before a stale pane reading can call it idle; a stop asked
    while it still works is said before plain working."""
    if finished:
        return "finished", "the errand's last status word is terminal"
    if holder and lease_held is False:
        return "asleep", "no live session holds the arm on this seat"
    if holder and heartbeat_age is not None and heartbeat_age > silent_after:
        return "silent", f"the arm's heartbeat is {int(heartbeat_age)}s old (silent after {int(silent_after)}s)"
    if holder and lease_held and (not panes_read or pane is None):
        # the lease is the proof (rodd-arm.sh who). A holder outside herdr has no pane to find, and is still there
        beat = f", heartbeat {int(heartbeat_age)}s ago" if heartbeat_age is not None else ""
        return "held", f"holds the arm outside herdr{beat}; whether it is in a turn is not measured"
    if not panes_read:
        return "unmeasured", "the pane backend could not be read on this seat"
    if pane is None:
        if holder:
            return "unmeasured", "the arm holder's pane is not among the open panes, and its lease was not read"
        return "asleep", "its pane is closed and the errand is not finished"
    status = pane.get("status", "")
    if status == "working":
        if stop_after and (turn_began is None or stop_after >= turn_began):
            return "asked-to-stop", "asked to stop at " + time.strftime("%H:%M", time.gmtime(stop_after)) + \
                   " UTC, still working"
        return "working", "the session is in a turn"
    if status in ("idle", "done", "blocked"):
        return "idle", "the session is open and not in a turn" + (" (blocked on a prompt)" if status == "blocked" else "")
    return "unmeasured", f"the pane reports a state this door does not know ({status or 'none'})"


def report() -> dict:
    faults: list[str] = []
    now = time.time()
    h = home()
    state = os.environ.get("YMIR_STATE_DIR", "").strip() or (os.path.join(h, "state") if h else "")
    machine = socket.gethostname().split(".")[0]
    doc: dict = {"door": "valaskjalf-seatdoor/1", "machine": machine, "measured_epoch": now, "road": "local",
                 "holder": None, "errands": [], "finished": [], "queue": {"read": False},
                 "panes": None, "faults": faults}
    if not state or not os.path.isdir(state):
        faults.append("the home's state directory is not on this seat (YMIR_HOME)")
        return doc
    silent_after = env_float("VALASKJALF_SILENT_SECONDS", 300)
    window = env_float("VALASKJALF_WORKERS_HOURS", 72) * 3600
    stop_window = env_float("VALASKJALF_STOP_HOURS", 6) * 3600

    panes = herdr_panes(faults)
    panes_read = panes is not None
    panes = panes or {}
    doc["panes"] = {"total": len(panes), "working": sum(1 for p in panes.values() if p["status"] == "working")} \
        if panes_read else None
    msgs = messages(state)
    stops_to: dict[str, float] = {}
    for m in msgs:
        try:
            ep = float(m.get("epoch") or 0)
        except (TypeError, ValueError):
            continue
        if now - ep <= stop_window and is_stop(m.get("text", "")):
            stops_to[str(m.get("to", ""))] = max(ep, stops_to.get(str(m.get("to", "")), 0))
    queue = wake_queue(state)
    doc["queue"] = {k: queue.get(k) for k in ("read", "length", "oldest_epoch")}

    doc["cron"] = cron_status(runtime(), state)

    # the arm holder
    lease = arm_lease(runtime(), faults)
    if lease.get("held") is not None:
        pane_id = ""
        try:
            with open(os.path.join(state, ".arm.pane"), encoding="utf-8") as fh:
                pane_id = fh.read().strip()
        except OSError:
            pass
        pane_road = ".arm.pane"
        if pane_id not in panes:
            # the arm's declared pane is gone; the helm names its own pane in every line it sends
            for m in reversed(msgs):
                f = str(m.get("from", ""))
                hit = re.search(r"\(the helm\).*herdr pane (\S+)", f)
                if hit and (not m.get("machine") or m.get("machine") == machine) and hit.group(1) in panes:
                    pane_id, pane_road = hit.group(1), "the helm's own stamp in the message log"
                    break
        stop_q = [s for s in queue.get("stop_asks") or [] if now - s <= stop_window]
        stop_at = max([stops_to.get(pane_id, 0)] + stop_q) or None
        st, why = classify(panes.get(pane_id) if pane_id else None, panes_read, holder=True,
                           lease_held=lease["held"], heartbeat_age=lease.get("heartbeat_age_s"),
                           silent_after=silent_after, stop_after=stop_at)
        doc["holder"] = {"seat": lease.get("seat") or "", "role": lease.get("role") or "", "state": st, "why": why,
                         "pane": pane_id if pane_id in panes else "", "pane_road": pane_road if pane_id in panes else "",
                         "heartbeat_age_s": lease.get("heartbeat_age_s"), "pin": lease.get("pin", ""),
                         "behind": lease.get("behind", "")}

    # every errand of the window
    for meta_path in glob.glob(os.path.join(state, "*.meta")):
        eid = os.path.basename(meta_path)[: -len(".meta")]
        status_path = os.path.join(state, eid + ".status")
        if not os.path.isfile(status_path):
            continue
        word, line, mtime = last_status(status_path)
        meta = read_meta(meta_path)
        try:
            launched = float(meta.get("launched", "") or 0)
        except ValueError:
            launched = 0.0
        if now - max(mtime, launched) > window:
            continue
        pane_id = meta.get("seat_pane") or meta.get("window") or ""
        backend = meta.get("backend", "")
        finished = word in TERMINAL or has_report(h, eid)
        if backend and backend != "herdr" and not finished:
            st, why = "unmeasured", f"seated on {backend}, which this door does not read"
        else:
            st, why = classify(panes.get(pane_id) if pane_id else None, panes_read, finished=finished,
                               stop_after=stops_to.get(pane_id), turn_began=launched or None)
        row = {"id": eid, "state": st, "why": why, "word": word or "", "line": scrub(line)[:160],
               "question": bool(h) and os.path.isfile(os.path.join(h, "state", "eindri-questions", eid + ".md")),
               "harness": meta.get("harness", ""), "model": meta.get("model", ""), "pane": pane_id,
               "launched_epoch": launched or None, "status_epoch": mtime or None}
        if finished:
            pushed = None
            low = line.lower()
            if "not pushed" in low or "unpushed" in low:
                pushed = False
            elif re.search(r"\bpushed\b|\bpr #?\d+", low):
                pushed = True
            row["pushed"] = pushed
            doc["finished"].append(row)
        else:
            doc["errands"].append(row)
    # errands seated by tab (herdr-run.sh) that left no .meta: read only while their tab is open, because the
    # seat log carries no date — a closed tab with no record is not guessed into a state
    known = {r["id"] for r in doc["errands"] + doc["finished"]}
    by_tab: dict[str, str] = {}
    for pid, p in panes.items():
        if p.get("tab") and p["tab"] not in by_tab:
            by_tab[p["tab"]] = pid
    for tab, eid in herdr_seats(state).items():
        if eid in known or tab not in by_tab:
            continue
        known.add(eid)
        pane_id = by_tab[tab]
        status_path = os.path.join(state, eid + ".status")
        word, line, mtime = last_status(status_path) if os.path.isfile(status_path) else ("", "", 0.0)
        finished = word in TERMINAL or has_report(h, eid)
        st, why = classify(panes.get(pane_id), panes_read, finished=finished, stop_after=stops_to.get(pane_id))
        row = {"id": eid, "state": st, "why": why, "word": word, "line": scrub(line)[:160],
               "harness": panes[pane_id].get("agent", ""), "model": "", "pane": pane_id,
               "launched_epoch": None, "status_epoch": mtime or None}
        if finished:
            row["pushed"] = None
            doc["finished"].append(row)
        else:
            doc["errands"].append(row)
    doc["errands"].sort(key=lambda r: -(r["status_epoch"] or 0))
    doc["finished"].sort(key=lambda r: -(r["status_epoch"] or 0))
    return doc


if __name__ == "__main__":
    print(json.dumps(report()))
