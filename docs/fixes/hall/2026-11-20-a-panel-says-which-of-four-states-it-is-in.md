# A panel says which of four states it is in, and never shows a zero for a fault

**Component:** valaskjalf (`apps/valaskjalf/doors.py`, `static/hall.css`). **Date:** 2026-11-20. **Plan:** 334.

## What was wrong

The fleet has paid more than once for a panel that read `0` while its query was failing. A hall that reads
doors over several roads must say which road failed, not draw a number it does not have.

## What changed

| State | When | Drawn as |
|---|---|---|
| live | the door answered on this cycle | plain panel, chip `live · <age>` |
| cached | the door failed now, but answered before | dashed amber border, the age, the reason, the last rows dimmed |
| down | the door failed and never answered | red edge, DOWN in place of the number, the reason naming the road |
| unconfigured | the value the panel needs is unset | dotted, hatched panel, NOT SET, naming the value |

- The last good answer is kept on disk, so a restarted hall shows **cached**, not blank.
- Every panel's footer names the road: `local`, `local · cache` or `skip — <why>`.
- The morning sentence names a blind or stale panel **first**, and drops clauses whose count is zero.
- Any panel can be served by a JSON door declared as `VALASKJALF_DOOR_<ID>`, run without a shell. That is the seam
  the collector plugs into.
- Every row is redacted on the way in: addresses, full host names, ports and home owners are removed.

## Proof

Tests 1 to 8 in `apps/valaskjalf/tests/test_hall.py`. `shots.mjs --states` against a hall whose fleet door was
made to fail after one good reading, and whose unwired door names a missing binary, drew all four states at
1440×900 and at 390×844.
