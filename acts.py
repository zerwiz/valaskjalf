#!/usr/bin/env python3
"""acts.py — what a click in the hall does, and the door it goes through.

Every action is his: the gate has already proved the person is the operator, and nobody else enters. Every action
goes through a door that already exists, with FIXED arguments (never a shell string, never text composed into a
command), and every action that hands, changes or merges something writes one Rune
(`bin/records/runes-append.sh valaskjalf hall.<kind> --message …`). Reading a log or a report is not an action and
is not carved.

  alarm   ack · silence 1 h / 1 day · undo        the Rune IS the act: Now reads hall.ack / hall.silence / hall.unack
  seat    read its pane · send it a line · ask it to stop at a safe point     herdr · bin/fleet/arm-send.sh
  errand  read report · read its question · steer one line · answer · close   eindri-send.sh · eindri-answer.sh ·
                                                                              eindri-acclaim.sh --terminal (another
                                                                              seat: an ask)
  cron    its log tail · run it now (an ask to that seat's arm holder)
  pr      judge (an ask to the heart's keeper) · MERGE as him · merge all green
  mail    done (one line how) · read · undo · check the mailbox now      bin/mail/handle.sh · the import job
          draft a reply (an ask to the arm holder; it waits in Gná's approval, nothing is sent here)
  door    probe it now

The merge law (his word, 2026-11-21: "Everything merges!"): a click by him IS his seal. The merge is done with `gh`
under HIS login only — `gh api user` must answer VALASKJALF_MERGE_LOGIN, or the merge is refused and says whose login
it found. It names the head sha it saw (`--match-head-commit`), so a PR that moved under the click is not merged.
A green, approved PR merges on one click. A red, pending or unmeasured gate, a missing approval or a conflict needs
`anyway: true`, the page's second, explicit click (`wires.second_click_reasons`); a draft is never merged. "Merge all green"
never sends `anyway`, so the server re-checks every PR it is handed. Deleting stays off the page.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import subprocess
import threading
import time

import doors
from doors import DoorError, redact

ID = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
MACHINE = re.compile(r"^[A-Za-z0-9-]{1,40}$")
PANE = re.compile(r"^w[A-Za-z0-9]+:p[A-Za-z0-9]+$")
REPO = re.compile(r"^[\w.-]+/[\w.-]+$")
SHA = re.compile(r"^[0-9a-f]{40}$")
JOB = re.compile(r"^[\w.-]{1,80}\.(?:sh|py)$")
KEY = re.compile(r"^[0-9a-f]{12}$")


class Refused(Exception):
    def __init__(self, reason: str, state: str = "refused", code: int = 400):
        super().__init__(reason)
        self.reason, self.state, self.code = reason, state, code


def here() -> str:
    return os.uname().nodename.split(".")[0]


def root() -> str:
    r = doors.ymir_root()
    if not r:
        raise Refused("GIMLE_YMIR_ROOT — the Ymir runtime holding the doors is not on this machine", "unconfigured", 409)
    return r


def door(*parts: str) -> str:
    path = os.path.join(root(), "bin", *parts)
    if not os.path.isfile(path):
        raise Refused(f"bin/{'/'.join(parts)} is absent from the Ymir runtime", "down", 502)
    return path


def run(argv: list[str], timeout: float = 60, stdin: str | None = None) -> str:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                           input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL)
    except FileNotFoundError:
        raise Refused(f"{os.path.basename(argv[0])} is not installed here", "down", 502) from None
    except subprocess.TimeoutExpired:
        raise Refused(f"{os.path.basename(argv[1] if argv[0] in ('bash', 'python3') else argv[0])} "
                      f"did not answer within {int(timeout)}s", "down", 504) from None
    if p.returncode != 0:
        tail = redact((p.stderr or p.stdout or "").strip().splitlines()[-1:] and
                      (p.stderr or p.stdout).strip().splitlines()[-1] or "")
        name = os.path.basename(argv[1] if argv[0] in ("bash", "python3") and len(argv) > 1 else argv[0])
        raise Refused(f"{name} refused (exit {p.returncode})" + (f": {tail[:160]}" if tail else ""), "down", 502)
    return p.stdout


def rune(kind: str, message: str) -> bool:
    """One Rune per act. A Rune that cannot be written is said in the answer, never hidden."""
    try:
        run(["bash", door("records", "runes-append.sh"), "valaskjalf", f"hall.{kind}",
             "--message", redact(message)[:900]], timeout=20)
        return True
    except Refused:
        return False


def operator_name() -> str:
    return os.environ.get("VALASKJALF_OPERATOR_NAME", "").strip() or os.environ.get("VALASKJALF_OPERATOR", "").strip()


def signed(text: str) -> str:
    """A line handed on his behalf says whose it is and where it came from."""
    who = operator_name() or "the operator"
    return f"[from Allfather {who}, by his click in Valaskjálf] " + " ".join(str(text).split())[:1800]


def machines() -> set:
    try:
        return set(doors.fleet_registry()) | {here()}
    except DoorError:
        return {here()}


def want(body: dict, key: str, pattern: re.Pattern | None = None, what: str = "") -> str:
    v = str(body.get(key, "") or "").strip()
    if not v or (pattern and not pattern.match(v)):
        raise Refused(f"{what or key} is missing or not in its shape")
    return v


def want_machine(body: dict) -> str:
    m = want(body, "machine", MACHINE, "the machine")
    if m not in machines():
        raise Refused("that machine is not in the fleet registry")
    return m


def text_of(body: dict, limit: int = 2000) -> str:
    t = " ".join(str(body.get("text", "") or "").split())[:limit]
    if not t:
        raise Refused("an empty line is not a line")
    return t


QUIET = "its session has no wake road: it reads the line at its next turn"


def arm_send(machine: str, line: str) -> str:
    out = run(["bash", door("fleet", "arm-send.sh"), machine, signed(line)], timeout=60)
    # `rodd-arm tell` queues the line and then says whether anything will wake the holder to read it
    if "no wake road" in out or "queued, not seen" in out:
        return f"queued for the arm holder on {machine}, but {QUIET}"
    return f"handed to the arm holder on {machine}"


def keeper() -> str:
    m = os.environ.get("VALASKJALF_KEEPER_MACHINE", "").strip()
    if m:
        return m
    try:
        for name, h in doors.fleet_registry().items():
            if isinstance(h, dict) and "heart" in (h.get("roles") or []):
                return name
    except DoorError:
        pass
    raise Refused("VALASKJALF_KEEPER_MACHINE — the heart's machine; no host in the fleet registry has the role heart",
                  "unconfigured", 409)


# ── alarms ───────────────────────────────────────────────────────────────────────────────────────────
def keys_of(body: dict) -> list:
    """One key, or every key a grouped line stands for (at most 200)."""
    many = body.get("keys")
    if isinstance(many, list) and many:
        keys = [str(k) for k in many[:200]]
        if not all(KEY.match(k) for k in keys):
            raise Refused("the alarm's key is missing or not in its shape")
        return keys
    return [want(body, "key", KEY, "the alarm's key")]


def _redraw(kick) -> None:
    kick(*doors.PANELS)


def _undo(keys: list) -> dict:
    return {"kind": "alarm.unack", "key": keys[0], "keys": keys}


def alarm_ack(body, kick):
    keys = keys_of(body)
    for k in keys:
        if not rune("ack", f"key={k} acknowledged · {redact(body.get('text', ''))[:200]}"):
            raise Refused("the Runes ledger did not take the acknowledgement", "down", 502)
    _redraw(kick)
    n = f"{len(keys)} alarms " if len(keys) > 1 else ""
    return {"said": f"{n}acknowledged — put away; the Rune is the record", "undo": _undo(keys)}


def alarm_silence(body, kick):
    keys = keys_of(body)
    hours = 24 if str(body.get("hours")) == "24" else 1
    until = time.time() + hours * 3600
    why = " ".join(str(body.get("why") or body.get("reason") or "").split())[:200]
    said = f" · why: {redact(why)}" if why else ""
    for k in keys:
        if not rune("silence", f"key={k} until={int(until)} silenced {hours} h{said} · "
                               f"{redact(body.get('text', ''))[:200]}"):
            raise Refused("the Runes ledger did not take the silence", "down", 502)
    _redraw(kick)
    return {"said": f"silenced for {'a day' if hours == 24 else 'an hour'}" + (f" — {why}" if why else ""),
            "undo": _undo(keys)}


def alarm_unack(body, kick):
    keys = keys_of(body)
    for k in keys:
        if not rune("unack", f"key={k} undone"):
            raise Refused("the Runes ledger did not take the undo", "down", 502)
    _redraw(kick)
    return {"said": "undone — back where it was"}


# ── reports: the problem register's one door, and a wake ─────────────────────────────────────────────
def _report(page: str, text: str, machine: str = "") -> str:
    """bin/records/report-problem.sh: one register row and a wake to the arm holder. → what happened, said."""
    argv = ["bash", door("records", "report-problem.sh"), "--page", page, "--text", text,
            "--who", operator_name() or "the operator"]
    if machine and MACHINE.match(machine):
        argv += ["--where", machine]
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        raise Refused("report-problem.sh did not answer", "down", 504) from None
    filed = re.search(r"filed (P-\d+)", p.stdout)
    if not filed or p.returncode not in (0, 4):
        tail = redact((p.stderr or p.stdout or "").strip())[-200:]
        raise Refused(f"not filed: {tail or 'the register door refused'}", "down", 502)
    woke = "the arm holder is woken" if p.returncode == 0 else "no arm could be woken: it waits in the register"
    return f"filed {filed.group(1)} — {woke}"


def problem_report(body, kick):
    page = " ".join(str(body.get("page", "") or "").split())[:60] or "Valaskjálf"
    said = _report(page, redact(text_of(body, 900)))
    rune("problem", f"reported a problem from {page}: {said}")
    return {"said": said}


def alarm_mend(body, kick):
    """Hand one row to an agent: it becomes a register row, and the line is put away for a day."""
    subject = redact(text_of({"text": body.get("subject")}, 600))
    said = _report("Valaskjálf mend", f"let an agent mend: {subject}", str(body.get("machine", "")))
    keys = keys_of(body) if body.get("key") or body.get("keys") else []
    until = int(time.time() + 24 * 3600)
    for k in keys:
        rune("silence", f"key={k} until={until} silenced 24 h · handed to an agent ({said.split()[1]})")
    rune("mend", f"{said}: {subject[:200]}")
    _redraw(kick)
    out = {"said": said + ("; put away for a day" if keys else "")}
    if keys:
        out["undo"] = _undo(keys)
    return out


# ── seats ────────────────────────────────────────────────────────────────────────────────────────────
def seat_road(body, kick):
    """Why a seat's road is down: the house's own fleet status for that one machine. Reads only."""
    m = want_machine(body)
    try:
        out = run(["bash", door("fleet", "fleet-status.sh"), m], timeout=45)
    except Refused as exc:
        out = exc.reason
    return {"said": f"fleet-status.sh {m}", "lines": redact(out).strip().splitlines()[-30:]}


def seat_read(body, kick):
    m = want_machine(body)
    pane = want(body, "pane", PANE, "the pane")
    if m == here():
        out = run(["herdr", "agent", "read", pane], timeout=15)
    else:
        road = doors.fleet_registry().get(m) or {}
        if not (road.get("user") and road.get("tailnet")):
            raise Refused("no road to that seat in the fleet registry")
        out = run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", f"{road['user']}@{road['tailnet']}",
                   "herdr", "agent", "read", pane], timeout=20)
    try:
        doc = json.loads(out)
        text = (doc.get("result") or {}).get("text") or (doc.get("result") or {}).get("content") or out
    except ValueError:
        text = out
    lines = [redact(x) for x in str(text).rstrip().splitlines()[-60:]]
    return {"said": f"the last {len(lines)} lines of {m}'s pane", "lines": lines, "read": True}


def seat_tell(body, kick):
    m = want_machine(body)
    where = arm_send(m, text_of(body))
    rune("tell", f"a line to the arm holder on {m}: {text_of(body)[:300]}")
    return {"said": f"{where} — handed, not yet answered"}


def seat_stop(body, kick):
    m = want_machine(body)
    where = arm_send(m, "please stop at a safe point: finish the step you are in, record a checkpoint, then wait")
    rune("stop", f"asked the arm holder on {m} to stop at a safe point")
    kick("fleet", "workers")
    return {"said": f"stop-at-a-safe-point {where}"}


# ── errands ──────────────────────────────────────────────────────────────────────────────────────────
def _home_file(*parts) -> str:
    home = doors.ymir_home()
    if not home:
        raise Refused("YMIR_HOME — the home is not on this machine", "unconfigured", 409)
    return os.path.join(home, *parts)


def errand_report(body, kick):
    eid = want(body, "id", ID, "the errand")
    path = _home_file("state", "eindri-reports", eid + ".md")
    if not os.path.isfile(path):
        status = _home_file("state", eid + ".status")
        if os.path.isfile(status):
            lines = doors.read_tail(status, 8192)[-30:]
            return {"said": "no report filed; its status lines", "lines": [redact(x) for x in lines], "read": True}
        raise Refused("no report and no status for that errand in the home (it may live on another seat's home)")
    return {"said": f"report of {eid}", "lines": [redact(x) for x in doors.read_tail(path, 65536)[-200:]],
            "read": True}


def errand_question(body, kick):
    eid = want(body, "id", ID, "the errand")
    path = _home_file("state", "eindri-questions", eid + ".md")
    if not os.path.isfile(path):
        raise Refused("that errand has no open question in the home")
    return {"said": f"the question {eid} asks", "lines": [redact(x) for x in doors.read_tail(path, 32768)[-80:]],
            "read": True}


def errand_steer(body, kick):
    eid = want(body, "id", ID, "the errand")
    m = want_machine(body)
    argv = ["bash", door("agents", "eindri-send.sh"), "--from", f"Allfather {operator_name() or ''} (Valaskjálf)".strip()]
    if m != here():
        argv += ["--machine", m]
    run(argv + [eid, text_of(body)], timeout=60)
    rune("steer", f"steered errand {eid} on {m}: {text_of(body)[:300]}")
    kick("workers")
    return {"said": f"one line spoken into {eid}'s pane on {m}"}


def errand_answer(body, kick):
    eid = want(body, "id", ID, "the errand")
    m = want_machine(body)
    text = text_of(body)
    if m == here():
        run(["bash", door("agents", "eindri-answer.sh"), eid, text], timeout=90)
        said = f"answered {eid}: spoken into its pane, recorded and closed"
    else:
        said = "answer " + arm_send(m, f"answer errand {eid} with bin/agents/eindri-answer.sh: {text}")
    rune("answer", f"answered errand {eid} on {m}: {text[:300]}")
    kick("workers", "now")
    return {"said": said}


def errand_close(body, kick):
    eid = want(body, "id", ID, "the errand")
    m = want_machine(body)
    terminal = "failed" if body.get("terminal") == "failed" else "done"
    note = " ".join(str(body.get("text", "") or f"closed by his click in Valaskjálf").split())[:400]
    if m == here():
        # the errand's own terminal act: the status line, the report shelf and the durable wake, in one door
        run(["bash", door("agents", "eindri-acclaim.sh"), eid, "--terminal", terminal, "--line", note], timeout=120)
        said = f"{eid} closed as {terminal}"
    else:
        said = f"close of {eid} as {terminal} " + arm_send(m, f"close errand {eid} as {terminal} with "
                                                               f"bin/agents/eindri-acclaim.sh {eid} --terminal {terminal}"
                                                               f" --line: {note}")
    rune("close", f"closed errand {eid} on {m} as {terminal}: {note}")
    kick("workers")
    return {"said": said}


# ── crons ────────────────────────────────────────────────────────────────────────────────────────────
def cron_tail(body, kick):
    m = want_machine(body)
    for s in (doors.COLLECTOR.result or {}).get("seats", []):
        if s["machine"] == m and (s.get("doc") or {}).get("cron"):
            c = s["doc"]["cron"]
            return {"said": f"the last lines of {m}'s cron.log", "lines": [redact(x) for x in c.get("tail") or []],
                    "read": True}
    raise Refused("that seat has not reported its clock yet")


def cron_run(body, kick):
    m = want_machine(body)
    job = want(body, "job", JOB, "the job")
    where = arm_send(m, f"run the cron job bin/time/{job} now, once, and say in the room what it printed")
    rune("cron-run", f"asked {m} to run {job} now")
    return {"said": f"ask to run {job} {where}"}


# ── pull requests ────────────────────────────────────────────────────────────────────────────────────
_LOGIN: dict = {"at": 0.0, "login": ""}


def gh_login(fresh: bool = False) -> str:
    """The login `gh` is signed in as. The display may use a 300 s cache; a merge always passes fresh=True, so a
    switch of account inside that window can never merge under another hand while the hall claims his."""
    if fresh or time.time() - _LOGIN["at"] > 300:
        try:
            login = run(["gh", "api", "user", "-q", ".login"], timeout=20).strip()
        except Refused:
            login = ""
        _LOGIN.update(login=login, at=time.time())
        return login
    return _LOGIN["login"]


def merge_identity(fresh: bool = False) -> dict:
    """Whose hand a merge would be: {ok, login, want, why}. Shown on the button before he clicks (cached), and read
    fresh (fresh=True) immediately before every merge."""
    want_login = os.environ.get("VALASKJALF_MERGE_LOGIN", "").strip()
    if not want_login:
        return {"ok": False, "login": "", "want": "",
                "why": "VALASKJALF_MERGE_LOGIN is not set — the hall will not merge until it knows his GitHub login"}
    login = gh_login(fresh=fresh)
    if not login:
        return {"ok": False, "login": "", "want": want_login,
                "why": "gh is not signed in on this machine — no merge under an unknown hand"}
    if login.lower() != want_login.lower():
        return {"ok": False, "login": login, "want": want_login,
                "why": f"gh here is signed in as {login}, not as him ({want_login}) — refused: no merge under another "
                       "person's identity"}
    return {"ok": True, "login": login, "want": want_login, "why": f"merges as {login}"}


def _pr_now(repo: str, number: int) -> dict:
    out = run(["gh", "pr", "view", str(number), "-R", repo, "--json",
               "number,title,state,headRefOid,isDraft,mergeable,reviewDecision,statusCheckRollup"], timeout=30)
    try:
        return json.loads(out)
    except ValueError:
        raise Refused("gh answered, but not with JSON", "down", 502) from None


def _merge_one(repo: str, number: int, head: str, method: str, anyway: bool) -> dict:
    ident = merge_identity(fresh=True)     # never the cache: whose hand it is, read the moment before the merge
    if not ident["ok"]:
        raise Refused(ident["why"], "refused", 403)
    pr = _pr_now(repo, number)
    if pr.get("state") != "OPEN":
        raise Refused(f"#{number} is {str(pr.get('state', '')).lower()}, not open")
    if head and pr.get("headRefOid") != head:
        raise Refused(f"#{number} moved since you looked (head {str(pr.get('headRefOid'))[:9]}, you saw {head[:9]}) "
                      "— look again before you merge", "refused", 409)
    if pr.get("isDraft"):
        raise Refused(f"#{number} is a draft — mark it ready for review before it is merged", "refused", 409)
    import wires
    gates, why = wires.second_click_reasons(pr)
    if why and not anyway:
        raise Refused(f"#{number} is not green and approved ({'; '.join(why)}); merging it needs 'merge anyway'",
                      "needs-anyway", 409)
    flag = "--squash" if method == "squash" else "--merge"
    run(["gh", "pr", "merge", str(number), "-R", repo, flag, "--match-head-commit", pr["headRefOid"]], timeout=120)
    rune("merge", f"merged {repo}#{number} head {pr['headRefOid']} by {flag[2:]} as {ident['login']} — his click"
                  f"{' (merge anyway: ' + '; '.join(why) + ')' if why else ''}: {pr.get('title', '')[:160]}")
    return {"number": number, "head": pr["headRefOid"], "gates": gates, "login": ident["login"]}


def pr_merge(body, kick):
    repo = want(body, "repo", REPO, "the repository")
    number = int(want(body, "number", re.compile(r"^\d{1,7}$"), "the PR number"))
    head = str(body.get("head", "") or "")
    if head and not SHA.match(head):
        raise Refused("the head sha is not in its shape")
    method = "squash" if body.get("method") == "squash" else "merge"
    got = _merge_one(repo, number, head, method, bool(body.get("anyway")))
    kick("prs")
    return {"said": f"merged {repo}#{number} ({method}, head {got['head'][:9]}) as {got['login']}"}


def pr_merge_green(body, kick):
    items = body.get("items") or []
    if not isinstance(items, list) or not items or len(items) > 20:
        raise Refused("merge all green takes 1–20 PRs")
    done, skipped = [], []
    for it in items:
        try:
            repo = want(it, "repo", REPO, "the repository")
            number = int(want(it, "number", re.compile(r"^\d{1,7}$"), "the PR number"))
            head = str(it.get("head", "") or "")
            # never `anyway`: the server re-reads each PR and merges it only if it is measured green and approved
            _merge_one(repo, number, head if SHA.match(head) else "", "squash" if body.get("method") == "squash"
                       else "merge", anyway=False)
            done.append(f"#{number}")
        except Refused as exc:
            skipped.append(f"#{it.get('number', '?')}: {exc.reason}")
            if exc.code == 403:     # not his hand: stop at once, never try the rest
                break
    kick("prs")
    if not done:
        raise Refused("nothing merged — " + "; ".join(skipped)[:400], "refused", 409)
    left = [x.split(":", 1)[0] for x in skipped]
    return {"said": f"merged {', '.join(done)}" + (f"; left {', '.join(left)}: " + "; ".join(skipped)[:300] if skipped else ""),
            "left": skipped}


def pr_judge(body, kick):
    repo = want(body, "repo", REPO, "the repository")
    number = int(want(body, "number", re.compile(r"^\d{1,7}$"), "the PR number"))
    k = keeper()
    where = arm_send(k, f"judge {repo}#{number}: read it, run its gates, and say in the room whether it is fit to merge")
    rune("judge", f"asked the keeper on {k} to judge {repo}#{number}")
    return {"said": f"ask to judge #{number} {where}"}


# ── mail ─────────────────────────────────────────────────────────────────────────────────────────────
def work_show(body, kick):
    key = want(body, "key", re.compile(r"^[A-Za-z0-9._:/#-]{4,80}$"), "the claim key")
    root = doors.ymir_root()
    out = run(["bash", door("agents", "claim.sh"), "show", key], timeout=30)
    rune("work-show", f"read the claim on {key}")
    return {"said": out.strip() or f"no claim on {key}"}


def work_steer(body, kick):
    key = want(body, "key", re.compile(r"^[A-Za-z0-9._:/#-]{4,80}$"), "the claim key")
    seat = want(body, "seat", re.compile(r"^[A-Za-z0-9_-]{2,40}$"), "the holder's seat")
    text = " ".join(str(body.get("text", "")).split())[:400]
    ask = f"steer errand on {key}: {text}" if text else f"steer the holder of {key}"
    run(["bash", door("agents", "tell.sh"), "--from", "Valaskjálf", seat, signed(ask)], timeout=60)
    rune("work-steer", f"steered the holder of {key} on {seat}")
    return {"said": f"one line sent to the holder of {key} on {seat}"}


def work_release(body, kick):
    key = want(body, "key", re.compile(r"^[A-Za-z0-9._:/#-]{4,80}$"), "the claim key")
    seat = want(body, "seat", re.compile(r"^[A-Za-z0-9_-]{2,40}$"), "the holder's seat")
    root = doors.ymir_root()
    run(["bash", door("agents", "claim.sh"), "release", key], timeout=30)
    rune("work-release", f"released the claim on {key} (by {seat})")
    return {"said": f"the claim on {key} is released — the task is open again"}


THREAD = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def _mark(cmd: str, thread: str, how: str = "") -> None:
    """One mark through Ymir's own door (bin/mail/handle.sh, append-only). The hall never edits a store."""
    argv = ["bash", door("mail", "handle.sh"), "--by", operator_name() or "operator", cmd, thread]
    if how:
        argv.append(how)
    run(argv, timeout=30)


