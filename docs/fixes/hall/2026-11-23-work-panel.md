# 2026-11-23 — the Work panel: who holds what, across the fleet

The Allfather: *"we need to know what machine and agent are working on what tasks so we don't work on the same tasks on different machines."*

Valaskjálf gains a **Work** panel: every claim held across the fleet (task key, role, seat, errand, state, age), read through `bin/agents/claim.sh list --fleet`. Stale and released claims are marked and offered, never stolen. Each row carries three actions: read the claim, steer its holder with one line, release it (the holder lets go). The glance counts work among the things that need him.

Also fixed: `bin/mail/handle.sh` now uses `door()` so the hall's tests can mock it.
