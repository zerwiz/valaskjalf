# The hall lets in one identity, and his line goes only to a declared door

**Component:** valaskjalf (`apps/valaskjalf/server.py`). **Date:** 2026-11-20. **Plan:** 334, its laws.

## What was wrong

A command hall that shows machine names and the council must not be open to a second person. And a page that
can write must not be a page that can be made to run anything.

## What changed

- **One identity.** The gate's `Remote-User` must equal `VALASKJALF_OPERATOR` (else `GIMLE_OPERATOR`). A stranger
  gets 403. With neither value set, nobody enters, and the answer names the value.
- **Loopback only.** A wider bind is refused unless `VALASKJALF_ALLOW_WIDE_BIND=1` is set.
- **One write, to a declared door.** His council line is posted to `VALASKJALF_ROOM_DOOR` as JSON on stdin, with
  fixed arguments and no shell. Without the door, the hall answers `unconfigured` and the composer keeps the draft.
- **Same page only.** A write needs a header a cross-site form cannot set.
- **Headers.** A content security policy, `nosniff`, no referrer, and no framing.

## Proof

Tests 9 and 10 in `apps/valaskjalf/tests/test_hall.py`: no operator gives 503, a stranger and an absent identity
give 403, the operator gives 200. A write without the header gives 403, without a door 409, and with a stub door
the door receives his identity and the mentions. A bind to `0.0.0.0` exits 2.
