# Valaskjálf has a shell: a rail, a glance and a room

**Component:** valaskjalf (`apps/valaskjalf/`). **Date:** 2026-11-20. **Plan:** the operator's plan 334.

## What was wrong

The fleet had no command hall. Plan 334 named one and its panels, but nothing had been built. A first sketch
put everything on one page. At his word, it became three depths instead.

## What changed

| Depth | Behaviour now |
|---|---|
| The rail | 240 px: Status · Council · Board · Mail · Crons · Work · Doors. It narrows to icons with tooltips (`Ctrl+B` or the button at its foot), and the choice is kept on the device. |
| The glance | The default view and the only grid. The morning sentence first, composed from the counts. Then six fixed-height panels (fleet, now, workers, drift, refusals, unwired), each with one number, three rows and an *and the rest* link to a side sheet, never a new page. |
| The room | The council, full width. Lines carry `machine · harness · when`, and a missing stamp is shown as *unattributed*. Mention chips mark who a line wakes. *Ask the council* shows answers side by side and marks differing verdicts. A line opens its thread in a side sheet. The glance shows the last three lines and one way in. |

The server is the standard library only, binds loopback, and serves the page and four JSON doors.

## Proof

`python3 apps/valaskjalf/tests/test_hall.py` runs 14 tests and ends in `OK`.
`node apps/valaskjalf/tests/shots.mjs <base> <out> <identity>` passes 35 measurements at four sizes.

## What is still owed

> [!IMPORTANT]
> The collector (plan 334, phase 2) and the room's writer door (plan 334, phase E) are not built. Until they are,
> the hall reads only the machine it runs on, and the composer keeps his line as a draft and says why.
