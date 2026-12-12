# A WIP limit of three per seat, said in the sentence

**Component:** valaskjalf (`apps/valaskjalf/doors.py`, `read_seats_workers`, `morning_sentence`). **Date:**
2026-11-20. **Plan:** 334, at his rule *"an arm holder does fast work only, or it sends an Eindri"*.

## What was wrong

Nothing showed how many errands one seat was carrying at once. On the dev seat tonight there were twelve, and the
only way to see it was to count panes.

## What changed

- The workers panel counts each seat's working errands (working or asked-to-stop) against a limit.
  `VALASKJALF_WIP_LIMIT` sets it, and the default is 3.
- A seat over the limit gets a bronze row at the top of the panel, *"<seat>: 12 working — over the WIP limit
  of 3"*, and a clause in the morning sentence.
- An errand that says it is done but **not pushed** is a bronze row too, for 24 hours.
- *Asked to stop* is a bronze row, *asleep* is red, and *unmeasured* is amber.

The hall stops nothing. It names the queue, and he decides.

## Proof

The unit test gives one seat four working errands. The first row is the WIP row, and the sentence says
*"over the WIP limit on host-a"*.
