# Valaskjálf — the audit of its panels and its stack

**Date:** 2026-11-21. **Asked:** *"Is this UI able to be updated in real time, or do we need another tech stack? A
lot are not wired in."* **Answer, first:** the stack can carry real time and now does. The hall stays one small
Python service with no dependencies. It pushes every change to the page over Server-Sent Events. Every panel is
wired to a door that exists today, and every row does something when he clicks it.

## What each panel read, before and after

Measured on a dev seat with the operator's real home, on loopback. The left column is master at `de4fc1c`; the
right is this branch. The heart reads the same doors. Where it differs, the last column says how.

| Panel | Before (master) | After (this branch) | Its door | Why it was not live, and what is still missing |
|---|---|---|---|---|
| **The fleet** | live | live | every seat's `seatdoor.py`, through the collector over ssh `BatchMode` | It was wired. Its rows did nothing; now a seat opens its pane, takes a line, or is asked to stop at a safe point. A holder whose pane is unrecorded is still *unmeasured*. |
| **Now** | live (wake queue only) | live | the notify Runes (HIGH and CRITICAL, 24 h) and the wake queue | Plan 333's events store is not written yet, so Now reads the notify Runes, and says so in its note. Acknowledgements and silences are Runes too (`hall.ack` · `hall.silence` · `hall.unack`). |
| **Repeats** | absent | live | the notify Runes, grouped by their words with the numbers taken out | It did not exist. It reads the same Runes until the events store exists. |
| **Workers** | live | live | every seat's status shelf, through the collector | It was wired. Its rows now read the report, read and answer the question, steer one line, or close the errand. |
| **Council** | live (read only) | live | `$YMIR_HOME/hodd/rooms/the-fleet/*.jsonl` | It had no writer. His line now goes to his own file (`VALASKJALF_ROOM_SPEAKER`), and each `@mention` is handed to that seat's arm holder over the arm wire (`bin/fleet/arm-send.sh`). Carrying the file to the other seats is `VALASKJALF_ROOM_SYNC` (the home's sync door), which the heart's keeper sets. |
| **Mail** | not set | live | `bin/mail/threads.sh --json` (Gná's lanes) | It had no door named. Gná has **no draft or send door**, so *draft a reply* is an ask to the arm holder, and the draft waits in Gná's approval. |
| **His board** | not set | live on the heart, down here | Plane, with `PLANE_API_BASE` and `PLANE_API_TOKEN` read by reference through `VALASKJALF_SECRETS_DOOR` | It had no door. On this dev seat the board's address answers 404 for Plane's own `users/me`, so the panel reads DOWN and says so. His place must be named: `VALASKJALF_BOARD_PLACE`. |
| **Pull requests** | absent | live | `gh pr list --json` per repository in `VALASKJALF_GITHUB_REPOS` | It did not exist. Gates come from each PR's status rollup. |
| **Drift** | live | live | `git rev-list --count <pin>..origin/main` | It was wired. A row now asks its seat to update its pin. |
| **Crons** | down here, live on the heart | live | each seat's `nornir-cron-start.sh --status` and its `cron.log`, through the collector | It read only the local clock, and a worker's seat refuses that door. Now each seat's door reads its own clock. The clock writes no next-run time or exit code yet; the panel says so. |
| **Refusals** | not set | live | the Runes: `gate-refused`, and notify lines that say *refused* | It waited for a door nobody built. The Runes already held the refusals. |
| **Doors** (was *Unwired*) | not set | live | `bin/fleet/public-surfaces.py --json` (the services register), each door probed live | It waited for a door nobody built. The four words are measured: *answering* (2xx, 3xx, 401, 403), *listening but unrouted* (404), *configured but stale* (5xx), *absent* (no answer). The address is never shown. |

**Count:** before, 4 of 9 panels live on this seat. After, 10 of 11 live, and the eleventh is DOWN with its reason.

## Can this stack carry real time?

**Yes.** The evidence:

- **It streams.** `GET /api/stream` answers `text/event-stream` with no `Content-Length`, `Cache-Control: no-store,
  no-transform` and `X-Accel-Buffering: no`. It writes each event and flushes it. The test
  `test_stream_sends_a_change_within_two_seconds` writes a wake line and sees the Now panel on the stream inside 2 s.
- **It knows when to push.** A watcher thread checks the modification times of the home's records every half second.
  These are the wake queue, the Runes, the status shelf, the room, the mail store and the fleet registry. It re-reads
  only the panels built from what changed. Every other door keeps its own short clock (20 s to 5 min). A panel whose
  content changed is pushed whole. One that only re-measured sends its new time, and the page ticks every age each
  second.
- **It passes the proxy and the tunnel.** Caddy's `reverse_proxy` flushes `text/event-stream` responses at once. A
  comment line every 15 s keeps the stream inside the tunnel's 100 s idle limit. The browser's `EventSource`
  reconnects on its own, and the first event of every connection is the whole glance, so a reconnect is a resync.
- **It is cheap.** One identity may enter, so there are one to three open streams, each one thread of the
  stdlib's `ThreadingHTTPServer`. Nothing new is installed.

**What another stack would cost.** WebSockets would need a handshake and framing the standard library does not
have, so a dependency or a hand-written protocol. The page only needs to *hear*, because every write is a plain
`POST`. A framework (FastAPI, Node) would add a build and a dependency tree to a service whose whole promise is that
it has none. Neither buys anything this audit found missing.

**The fallback.** While the stream is shut, the page polls `api/glance` every 15 s and the top bar says *polling
every 15 s (stream shut)*. When the stream is open, the poll does nothing.

## What a click does

Every row carries what it **is**: an alarm, a wake, a seat, an errand, a clock, a PR, a mail thread, a card, a door,
a drift line. A click (or Enter) opens its actions in the side sheet. Every action goes to `POST /api/act` and through
a door the house already has, with fixed arguments. Every action that hands, changes or merges something writes one
Rune (`hall.<kind>`). Reading a log or a report is not carved.

| Row | Actions | Door |
|---|---|---|
| alarm · wake | acknowledge · silence 1 h / 1 day · make it a card · open the source · undo | the Runes; Plane |
| seat | read its pane · send it a line · ask it to stop at a safe point · mention it in the council | `herdr agent read`; `bin/fleet/arm-send.sh` |
| errand | read report · read and answer its question · steer one line · close done / failed | `eindri-send.sh`; `eindri-answer.sh`; `bin/agents/eindri-acclaim.sh <id> --terminal done|failed --line <note>` (on another seat, an ask over the arm wire) |
| cron | its log tail · run it now | the seat door's `cron.log`; an ask to that seat |
| PR | **merge** (merge commit or squash) · merge all green · open on GitHub · ask the heart's keeper to judge | `gh pr merge --match-head-commit`; an ask to the keeper |
| mail | open the thread · make it a card · ask for a draft reply | Plane; `bin/agents/tell.sh arm` |
| card | tick · move · assign · comment | Plane |
| door · drift | probe now · ask the seat to update its pin | the probe; an ask |
| council line | reply · mention · ask the council | his room file; the arm wire |

**The merge law, at his word (2026-11-21): *"Everything merges!"*** A click by him is his seal. The merge runs `gh`
under **his** login only. `gh api user` must answer `VALASKJALF_MERGE_LOGIN`, or the button says whose login it
found and refuses. It names the head sha it showed him (`--match-head-commit`), so a PR that moved under the click is
not merged. Only a PR whose gates are **measured** green (at least one check, none failing, none running) and whose
review is approved merges on one click. A red, pending or unmeasured gate (*no gates* is amber, never green), a missing
approval or a conflict needs a second, explicit *merge anyway*; a draft is never merged. *Merge all green* never sends
*anyway*: the server re-reads every PR it is handed and leaves each one that is not green and approved, with its
reason. The Rune names the PR, the head sha, the method, the click and every reason a *merge anyway* overrode. **Deleting stays off the page.**

> [!IMPORTANT]
> On the heart today, `gh` is signed in under another person's name. Until it is signed in as him, every merge
> from the hall is refused, and the button says why.

## Still owed

- **Plan 333's events store.** Now and Repeats read the notify Runes until it exists.
- **A draft door in Gná.** *Draft a reply* stays an ask until Gná can hold a draft for approval.
- **The clock's next run and exit codes.** `nornir-cron-start.sh` writes neither.
- **The heart's env file** must name `VALASKJALF_BOARD_PLACE`, `VALASKJALF_GITHUB_REPOS`, `VALASKJALF_MERGE_LOGIN`,
  `VALASKJALF_ROOM_SPEAKER`, `VALASKJALF_ROOM_SYNC` and `VALASKJALF_SECRETS_DOOR` (key names only; the runbook lists
  them).

## Appended 2026-11-25 — two panels from the watchtower

| Panel | Before | After | Its door | Note |
|---|---|---|---|---|
| **Services** | absent | live where the tower runs | Himinbjörg's `/doors/services`, on loopback (`VALASKJALF_HIMINBJORG_URL`) | Every service and container on the tower's machine. DOWN, naming the install command, when the tower does not answer. |
| **Doors** | the register's doors | the register's doors, then the tunnels | `public-surfaces.py`, then Himinbjörg's `/doors/tunnels` | An empty register no longer returns early, so the tunnels are always shown. Without the tower: one amber `tunnels — unmeasured` row. |

Measured on a dev seat with the real tower and this branch's hall, both on spare loopback ports: Services `live`,
`0 of 7 services not running · 34 more measured on their own machine`; Doors `live`, `3`, with this machine's three
dead tunnels first, in red. No page error.