def mail_handle(body, kick):
    thread = want(body, "thread", THREAD, "the thread")
    how = " ".join(str(body.get("how") or body.get("text") or "").split())[:200] or "handled"
    _mark("done", thread, how)
    rune("mail-handle", f"thread {thread} handled: {how}")
    kick("mail")
    return {"said": f"done — {how}; it leaves 'needs you'", "undo": {"kind": "mail.undo", "thread": thread}}


def mail_undo(body, kick):
    thread = want(body, "thread", THREAD, "the thread")
    _mark("undo", thread)
    rune("mail-undo", f"thread {thread} back in its lane")
    kick("mail")
    return {"said": "undone — the thread is back in its lane"}


def mail_read(body, kick):
    thread = want(body, "thread", THREAD, "the thread")
    _mark("read", thread)
    rune("mail-read", f"thread {thread} marked read")
    kick("mail")
    return {"said": "marked read in the house (Gmail's own mark is untouched: the grant is read-only)",
            "undo": {"kind": "mail.unread", "thread": thread}}


def mail_unread(body, kick):
    thread = want(body, "thread", THREAD, "the thread")
    _mark("unread", thread)
    rune("mail-unread", f"thread {thread} marked unread")
    kick("mail")
    return {"said": "marked unread again"}


_PULL = threading.Lock()


