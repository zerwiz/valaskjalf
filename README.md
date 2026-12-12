# Valaskjálf — the fleet's command hall

Valaskjálf is the operator's command hall, behind the suite's sign-in. It shows the whole fleet on one page,
and it seats him in council with the agents that hold the arm on each machine. Only one identity may enter: his.

This directory is the hall: the page, its three depths, a small server that reads the doors which already answer,
and the collector that asks every seat. It is **live**: the server pushes a panel to the page the moment its source
changes, over Server-Sent Events. **Every row does something** when he clicks it, through a door the house already
has, and every act leaves a Rune. A panel whose door does not answer says so instead of showing a number.
`AUDIT.md` holds the panel-by-panel audit and the stack decision.

## The three depths

| Depth | What it is | Where |
|---|---|---|
| **The rail** | 240 px of sections: Status · Council · Alarms · Mail · Crons · Work · Doors. It narrows to icons with tooltips (the button at its foot, or `Ctrl+B`), and the choice is remembered on this device. | left edge |
| **The glance** | The default view. The morning sentence first, on its own card: the greeting on one line, then each clause on its own line, each a link to the panel it was counted from. Then six panels: fleet, now, workers, mail, pull requests and drift. Each has a title, one number, four rows, a live age, and an *and the rest* link that opens a side sheet. | `#glance` |
| **The room** | The council, full width. The message list carries an attribution line (machine · harness · when). Mention chips mark who a line wakes. *Ask the council* shows the answers side by side, with disagreements marked, never merged. | `#room` |

The other rail sections open the panels that belong to them, full size: Alarms (now · repeats · refusals),
Mail, Crons, Work (pull requests · workers · drift) and Doors.

## Live

The page holds one `EventSource` on `api/stream`. While a page is open, a watcher checks the home's records every 2 s (the wake
queue, the Runes, the status shelf, the room, the mail store, the fleet registry) and re-reads exactly the panels
built from what changed. A folder of many files is listed only when its own change time moved, or once a minute;
between those, only the files touched in the last hour are read. The Rune log is read from where the last read
stopped, and the room only when a line lands or `origin/main` moves. Every other door keeps its own short clock; a
door that hangs (it did not answer within its timeout) is asked again after 2, 4, 8 … times its clock, at most every
10 minutes, and its panel says when. A changed panel is pushed whole; a re-measured
one sends its new time, and every age on the page ticks each second. The top bar says which road the page hears
on: *live stream*, or *polling every 15 s (stream shut)*, the fallback that runs only while the stream is shut.

## Every row does something

A click or Enter on a row opens its actions. Each goes to `POST api/act`, through a door that already exists, with
fixed arguments, and each one that hands, changes or merges something writes one Rune (`hall.<kind>`). A toast names
what was sent and where, with an undo where the door has one. The full table is in `AUDIT.md`.

- **Alarm:** acknowledge · silence 1 h / 1 day · open the source. **Seat:** read its pane · send it a
  line · ask it to stop at a safe point. **Errand:** read report · answer its question · steer · close.
  **Cron:** log tail · run it now. **Mail:** done (one line how, or a preset) · read · undo · open ·
  ask for a draft reply. **Door:** probe now. **Council:** reply · mention · ask the council.
- **PR: merge.** A click by him is his seal. The merge runs `gh pr merge --match-head-commit <the sha he saw>` under
  **his** login only (`VALASKJALF_MERGE_LOGIN`); any other login is refused, and the button says whose it found. Only
  a PR with gates **measured** green and an approved review merges on one click. A red, pending or unmeasured gate
  (*no gates* is amber), a missing approval or a conflict needs a second *merge anyway*; a draft is never merged.
  *Merge all green* re-checks each PR on the server and merges only the measured green, approved ones.
- **One click.** The commonest act on each kind of row is a button on the row itself (*Ack* · *Mute 1 h* · *Done* ·
  *Read* · *Merge* · *Report* · *Log* · *Tick* · *Probe*), shown on hover and focus, always on touch. An act that needs
  words, a choice or a yes opens the sheet at that act; *Done* on the row closes with "handled" and offers an undo.
- **Never from the page:** deleting anything, sending mail, or acting as anyone but him.

**Sections are one wide column with a filter** (`f`). **Mail is an inbox:** lanes (*Needs you · Waiting on them ·
Answered · Done · All*) with counts, a search, an unread dot, and **Check mail now**, which runs the import job out of
turn (`bin/time/nornir-job-gna-mail.sh`). The toolbar and the Mail panel say when the mailbox itself was last read.
Done and Read are marks through Ymir's `bin/mail/handle.sh` (append-only); new mail reopens either.

