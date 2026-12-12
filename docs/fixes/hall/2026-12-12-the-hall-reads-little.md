# 2026-12-12 — the hall reads little: the Rune log, the watcher, the room, a door that hangs, and a budget

Plan 408, part D, items 5, 6 and 8, built on #95 (which made the hall rest when nobody looks). #95 brought the empty
room within budget; the weight left was **while a page is open**. Measured on a busy seat of the fleet, against its real home:

## What cost it, with a page open

| Cost | Measured |
|---|---|
| The Work panel's door, `claim.sh list`, hangs past its 30 s timeout and was asked again every minute | 3 s of CPU a call: about 5 % of a core alone, more on a loaded box |
| The room re-read (every file, and a `git rev-parse`) on every panel change, for the morning sentence | half of the hall's own CPU |
| The Rune log (5 MB) parsed whole on every change | 0.1–0.4 s a change |
| The watcher listed `state/` (2,107 entries) and read every status file every 0.5 s | 7 ms a look: 1.4 % of a core |

## The fix

- **The Rune log is read from where it stopped** (`wires.runes`). Only new whole lines are parsed; a window of the
  last 4 MB is kept; a file that shrank or was replaced is read again from its tail. A new line costs 0.6 ms. Each
  notify line's level, alarm key and PR-notice flag are worked out once, at the read.
- **The watcher stats a folder first** (`server.Watch`), every 2 s instead of 0.5 s. The folder is listed again only
  when its own change time moved or once a minute; between those, only files touched in the last hour are read,
  because an append in place does not move the folder.
- **The room is read again only when a speaker file or `origin/main` moved**, or the minute turned (`doors.read_room`).
- **A panel door that hangs backs off**: asked again after 2, 4, 8 … times its clock, at most every 10 minutes, and
  the panel's reason says when. A door that refuses is not slowed; an answer resets it.
- **The budget** (`tests/budget.py`): raise the hall with no page open, measure memory (resident + swap) and CPU
  (the hall and the programs it started) for 10 minutes, exit 1 over 150 MB or 2 % of a core. `--watched` holds a
  page open; `--app` measures another release with the same ruler.

## Proof

Side by side, 10 minutes each, 2026-12-11 22:21–22:32 UTC, real home, no `MALLOC_ARENA_MAX`:

| | memory | CPU |
|---|---|---|
| master, at rest | 342 MB | 12.7 % of a core |
| #95, page open | 239 MB | 10.9 % |
| this, at rest | **100 MB** | **0.52 %** (within budget) |
| this, page open | **140 MB** | **2.4 %** |

`python3 apps/valaskjalf/tests/test_light.py`: 15 tests (the Rune log, the watcher, the room, a hanging door, and a
one-minute budget run on an empty home). The other suites pass unchanged.

Not fixed here: `claim.sh list` itself takes over 30 s and 3 s of CPU (Ymir, `bin/agents/claim.sh`); the hall now asks
it rarely, but the Work panel stays `cached` or `down` until that door is quick.