def _messages_held() -> int | None:
    """How many messages the mail store holds, asked of the threads door; None when it will not say."""
    try:
        out = run(["bash", door("mail", "threads.sh"), "--json"], timeout=60)
        return int(json.loads(out.strip().splitlines()[-1])["totals"]["messages"])
    except (Refused, DoorError, ValueError, KeyError, IndexError, TypeError):
        return None


def mail_pull(body, kick):
    """Check the mailbox now: the clock's own job, out of turn, and the click is answered with what it found. A long
    run is answered as a job (the hall's own road for a slow click), so nothing spins without an end."""
    job = door("time", "nornir-job-gna-mail.sh")
    if not _PULL.acquire(blocking=False):
        return {"said": "already checking the mailbox — the panel redraws when it is done"}
    try:
        rune("mail-pull", "checked the mailbox now (the import job, out of turn)")
        before = _messages_held()
        try:
            run(["bash", job], timeout=240)
        finally:
            kick("mail")
        after = _messages_held()
    finally:
        _PULL.release()
    if before is None or after is None:
        return {"said": "mailbox checked — the count of new messages could not be read"}
    new = max(0, after - before)
    return {"said": f"mailbox checked — {new} new message{'s' if new != 1 else ''}" if new
            else "mailbox checked — nothing new"}


