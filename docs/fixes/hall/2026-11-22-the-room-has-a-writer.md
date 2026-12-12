# 2026-11-22 — the room has a writer, and a receipt (plan 334 phase E)

The Allfather typed *Hi* to three seats in Valaskjálf's room and got *"Not sent — the room has no writer here."*

- **His line goes out.** With `VALASKJALF_ROOM_SPEAKER` set, the hall is the one writer of his own room file, and every @seat named is handed to that seat's arm holder through the house road (`arm-send.sh`), signed `[from Allfather …, by his click in Valaskjálf]`.
- **A receipt comes back.** A line that names a seat now always carries an ask id, and the holder is told the exact answer to give (`answers <id>: RECEIVED — …`, plan 350 B). The room already pairs an answer with its ask, so the receipt shows under his line.
- **The noise is folded.** Lines from quiet speakers (`VALASKJALF_ROOM_QUIET`, default `review-watch`) older than `VALASKJALF_ROOM_QUIET_HOURS` (default 6) are left out, and their asks never count as his open asks; the count folded is returned.

Test: `apps/valaskjalf/tests/test_room_door.py`; the hall's 30 tests still pass.