**Find anything** (`Ctrl K`): every section, every command (check mail, probe the doors, merge all green, speak) and
every row the hall holds; Enter opens the row's actions.

**Keys:** `j`/`k` move between rows · Enter open · `1`–`9` choose · `a` acknowledge · `s` silence · `m` merge ·
`x` tick · `d` done · `r` read · `u` undo · `f` filter · `Ctrl K` find anything · `g` then `g r a b m c w d` to go ·
`/` speak · `?` the keys.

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

**His switch is the truth** (plan 404). A service he switched off at the desk is *off by you*: its door, its
watchtower row and any alarm that names its address show the quiet `off` mark, in no alarm colour, and are counted
nowhere as broken. The hall reads the marks `bin/gimle-svc stop` leaves (`GIMLE_SWITCH_DIR`, else
`~/.local/state/gimle/switched-off/`), the addresses from `gimle-svc off --json`, and the desk's
`state/desk-switches.json` once the desk writes it. An alarm is matched only by an address it names, never by a
bare word, so a real failure still rings. A door marked off that answers anyway says so.

## The seat states

Every arm holder and every errand is in one of these states. Each is measured, never guessed. The arm is what
`rodd-arm.sh who` says it is on that seat, whether or not its holder runs in `herdr`.

| State | Measured from |
|---|---|
| **idle** | the session's pane is open and not in a turn (`herdr` idle or done) |
| **working** | the pane is in a turn |
| **held** | the arm is held and beating, by a session with no `herdr` pane (arm holders only) |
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

## What each panel reads

