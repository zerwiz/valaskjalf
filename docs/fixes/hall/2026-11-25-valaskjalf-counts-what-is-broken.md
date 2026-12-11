# 2026-11-25 — Valaskjálf's rail counts what is broken, and its door probe reaches the doors

The operator asked why so much in the hall looked broken: Council 44, Alarms 39, Crons 147, and every door reading
"answering — HTTP 403 (behind its door)". Plan 371, part A. Each number was read to its rows on the heart.

## What was wrong

| Panel | It read | What it really counted | Real |
|---|---|---|---|
| Alarms | 39 | 37 were the PR watcher's notices (new PR, still open, left the queue), sent HIGH so they reach the phone | 2 — the daily brief's "2 of 6 drafts older than 2 days", twice |
| Crons | 147 | the same 49 declared jobs, counted once on each of three seats | 0 failing runs; the 9 "invalid" lines are a record that only grows (fixed in Ymir, see below) |
| Council | 44 | every line in the room (the last 300), not unread lines and not asks | 0 unanswered asks |
| Doors | 0 not answering | the probe's default agent (`Python-urllib`) was refused 403 by the edge in front of every door, so it never reached a service | 2 of 8 answer 404 at their address (desk, share) |
| Top bar | 12 live · 1 not set | the hall's panels, not the doors | the board panel lacks `PLANE_API_BASE` on the heart |

## The fix

- **Now and Repeats leave PR notices out** (`wires.PR_NOTICE`). The Work panel already shows the PRs themselves, and
  Now's note says how many notices it left there. On the heart's Runes: 39 loud alarms become 2; Repeats 41 becomes 21.
- **Crons counts failures on the house clock.** The clock seat is the fleet registry's role `heart`. A worker seat's
  stopped clock is quiet, not amber, and its old runs are history. The number is a stopped house clock, plus each job
  whose latest run said failed, plus each cron line the clock cannot read. The rail badge is red.
- **Council's rail badge is its unanswered asks.** The line total stays in the room's own header.
- **The door probe names itself** (`VALASKJALF_PROBE_AGENT`, default `valaskjalf-door-probe/1`) and tells an edge
  refusal (`cf-mitigated`, or an `error code: 10xx` body) from a 403 by the service: the first reads *refused at the
  edge*, amber. On the heart: board 200, booking 307, cloudsync 200, documents 401, gate 200, whiteboard 401, desk 404,
  share 404.
- **The top bar says "panels:"** before its four counts, with a title saying they are the hall's panels.

**Tests:** `apps/valaskjalf/tests/test_hall.py`, 33 pass, three new: a PR notice is not a loud alarm; Crons counts
what fails on the house clock (a recovered job, a worker seat and a stopped heart clock); a door refused at the edge is
not answering.

## Owed

- A release on the heart, then the helm restarts `valaskjalf.service`.
- The heart's `$HOME/.config/valaskjalf/valaskjalf.env` lacks `VALASKJALF_SECRETS_DOOR` and `VALASKJALF_BOARD_PLACE`
  (the board panel), and `VALASKJALF_MERGE_LOGIN` (merges).
- Whether desk and share should answer at the address the services register gives them, or the register names the
  wrong path.
