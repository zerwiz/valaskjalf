# 2026-12-11 — the panels say what was measured

Plan 408, part B. Each row read against a probe on the hall's machine.

| Panel | It said | The probe said | The fix |
|---|---|---|---|
| Fleet | no seat at the helm; every seat *unmeasured* | `rodd-arm.sh who` named a holder on four seats, each beating | the lease is the proof: a holder with no `herdr` pane is **held** |
| Drift | other seats "0 behind" | each seat counted against its own, maybe unfetched, `main` | the hall counts every pin against the `origin/main` it fetched; a pin it cannot count reads *not checked* |
| Work | 209 claims held | 5 held, 205 stale | the number is what is held now; stale claims are listed after, amber |
| A silent seat | "its road did not open" | — | the card names the road, when it is asked again, and a button runs `fleet-status.sh` for that seat |
| Vexa | a cached answer days old | nothing listens; the house has no Vexa of its own | *owed*, never red; only a loopback `VEXA_URL` is ever asked |

**Tests:** `apps/valaskjalf/tests/test_truth.py` (4), and the seat states in `test_hall.py`.
