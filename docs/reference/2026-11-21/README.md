# Valaskjálf, before and after the hall went live (2026-11-21)

Every picture here is of a **fixture hall** (`apps/valaskjalf/tests/fixture_hall.py`): invented people (Ada, Bo,
Cy), invented machines (host-a, host-b, host-c) and invented mail. Nothing in them is a real person, machine or record.
"Before" is master at `de4fc1c`; "after" is the branch that made the hall live.

| File | What it shows |
|---|---|
| `desk-1440-before-glance.png` · `phone-390-before-glance.png` | the morning sentence as one paragraph; panels with no actions |
| `desk-1440-after-glance.png` · `phone-390-after-glance.png` | the greeting on its own line, each clause its own line and link; every row clickable; the live stream in the top bar |
| `desk-1440-after-alarm-actions.png` · `phone-390-after-alarm-actions.png` | an alarm's actions: acknowledge, silence, make it a card, open the source |
| `desk-1440-after-merge-confirm.png` | the merge confirm: the gates, the head, and the refusal when `gh` is not signed in as him |
| `phone-390-after-toast.png` | a toast naming what happened (here, a refusal that names the missing value) |
| `desk-1440-after-seat-actions.png` | a seat's actions: read its pane, send it a line, ask it to stop at a safe point |
| `desk-1440-after-room.png` | the council: reply, mention chips, *Ask the council* |
| `desk-1440-after-keys.png` | the keys (`?`) |
| `desk-clip-click-to-act.gif` | a clip: `j` to a row, Enter, `1` to acknowledge, the toast, `u` to undo, a line to a seat, the merge confirm |

Taken with `node apps/valaskjalf/tests/shots.mjs <base> <out> ada --live` against the fixture.
