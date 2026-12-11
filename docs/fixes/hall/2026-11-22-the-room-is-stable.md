# 2026-11-22 — the room is stable: a wake waits for its arm, and this machine's logs never block the room

The Allfather, after two failures in one morning (*"NOT carried yet"*, then *"not woken: no arm is held"*): *"this must be made more stable."*

**A wake waits for its arm.** When a seat's arm is away for a moment (its watcher restarting), the hand-off used to be refused and the line lost. Now it is queued in the hall's state (`pending-wakes.jsonl`) and a loop hands it on every 30 s, the moment the arm is back; the room says *waiting for @name*. A wake no arm takes within a day is dropped with a Rune saying so.

**This machine's logs never block the room.** `apps/valaskjalf/room-sync.sh` replaces the bare `home-sync.sh ship` as `VALASKJALF_ROOM_SYNC` and as the 2-minute pull. For append-only files only (`*.jsonl`, `$YMIR_HOME/hodd/memory/daily/*.md`) changed both here and upstream, it sets this machine's copy aside, takes origin's, and appends back every line origin lacks (RULES/06: nothing lost, nothing rewritten); anything else overlapping is left alone and named.

Tests: `tests/test_room_door.py` (a wake kept while the arm is away, handed when it returns); `room-sync.sh` proved on a scratch pair of repos (both sides' lines kept, the room line shipped).
