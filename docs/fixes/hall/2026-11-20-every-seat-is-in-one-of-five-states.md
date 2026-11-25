# Every seat is in one of five states, read from its own door

**Component:** valaskjalf (`apps/valaskjalf/seatdoor.py`, `doors.py`). **Date:** 2026-11-20. **Plan:** 334, its
appended panel 2 (idle · working · silent · asked-to-stop) and the appended fifth state, *asleep*.

## What was wrong

The fleet panel read `arm-send.sh --who` and could say only *held* or *no answer*. It could not tell a holder that
is idle at the helm from one deep in a task. It also could not tell a session that is busy elsewhere from one that
has closed with its errand unfinished. Tonight three panes ended that way, and the panel would have called them
*silent*, which reads as "busy" when the truth is "gone".

## What changed

A **seat door**, `seatdoor.py`, runs on the seat it reports. It reads only what already answers there and prints
one JSON line:

| What it reads | What it gives |
|---|---|
| `rodd-arm.sh who` | the arm holder and its heartbeat age |
| `<state>/.arm.pane`, then the helm's own stamp in `fleet/messages.jsonl` | the holder's pane |
| `herdr agent list` | every pane's `agent_status` |
| `<state>/*.meta` + `*.status`, and `herdr-seats` for tab-seated errands | every errand, its pane, harness, model, last word |
| `fleet/messages.jsonl` and `.wake-queue` | stop asks sent to a pane or to the arm holder |
| `state/eindri-reports/<id>.md` | whether an errand finished |

Each seat is then **idle**, **working**, **silent** (stale heartbeat, or the seat did not answer),
**asked-to-stop** (a stop was asked and it is still working), or **asleep** (no pane, or no live lease, with the
errand unfinished). A seat whose pane cannot be found is **unmeasured**. It is never guessed into one of the five.

The rules live in one pure function, `classify()`, so they are tested without a fleet.

## Proof

`python3 apps/valaskjalf/tests/test_hall.py` covers the five states, the stop words (*"do not stop"* is not a
stop), and a fixture seat with a meta-seated errand, a tab-seated errand, a closed pane and a stop ask. Run on
the dev seat, the door named the helm's pane from its own stamp and 12 working errands. Run on the heart over ssh, it
named its holder as unmeasured, because the heart's arm records no pane.
