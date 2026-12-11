# 2026-11-25 — Valaskjálf reads the watchtower: a Services panel, and the tunnels in Doors

At the operator's word: the house's services and tunnels belong in the hall he already opens, not in a second
dashboard. Himinbjörg (Ymir's watchtower app) measures them on its own machine; the hall shows them.

- `apps/valaskjalf/wires.py`: `read_tower(door)` reads the tower's `/doors/<door>` on loopback
  (`VALASKJALF_HIMINBJORG_URL`, default port 3896). `read_services` serves the new **Services** panel. `read_doors`
  appends the tower's tunnel rows, sorts red first, and no longer returns early on an empty register.
- `apps/valaskjalf/doors.py`: the JSON door's row cleaner is one function, `clean_door`, used by the declared doors and
  the tower alike; `services` is a panel.
- `apps/valaskjalf/static/hall.js`: the rail's **Services** section (`g v`), its icon and its count.

Test: `apps/valaskjalf/tests/test_tower.py` (the panel's rows redacted, a 503 with its reason, an absent tower naming
the install, the tunnels in Doors, and Doors without a tower). `tests/test_hall.py` still passes: 30 tests.
