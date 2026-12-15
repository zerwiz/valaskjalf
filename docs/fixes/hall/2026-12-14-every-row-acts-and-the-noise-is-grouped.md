# Every row acts, alarms are one line per kind, and a problem can be reported (2026-12-14)

**Symptom.** On a phone the hall showed well over a hundred loud alarms as single lines, rows with `›` that did
nothing useful, and no way to say that something was wrong.

**Fix.**

- **Now** shows one line per kind per machine with a count, read from Ymir's `bin/ward/alarms.py list --json`.
  Idle work under a few percent of a core is listed but not counted as loud. A runtime without that script gives
  the old ungrouped lines.
- **Every row** opens a sheet with something to do: the pull request where there is one, "Let an agent mend it",
  "Acknowledge", and "Silence for a day" with a reason. Putting a row away is a Rune and can be undone. The panel
  says how many rows you have put away.
- Refused acts are one row per kind with a count. Stale claims are one row per seat.
- A **Report a problem** button (`static/report-problem.js`) posts to `/api/report`, which files a row in the
  problem register and wakes the arm holder through `bin/records/report-problem.sh`.

**Needs.** The Ymir runtime must carry `bin/ward/alarms.py` and `bin/records/report-problem.sh`.

**Proof.** `python3 tests/test_overhaul.py`, `python3 tests/test_hall.py`. Screenshots at 412 px on invented data:
`docs/screenshots/2026-12-14/`. `python3 tests/fixture_hall.py <dir> --serve <port>` raises that invented hall.
