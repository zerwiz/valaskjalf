# The leak audit before the first push

**Component:** move · **Date:** 2026-11-25 · **Plan:** Ymir's plan 371, part B

## Why there was an audit

The hall lived in the suite's private repository. A machine name in a test, a client in an example or a name in a
merge trailer harmed nobody there. Here every file and every old version is published, so the whole history was
read before the first push.

## What was read

- **Every commit message, author and committer** of the 13 commits that carry the hall.
- **Every version of every text file** in those commits (101 blobs), against the operator's deny list from his home,
  the fleet's machine and seat names, every person, client and company the home's registers name, private and
  tailnet addresses, mail addresses, home paths and tunnel names.
- **The current files**, through this repository's own gates (`public-guard`, `private-guard`, `secret-guard`,
  gitleaks).
- **The reference pictures**, by eye: they are the invented fixture hall (`tests/fixture_hall.py`), as their README says.

## What was found, and what was done

| Found | Where | Done |
|---|---|---|
| A trailer naming the operator and a machine | 6 commit messages | Removed from the messages while the history was cut (`git filter-repo --message-callback`) |
| A client's name in an example | the mail panel's *Done* prompt, one fix note | Replaced by an invented folder, in every version |
| Two seat names and a machine name | a comment, two tests | Replaced by the fixture's invented names (`bo`, `cy`, `host-a`), in every version |
| Four private addresses in redaction tests | `tests/test_hall.py` | Replaced by documentation addresses (`192.0.2.x`), in every version; `redact()` still removes them |
| Home paths written out, from a tilde or as a bare shelf of the home | 30 lines of docs and code | This commit: written with the variables `$YMIR_HOME` and `$HOME` in prose, and built from `os.path.expanduser("~")` in code (plan 293's rule: the variable is the design, the resolved path is the leak) |
| The home-path redaction knew only the Linux home folder | `doors.py`, `seatdoor.py` | It now also redacts a macOS home folder's owner |
| A vault file named in a docstring | `wires.py` | Reworded |

Every commit's author and committer is the GitHub noreply address. No secret shape was found by gitleaks over the
history.

## Proof

- `python3 tests/test_hall.py` → 30 tests OK; `python3 tests/test_room_door.py` → OK.
- `private-guard check <every text file> --surface public` → clean.