| Panel | Door | Note |
|---|---|---|
| The fleet | every seat's door (`seatdoor.py`), through the collector; `bin/fleet/arm-send.sh --who` when no seat answers | one row per machine: its arm holder in one of the five seat states |
| Now | the notify Runes (HIGH · CRITICAL, 24 h) and `state/.wake-queue` | plan 333's events store is not written yet; acknowledged and silenced keys are Runes too |
| Repeats | the notify Runes, 7 days, grouped by their words | what keeps ringing: first seen, last seen, count |
| Workers | every seat's errands, through the collector; `state/*.status` here when no seat answers | done-but-not-pushed and over-the-WIP-limit rows are bronze |
| Mail | `bin/mail/threads.sh --json` · `state/gna-mail-last-run.json` | Gná's lanes: needs you · waiting on them · answered · done (marked in the last 30 days); when the mailbox was last read |
| Pull requests | `gh pr list --json` for each repo in `VALASKJALF_GITHUB_REPOS` | gates from the status rollup; green and approved is bronze (it waits for his merge) |
| Drift | `git rev-list --count <pin>..origin/main` in a Ymir checkout, for **every** seat's pin | fetched at most every 15 min; a seat whose pin cannot be counted reads *not checked* |
| Crons | each seat's `nornir-cron-start.sh --status` and its `cron.log`, through the seat door | next run and exit codes are not written by the clock yet |
| Refusals | the Runes: `gate-refused`, and notify lines that say *refused* | 24 h |
| Doors | `bin/fleet/public-surfaces.py --json`, each door probed live | answering · listening but unrouted · configured but stale · absent; the address is never shown |
| Services | the watchtower's `/doors/services` (Himinbjörg, on loopback) | every service and container on the tower's machine, judged there by unit, container or port: up · down · restarting · failed · off |
| The room | `$YMIR_HOME/hodd/rooms/the-fleet/*.jsonl` in the home, this tree's and `origin/main`'s | his line goes to his own file (`VALASKJALF_ROOM_SPEAKER`) or a declared door (`VALASKJALF_ROOM_DOOR`); with no `@name` it goes to this seat's helm |
| Work | `bin/agents/claim.sh list --fleet` | the number is the claims held now; stale ones are listed after |
| Vexa | `VEXA_URL`, on this server only | *owed* until a Vexa runs here; another server is never asked |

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
| `VALASKJALF_ROOM_DOOR` | (none) | a room writer door: it receives his line as JSON on stdin (it wins over the file road) |
| `VALASKJALF_ROOM_SPEAKER` | (none) | his own file in the room (`<name>.jsonl`); the hall is its one writer, and each `@mention` is handed to that seat's arm holder |
| `VALASKJALF_ROOM_SYNC` | (none) | a command run after his line is written, to carry the room file to the fleet (the home's sync door) |
| `VALASKJALF_GITHUB_REPOS` | (none) | `owner/name,…` whose open PRs the hall shows |
| `VALASKJALF_MERGE_LOGIN` | (none) | his GitHub login; with it unset, or `gh` signed in as anyone else, nothing merges |
| `VALASKJALF_KEEPER_MACHINE` | the host with role `heart` in the fleet registry | where *judge this PR* is asked |
| `VALASKJALF_SECRETS_DOOR` | (none) | a command printing `KEY=value` lines (the vault's emit); no key is kept since the board left (Gimlé plan 359), so nothing reads it now |
| `VALASKJALF_REST_SECONDS` · `VALASKJALF_HERE_SECONDS` | `300` · `10` | the clock with no page open; how often a status change may re-read this seat |
| `VEXA_URL` · `VEXA_ADMIN_KEY` | (none) | Vexa on this server (loopback only) and its key |
| `VALASKJALF_WATCH_SECONDS` · `VALASKJALF_KEEPALIVE_SECONDS` | `2` · `15` | how often the records are checked while a page is open; the stream's keep-alive |
| `VALASKJALF_DOOR_<ID>` | (none) | a JSON door that serves panel `<id>` |
| `VALASKJALF_HIMINBJORG_URL` | `http://127.0.0.1:3896` | the watchtower (Himinbjörg) whose doors serve Services and the tunnel rows in Doors |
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
python3 apps/valaskjalf/tests/test_hall.py                       # 26 tests: states, seats, WIP, redaction, room, gate,
                                                                 # the stream (a change within 2 s), acts, the merge law
node apps/valaskjalf/tests/shots.mjs <base> <out-dir> <identity>  # three sizes: screenshots + 35 measurements
node apps/valaskjalf/tests/shots.mjs <base> <out-dir> <identity> --states   # the four states drawn
node apps/valaskjalf/tests/shots.mjs <base> <out-dir> <identity> --live     # 390 and 1440: the sentence, every row
                                                                            # clickable, the action sheet, the merge
                                                                            # confirm (never clicked), the toast
python3 apps/valaskjalf/tests/fixture_hall.py <dir>   # a hall of invented names, for shots that may be published
python3 apps/valaskjalf/tests/test_light.py           # the Rune log, the watcher, the room, a door that hangs, and a
                                                      # one-minute budget run (VALASKJALF_BUDGET_MINUTES)
python3 apps/valaskjalf/tests/budget.py               # the budget: ten minutes at rest, no page open, against the
                                                      # real home; under 150 MB and 2 % of a core, else exit 1
python3 apps/valaskjalf/tests/budget.py --watched     # the same with one page open; the budget is for rest,
                                                      # so with a page open read its numbers, not its exit code
```

The screenshot proof needs a browser automation library and a browser. `SHOTS_CHROMIUM` names a browser binary
when the library's own download is absent.

## What it will not do

- **Delete anything, send mail, or act as anyone but him.** A merge is his click, under his own login, never another's.
- **Run a command composed from text on the page.** Every door has fixed arguments.
- **Show a number it cannot source**, or speak for a seat that has not answered.
- **Let in a second identity.**

## Appended 2026-11-25 — Services, and the tunnels in Doors, from the watchtower

The rail gains **Services** (`g v`), between Work and Doors. Its one panel is served by **Himinbjörg**, Ymir's watchtower
app, which runs on the machine it watches. The tower measures every service in the register on the machine that runs
it (by systemd unit, container or port), every container the register does not name, the Cloudflare tunnels, and the
host. It publishes the readings as JSON doors in this hall's own shape. The hall reads them; it measures nothing twice.

**Doors** now ends with the Cloudflare tunnels: connected or dead, and whether anything answers behind each. A tunnel
this machine carries is judged (red when dead or empty). Another machine's is shown, quiet when connected and amber
when dead. Deleting a dead tunnel or its DNS record stays the operator's decision, never the page's.

When the tower does not answer, Services is **DOWN**, naming the install command (`bin/apps/apps.sh install
himinbjorg`). Doors still answers, with one amber `tunnels — unmeasured` row. Every row from the tower passes the same
cleaner as a declared JSON door (`doors.clean_door`), so no address reaches the page.

Prove it: `python3 apps/valaskjalf/tests/test_tower.py` (5 tests, against a fake tower on a free loopback port).

## CHANGE LOG

- 2026-12-11 — the board (Plane) left Gimlé (plan 359, at the operator's word): the Board panel, its rail section
  (`g b`), the card acts (make it a card · tick · move · assign · comment) and the board's two secret keys are gone.
  Every other panel and act is unchanged. Was: "Status · Council · Alarms · Board · Mail · Crons · Work · Doors", and
  a *His board* row read from Plane with `VALASKJALF_BOARD_PLACE`. Fix note:
  `docs/fixes/board/2026-12-11-plane-leaves-gimle.md`.
