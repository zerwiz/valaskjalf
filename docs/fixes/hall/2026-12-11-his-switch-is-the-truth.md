# 2026-12-11 — his switch is the truth: off by you, never red

Plan 408, part B, item 6 (plan 404's law in the hall). On 2026-12-10 the hall painted services the operator had
switched off at the desk as broken, beside thirteen loud alarms about the same switched-off surfaces.

## What was wrong

The desk has recorded his switch since 2026-12-06 (`bin/gimle-svc stop` leaves a mark in
`~/.local/state/gimle/switched-off/<name>`), but the hall never read it. A door he had turned off was probed,
found shut, painted red or amber and counted in the rail; an alarm about its address counted as loud.

## The fix

- **`wires.switched_off()`** reads his switch three ways: the marks (`GIMLE_SWITCH_DIR`), each service's address
  from `gimle-svc off --json`, and the desk's `state/desk-switches.json` once plan 404 writes it (a later *on*
  wins). Read at most every 30 s. A road that cannot be read adds nothing; it never makes a service look off.
- **Doors:** a shut door whose service he switched off reads `<door> — off by you`, with the `off` mark, no tone,
  and is left out of the number; the header says `· N off by you`. A door marked off that answers anyway says so.
- **Services and the tunnels** (the watchtower's rows): a row about a switched-off service loses its alarm colour
  and leaves the count.
- **Now and Repeats:** an alarm that names the address of a switched-off service stays visible, quiet, marked
  *off by you*, and is not counted as loud. An alarm is matched only by an address it names, never by a bare
  word, so a real failure still rings.
- **The marks' colour:** `idle`, `held` and the new `off` read `--bone-dim` (5.8:1 on the panel). They read
  `--bone-faint` before, 3.1:1, under AA.

## Proof

- `python3 apps/valaskjalf/tests/test_switch.py`: 9 tests (the three roads, the door, a real failure still red,
  Now, the watchtower rows, nothing off when no road answers, and the cloth: the marks wear tokens only and the
  script carries no raw colour or font).
- Screenshots of the fixture hall (invented names) at 1440 and 390 px, real Chromium, no page errors, contrast
  5.84:1, rows 48 px and 58 px tall, no sideways scroll: `docs/reference/valaskjalf-2026-12-11-off-by-you/`.

**Takes effect** when the hall runs this release (a restart of `valaskjalf.service`).
