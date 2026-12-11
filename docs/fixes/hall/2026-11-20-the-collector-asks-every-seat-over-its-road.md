# The collector asks every seat over its road, and a silent seat keeps its last answer

**Component:** valaskjalf (`apps/valaskjalf/doors.py`, `Collector`). **Date:** 2026-11-20. **Plan:** 334, phase 2
(the collector), its part 3 gap 3 (*an unreachable seat is stale, never a zero*).

## What was wrong

The hall could see only the machine it ran on. On the heart, that meant no panes (herdr is not installed there),
no errands of the dev seats, and a status file shelf (`state/`) that git never carries.

## What changed

- The collector asks every seat in the fleet registry that has a road (`user` + `tailnet`). The local seat's door
  runs in-process. Every other seat gets `ssh -o BatchMode=yes <user>@<tailnet> python3 -`, with `seatdoor.py`
  handed on stdin. That is the road `arm-send.sh` already takes. The command has fixed arguments, and nothing the
  page shows becomes part of it.
- A seat that does not answer is **silent**. It keeps its last good answer with its age, and the ssh error text
  is never shown, because that text carries an address.
- A seat the registry marks `dark` is asked once an hour, not every cycle.
- The fleet and workers panels read the collector. When no seat answers at all, they fall back to the old local
  doors (`arm-send.sh --who`, `state/*.status`), and their note says which road answered.
- The panel's road line now names the road that answered: `local`, `door`, or both.
- The drift panel lists every other seat's pin as that seat counts it.
- A clock (`13:51`) is no longer redacted as an address. An address keeps no trailing port.

## Proof

The unit test puts one live seat and one silent seat in the collector. The silent seat keeps its holder with
*"last answer 10 min ago"* and shows no address. From the dev seat, the collector answered in 6 s: two seats over
their doors, one local, and two unreachable seats shown as silent.
