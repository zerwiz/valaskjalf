# 2026-11-23 — mail Done and Read in Valaskjalf (plan 352 part A)

The Allfather: *"how do we know if we have handled them or not? or if I have read them?"*

- **`Done`** on every mail row: asks one line *how* ("answered by phone", "filed in Acme/Clients"); writes an `evidence.yaml` row (thread key, how, who, when) through the new Ymir door `bin/mail/handle.sh`; the thread leaves *needs you*; a Rune records it; **Undo** appends a reversal.
- **`Read`** on every mail row and on opening a thread: marks the thread read in the store and removes Gmail's UNREAD label through the arm holder; the hall shows *read* at once.
- The lanes show *handled*; the glance counts *needs you* only for threads with no Done.
- `bin/mail/handle.sh`: the one door — `done`, `undo`, `list`, `check`. Append-only.

Tests: 40 (hall) + the new acts; all pass.
