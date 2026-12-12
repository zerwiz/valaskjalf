# The hall is live, every panel is wired, and every row acts

**Component:** valaskjalf (`server.py`, `doors.py`, `seatdoor.py`, new `wires.py` and `acts.py`, `static/*`,
`tests/test_hall.py`, `tests/shots.mjs`, new `tests/fixture_hall.py`, `AUDIT.md`, `README.md`,
`runbooks/raise-valaskjalf.md`). **Date:** 2026-11-21. **Plan:** 334, and his words that day: *"Are this UI able to
be updated in real time? … a lot are not wired in … Wire them all up"*, *"a lot of things are not interactable"* and
*"Everything merges!"*.

## What was wrong

- The page polled every 15 s (`setInterval(loadGlance, 15000)`) and the room every 20 s. Nothing was pushed.
- Five panels read NOT SET or DOWN: refusals, unwired, board and mail had no door, and crons read only the local
  clock, which a worker's seat refuses.
- No row did anything when clicked. His line in the council had no writer, so it was kept as a draft.
- The morning sentence ran as one paragraph of 30 px type, so clauses wrapped into each other.

## What changed

- **Live.** `GET /api/stream` sends Server-Sent Events, unbuffered (`X-Accel-Buffering: no`, no length, a keep-alive
  every 15 s). A watcher checks the home's records every 0.5 s and re-reads only the panels built from what changed.
  The page uses `EventSource`, and polls only while the stream is shut. Each panel's age ticks every second.
- **Wired.** Now reads the notify Runes and the wake queue. Repeats and Refusals read the Runes. Mail reads Gná's lanes
  (`threads.sh --json`). Pull requests read `gh pr list`. Doors probe the services register. Crons read each seat's
  clock through its seat door. The board reads Plane with its key by reference. One panel left reads DOWN on a dev
  seat, and it says why.
- **Every row acts.** `POST /api/act` runs each action through an existing door with fixed arguments. Each one that
  hands, changes or merges writes a Rune. The page shows a toast naming what was sent and where, with an undo where
  the door allows one. Keys `j`/`k`, Enter, `a`, `s`, `m`, `x`, `u` and `g`-prefixed jumps work.
- **The merge is his.** It runs `gh pr merge --match-head-commit` only when `gh` is signed in as
  `VALASKJALF_MERGE_LOGIN`. A red gate needs a second click. *Merge all green* merges each green, approved PR the same
  way. Nothing is deleted from the page.
- **The council writes.** His line goes to his own room file, and each `@mention` is handed to that seat's arm holder.
  He can reply to a line, and *Ask the council* tags the line as an ask.
- **The sentence has room.** The greeting is a 44 px line of its own (34 px on a phone). Each clause is its own line
  with its tone as a rule, and each links to its panel.
- **Shots that may be published.** `tests/fixture_hall.py` builds a hall of invented names, so a screenshot never
  carries a real person, machine or mail.

## Proof

- `python3 apps/valaskjalf/tests/test_hall.py` → `Ran 26 tests … OK`. The new tests: a change on the stream within
  2 s of a wake-queue write; the gate refusing every identity but his on the stream, the acts and merge-identity;
  an acknowledgement is a Rune and its undo is another; every act writes a Rune; a merge is refused under any login
  but his, a red gate needs *anyway*, and a moved head is refused; his line lands in his own file and wakes a
  mention; and a JSON door's actions are redacted.
- `node apps/valaskjalf/tests/shots.mjs <base> <out> <identity> --live` on the fixture → `all measurements passed`
  (12 of 12). It covers 390 and 1440 px: no horizontal scroll, the greeting first, every glance row clickable
  (18 of 18), and the stream live.
- On a dev seat against the real home, before → after: 4 of 9 panels live → 10 of 11 live, and the eleventh is DOWN
  with its reason.

## Addendum 2026-11-21 — the review's rework (PR #19)

The review returned five items. Each is fixed in its own commit and recorded here.