def mail_draft(body, kick):
    thread = want(body, "thread", THREAD, "the thread")
    text = " ".join(str(body.get("text", "") or "").split())[:1200]
    ask = (f"draft a reply to mail thread {thread} ({redact(body.get('subject', ''))[:120]})"
           + (f", saying: {text}" if text else "") + ". Put it in Gná's approval queue; do NOT send it.")
    run(["bash", door("agents", "tell.sh"), "--from", "Valaskjálf", "arm", signed(ask)], timeout=60)
    rune("mail-draft", f"asked the arm holder for a draft reply to thread {thread}; nothing sent")
    return {"said": "draft asked of the arm holder — it waits for your approval in Gná; nothing was sent"}


# ── doors ────────────────────────────────────────────────────────────────────────────────────────────
def door_probe(body, kick):
    want(body, "id", ID, "the door")
    rune("probe", f"probed the doors now (asked from the row {body.get('id')})")
    kick("unwired")
    return {"said": "probing every door now — the panel redraws when the answers are in"}


ACTS = {
    "alarm.ack": alarm_ack, "alarm.silence": alarm_silence, "alarm.unack": alarm_unack, "alarm.mend": alarm_mend,
    "problem.report": problem_report,
    "seat.road": seat_road, "seat.read": seat_read, "seat.tell": seat_tell, "seat.stop": seat_stop,
    "errand.report": errand_report, "errand.question": errand_question, "errand.steer": errand_steer,
    "errand.answer": errand_answer, "errand.close": errand_close,
    "cron.tail": cron_tail, "cron.run": cron_run,
    "pr.merge": pr_merge, "pr.merge_green": pr_merge_green, "pr.judge": pr_judge,
    "mail.draft": mail_draft, "mail.handle": mail_handle, "mail.read": mail_read, "mail.undo": mail_undo,
    "mail.unread": mail_unread, "mail.pull": mail_pull,
    "work.show": work_show, "work.steer": work_steer, "work.release": work_release,
    "door.probe": door_probe,
}

READS = {"seat.road", "seat.read", "errand.report", "errand.question", "cron.tail"}
OWN_LOCK = {"mail.pull"}   # a slow mailbox never makes every other click wait behind it
_ONE = threading.Lock()   # one act at a time: two clicks never race through the same door


def act(kind: str, body: dict, kick) -> tuple[int, dict]:
    fn = ACTS.get(kind)
    if not fn:
        return 404, {"state": "refused", "reason": "no such action"}
    import contextlib
    with (contextlib.nullcontext() if kind in READS | OWN_LOCK else _ONE):
        try:
            out = fn(body, kick)
        except Refused as exc:
            return exc.code, {"state": exc.state, "reason": exc.reason}
        except DoorError as exc:
            return 502, {"state": exc.state, "reason": exc.reason}
        except Exception as exc:  # noqa: BLE001 — an action's bug is a named refusal, never a dead hall
            return 500, {"state": "down", "reason": f"the action failed ({exc.__class__.__name__})"}
    return 200, dict(out, state="done", at=_dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
