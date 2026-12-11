# 2026-12-11 — the hall rests when nobody looks

Plan 408, part D. Measured on the hall's machine: about 400 MB and a tenth of a core all day, with no page open.

## What cost it

Every panel kept its own fast clock for an empty room; every worker's status line re-asked **every** seat over ssh,
and three of those roads were down; and each refresh started a new thread, so the C allocator grew a memory pool per
thread.

## The fix

- **Rest.** With no page open, only the panels that feed alarms and the morning sentence are read, every 5 minutes
  (`VALASKJALF_REST_SECONDS`). A page that opens reads everything at once. The file watcher sleeps while resting.
- **A status file opens no road.** It re-reads this seat only, at most every 10 s (`VALASKJALF_HERE_SECONDS`).
- **A dead road backs off:** 2, then 5, then every 10 minutes. The seat's card keeps its last answer and its age.
- **Four panel workers and four seat workers**, kept, instead of a new thread per refresh.
- `MALLOC_ARENA_MAX=2` in the unit.

## Proof

`python3 apps/valaskjalf/tests/test_rest.py` — 5 tests. The unit's memory and CPU, before and after, are measured in
`runbooks/raise-valaskjalf.md`.
