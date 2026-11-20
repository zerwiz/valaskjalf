# Valaskjálf — the fleet's command hall

Valaskjálf is the operator's command hall, behind the suite's sign-in. It shows the whole fleet on one page,
and it seats him in council with the agents that hold the arm on each machine. Only one identity may enter: his.

This directory is the **shell**: the page, its three depths, and a small server that reads the doors which already
answer on the machine it runs on. The collector that gathers every seat comes second (the operator's plan 334,
phase 2). Until then, a panel whose door does not answer says so instead of showing a number.

## The three depths

| Depth | What it is | Where |
|---|---|---|
| **The rail** | 240 px of sections: Status · Council · Board · Mail · Crons · Work · Doors. It narrows to icons with tooltips (the button at its foot, or `Ctrl+B`), and the choice is remembered on this device. | left edge |
| **The glance** | The default view and the only grid. The morning sentence first, composed from the counts below it. Then six fixed-height panels: fleet, now, workers, drift, refusals and unwired. Each has a title, one number, three rows, and an *and the rest* link that opens a side sheet. | `#glance` |
| **The room** | The council, full width. The message list carries an attribution line (machine · harness · when). Mention chips mark who a line wakes. *Ask the council* shows the answers side by side, with disagreements marked, never merged. | `#room` |

The other rail sections (Board, Mail, Crons, Work, Doors) open the panels that belong to them, full size.

## The four states

Every panel is in exactly one state, and each state is drawn differently.

| State | Drawn as | Means |
|---|---|---|
| **live** | a plain panel, the chip `live · <age>` | the door answered on this cycle |
| **cached** | a dashed amber border, the chip `cached · <age> old`, the reason the door did not answer, and the last good rows dimmed | the door did not answer now; the last good answer is kept, and it says how old it is |
| **down** | a red edge and the word DOWN in place of the number, with the reason naming the road | the door did not answer, and nothing good was ever read |
| **unconfigured** | a dotted, hatched panel and NOT SET in place of the number, naming the value it lacks | the value the panel needs is not set on this machine |

A failed read is never a zero. The panel's footer always names the road that answered: `local`, `local · cache`
or `skip — <why>`.

## The five seat states

Every arm holder and every errand is in one of five states. Each is measured, never guessed.

| State | Measured from |
|---|---|
| **idle** | the session's pane is open and not in a turn (`herdr` idle or done) |
| **working** | the pane is in a turn |
| **silent** | the arm's heartbeat is older than `VALASKJALF_SILENT_SECONDS` (300), or the seat did not answer over its road |
| **asked-to-stop** | a stop was sent to its pane (`fleet/messages.jsonl`) or to the arm holder (the wake queue) in the last `VALASKJALF_STOP_HOURS` (6), and it is still working |
| **asleep** | the errand is unfinished and its pane is closed, or no live session holds the arm |

A seat whose pane cannot be found is **unmeasured** (amber). A finished errand is not a seat. If it says it was
not pushed, it shows as a bronze *unpushed* row for 24 hours.

**WIP limit.** More than `VALASKJALF_WIP_LIMIT` (3) errands working at once on one seat is a bronze row and a
clause in the morning sentence. The hall stops nothing; it names the queue.

## The seat door and the collector

`seatdoor.py` runs on the seat it reports, reads only that seat's doors, writes nothing, and prints one JSON line.
The collector asks every seat in `$YMIR_HOME/hodd/data/fleet.json` that has a road. It reads its own seat in-process, and
every other seat by `ssh -o BatchMode=yes <user>@<tailnet> python3 -`, with the door handed on stdin. A seat that
does not answer keeps its last answer, marked silent with its age.

## What each panel reads (the shell)

| Panel | Door | Note |
|---|---|---|
| The fleet | every seat's door (`seatdoor.py`), through the collector; `bin/fleet/arm-send.sh --who` when no seat answers | one row per machine: its arm holder in one of the five seat states |
| Now | `state/.wake-queue` in the operator's home | the events store is not written yet; all three line shapes in the queue are read |
| Workers | every seat's errands, through the collector; `state/*.status` here when no seat answers | each errand in one of the five states; done-but-not-pushed and over-the-WIP-limit rows are bronze |
| Drift | `git rev-list --count <pin>..origin/main` in a Ymir checkout | counted against `origin/main`, fetched at most every 15 min, never against local `main` |
| Refusals | none yet | unconfigured until a JSON door is declared |
| Unwired | none yet | unconfigured until a JSON door is declared |
| Crons | `bin/time/nornir-cron-start.sh --status` | one line, not `--json`; a refusal is shown as down, with its reason |
| His board · Mail | none yet | unconfigured until a JSON door is declared |
| The room | `$YMIR_HOME/hodd/rooms/the-fleet/*.jsonl` in the home | read only; writing goes to a declared door |

