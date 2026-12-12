# 2026-12-11 — the Doors header counts doors

The panel added dead tunnels into the number of bad doors and then wrote "of N doors" after it, so it could read
"18 of 5 doors not answering". Doors and tunnels are now counted apart:
`1 of 5 doors not answering · tunnels: 17 of 28 tunnels on this machine dead or empty`.

Test: `apps/valaskjalf/tests/test_tower.py` (`test_tunnels_are_never_counted_as_doors`).