### 1. Only a measured green, approved PR merges on one click

- **What was wrong.** `_merge_one` refused only a red gate, so a PR with running gates or with no checks at all
  merged on the first click. *Merge all green* never checked the review on the server, and the page counted
  *no gates* as green. Every Gimlé PR has no checks, so every approved one looked green without being measured.
- **What changed.** `wires.second_click_reasons(pr)` names why a PR is not green and approved: a red gate, running
  gates, no gates measured, a missing approval, or a conflict. `_merge_one` merges on one click only when that list is
  empty, refuses a draft outright, and carves every overridden reason in the Rune. *No gates* is now amber.
  *Merge all green* never sends *anyway*, so the server leaves every PR that is not measured green and approved, and
  names each one with its reason. The page reads the same reasons (`act.why`) and shows them before *merge anyway*.
- **Proof.** `test_only_measured_green_and_approved_merges_on_one_click` covers pending, no gates, red, unapproved,
  no review and conflicting (each refused on one click, merged on the second), a draft (never), and *merge all green*
  handed all eight with `anyway: true` (one merged). `test_the_page_calls_no_gates_amber` pins the tone.

### 2. Close an errand through its own terminal door

- **What was wrong.** *Close it as done / failed* ran `bin/seat/seats.sh close <errand-id> …`. That door takes a
  **pane id** and closes a pane whose owner is gone; it ignores the terminal word and the note. So every local close
  failed with `no such pane`, and another seat was asked to run the same wrong command. `AUDIT.md` named it too.
- **What changed.** A local close runs `bin/agents/eindri-acclaim.sh <id> --terminal done|failed --line <note>`, the
  errand's own terminal act (the status line, the report shelf and the durable wake). On another seat the arm holder
  is asked to run that same command. The `AUDIT.md` row names the right door.
- **Proof.** `test_errand_close_is_the_errands_terminal_act` checks the exact argument list locally and the ask sent
  to another seat.

### 3. Whose hand a merge is, read fresh for every merge

- **What was wrong.** `gh_login()` cached `gh api user` for 300 s, and `_merge_one` trusted that cache. If `gh` was
  switched to another account inside the window, the hall merged under that hand while it claimed his.
- **What changed.** `gh_login(fresh=True)` and `merge_identity(fresh=True)` skip the cache. `_merge_one` always reads
  fresh, the moment before `gh pr merge`, and the answer names the login that check found. The cache stays only for
  `GET /api/merge-identity`, the display on the button.
- **Proof.** `test_merge_reads_the_login_fresh_not_the_cache` signs `gh` in as him, switches it to another login
  inside the window, and sees the display still cached but the merge refused with the other login named and nothing
  run.

### 4. The server's docstring states the merge law

- **What was wrong.** `server.py`'s docstring still said *"nothing here merges, sends, deletes or fixes"*, next to
  the lines that document `POST /api/act`.
- **What changed.** It now states the law the README states: every write is his click through `POST /api/act`, one
  Rune each; a merge is under his login only, read fresh; one click for a measured green, approved PR, a second
  *merge anyway* for anything else; no draft; *merge all green* re-checked on the server. Mail, deletes and fixes stay
  off.
- **Proof.** `python3 -m py_compile apps/valaskjalf/server.py` is clean, and the suite still passes.

### 5. The Rune test covers every act

- **What was wrong.** `test_every_act_writes_a_rune` exercised only `alarm.ack`, so it was named for more than it
  proved.
- **What changed.** The test is now table-driven over every kind in `acts.ACTS`, with the doors, Plane, `gh` and the
  collector stubbed. Each write must answer 200 and carve exactly one Rune; each read (`acts.READS`) must carve none.
  A kind added to `ACTS` without a row in the table fails the test.
- **Proof.** `python3 -m unittest discover -s apps/valaskjalf/tests` → `Ran 30 tests … OK`, with 23 sub-tests, one per
  act.

