# The gates come first — before any code lands

**Component:** gates · **Date:** 2026-11-25 · **Plan:** Ymir's plan 371, part B

## What changed

The repository received its gates before any of the hall's code. They follow the road Himinbjörg's repository took
the same day (Ymir's plan 370), so the two apps are guarded alike:

- Ymir's own wards, vendored byte for byte with the libraries and word lists they read. `VENDORED` records the Ymir
  commit (`5a7847087c97`), and `bin/gates/vendor-sync.sh --check` proves the copies match it, from a local checkout
  or over https.
- One door, `bin/gates/run-gates.sh` (`staged`, `range`, `tree`), called by `.githooks/pre-commit`,
  `.githooks/pre-push` and `.github/workflows/gates.yml` alike.
- The deny list stays out of the tree. `bin/gates/deny-load.sh` builds a throwaway home from the
  `VALASKJALF_DENY_LIST` secret in CI, and `bin/gates/deny-seed.sh` writes that secret from the home.
- `tests/gates.test.sh` plants one fault per gate and proves it is refused: a key, a private env file, a secrets
  shelf, a personal mailbox, a private address, a fleet host, an operator word, a home path, a personal commit author,
  a vault copy, a gitleaks token, the CI deny-list road and a pull-request body, plus one clean change that passes.

## Why

The hall lived until now inside a private repository, where a host name or a login in a default did no harm. Here it
would be published. So the gates refuse a leak from the very first code commit (RULES/01).

## Proof

- `bash tests/gates.test.sh` → `gates_test: 15 passed, 0 failed`, with gitleaks 8.30.1 checksum-verified.
- `bin/gates/vendor-sync.sh --check` → `17 files in step with Ymir 5a7847087c97`.

## Owed

- The `VALASKJALF_DENY_LIST` Actions secret: `bin/gates/deny-seed.sh`, run by the operator from a seat with the home.
  Until it is set, CI judges the shapes (keys, addresses, mailboxes) and says it cannot judge his words.
