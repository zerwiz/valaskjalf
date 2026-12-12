# 2026-12-11 — the council's answers reach the room

The operator: "the chats there from the agents are not really working." Plan 408.

## What was wrong, measured on the hall's machine

1. **No answer could arrive.** A seat answers by pushing its room file. The hall's machine brings its home current
   with `room-sync.sh pull`, which kept both sides only for `*.jsonl` and daily logs. The Rune ledger is append-only
   too (`merge=union` in the home), and the machine always holds uncommitted Runes, so nearly every pull ended in
   `Aborting`. The home stood 12 commits behind.
2. **A line with no `@name` woke nobody.** A plain "Hi" was written to the file and never reached an agent.
3. **A wake was claimed when nobody was woken.** `rodd-arm.sh tell` queues the line and says when the holder's
   harness has no wake road; the hall reported it as handed.
4. **The answer was asked for on two roads.** The wake ended with the wire's own "answer with one command", which
   lands in a wake queue the room never reads.

## The fix

- The room reads this machine's files **and** `origin/main`'s, so an answer shows as soon as it is fetched, whatever
  state the tree is in. While a page is open and an ask is unanswered, the hall fetches every 20 seconds.
- `room_sync.py` (the `.sh` is now a one-line shim) treats every `merge=union` file as append-only. When a file that
  is not append-only stands in the way, it touches nothing and names the file.
- A line with no name goes to this seat's own helm, and the page says so.
- A queued line with no wake road is reported as *queued*, not *woken*.
- The wake says the answer goes in the room, with the exact line and the command that carries it.
- Carrying his line to the other seats runs in the background (a push can take a minute); a failure is said.

## Proof

`python3 apps/valaskjalf/tests/test_room_chat.py` — 5 tests against a real git origin and two clones.