### The seam the collector plugs into

Any panel can be served by a declared JSON door, with no change to this code. Set `VALASKJALF_DOOR_<ID>` (for
example `VALASKJALF_DOOR_REFUSALS`) to a command. It runs without a shell, with fixed arguments, and prints:

```json
{"number": 3, "unit": "refused in 24 h", "rows": [{"text": "…", "meta": "…", "tone": "red"}]}
```

`tone` is `bronze` (needs him), `amber` (disagrees or is stale), `red` (broken and measured), or empty (quiet).
Every row is redacted again on the way in: no address, host name, port or home owner reaches the page.

## Configuration

Every value comes from the environment. Nothing private is written in this repository.

| Variable | Default | What it does |
|---|---|---|
| `VALASKJALF_OPERATOR` | (none, then `GIMLE_OPERATOR`) | the one identity the gate's `Remote-User` must match; with neither set, nobody enters |
| `VALASKJALF_OPERATOR_NAME` | the identity | the name the morning sentence uses |
| `VALASKJALF_PORT` · `VALASKJALF_BIND` | `8495` · `127.0.0.1` | loopback only; a wider bind is refused unless `VALASKJALF_ALLOW_WIDE_BIND=1` |
| `VALASKJALF_STATE` | `~/.local/state/valaskjalf` | the cache of last good answers, and nothing else |
| `YMIR_HOME` | `$HOME/Documents/ymirhome` when it exists | the operator's home (wake queue, status files, room) |
| `GIMLE_YMIR_ROOT` | `$HOME/ymir-runtime` | the Ymir runtime holding the doors |
| `VALASKJALF_PIN` · `VALASKJALF_YMIR_CHECKOUT` | `$HOME/ymir-runtime` · `$HOME/ymir` | the release link and the checkout that drift is counted in |
| `VALASKJALF_ROOM_DIR` | `<home>/hodd/rooms/the-fleet` | where the council's files are read |
| `VALASKJALF_ROOM_DOOR` | (none) | the room's writer: it receives his line as JSON on stdin; without it, the composer keeps the draft and says why |
| `VALASKJALF_DOOR_<ID>` | (none) | a JSON door that serves panel `<id>` |
| `VALASKJALF_WIP_LIMIT` | `3` | errands working at once on one seat before it is a bronze row |
| `VALASKJALF_SILENT_SECONDS` · `VALASKJALF_STOP_HOURS` | `300` · `6` | when a heartbeat is silent; how far back a stop ask counts |
| `VALASKJALF_COLLECT_SECONDS` · `VALASKJALF_SEAT_TIMEOUT` | `30` · `25` | how often every seat is asked; how long one seat may take |

## Run it

```
VALASKJALF_OPERATOR=<his identity> python3 apps/valaskjalf/server.py
```

Raising it behind the gate on a server is `runbooks/raise-valaskjalf.md`. There it is a path on the suite's
portal (`/valaskjalf/`), behind the same sign-in as the desk. The page asks for everything by relative address, so it
works under that prefix and at `/` alike.

## Prove it

```
python3 apps/valaskjalf/tests/test_hall.py                       # 19 tests: states, seats, WIP, redaction, room, gate
node apps/valaskjalf/tests/shots.mjs <base> <out-dir> <identity>  # three sizes: screenshots + 35 measurements
node apps/valaskjalf/tests/shots.mjs <base> <out-dir> <identity> --states   # the four states drawn
```

The screenshot proof needs a browser automation library and a browser. `SHOTS_CHROMIUM` names a browser binary
when the library's own download is absent.

## What it will not do

- **Merge, send, delete or fix anything.** Reading is not deciding. His line in the council is the only write, and
  it goes to a declared door.
- **Run a command composed from text on the page.** Every door has fixed arguments.
- **Show a number it cannot source**, or speak for a seat that has not answered.
- **Let in a second identity.**
