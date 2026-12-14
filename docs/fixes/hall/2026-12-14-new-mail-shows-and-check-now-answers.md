# New mail shows, Check mail now answers, and the stream comes back

**Symptom.** New mail did not appear on the Mail page; it listed only letters waiting on someone else. "Check mail
now" spun and never said what it found. The page said "polling every 15 s (stream shut)" and stayed there.

**Cause.** An incoming letter that asks nothing was in no lane, so it was hidden. The click started the job in the
background and reported nothing. A refused event stream is never retried by the browser.

**Fix.**

- An **Inbox** lane, first and default: everything that came in, newest first. Letters that owe no answer show as
  "no reply" for 14 days. "Needs you" counts the same rows as before.
- "Check mail now" waits for the job and says how many new messages it found, or that it failed.
- The page opens a new stream when one is refused, and when it comes back into view.

**Proof.** `tests/test_hall.py`: the two new mail tests.
