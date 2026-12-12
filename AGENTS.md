# AGENTS.md — working on Valaskjálf

Valaskjálf is a fleet's command hall: one page, live, behind a sign-in, for one operator. Ymir installs it as an app
(`bin/apps/apps.sh install valaskjalf`). It reads the doors the house already has, and every action it offers goes
through one of them with fixed arguments.

## Before you change anything

- **This repository is public** (RULES/01). No secret, person, mailbox, client, host name, private address, tunnel
  name, login or home path, in any file, comment, fixture, commit message or author line. What the hall needs of
  those is read at run time from the operator's home and `~/.config/valaskjalf/valaskjalf.env`.
- **Seat the hooks once:** `bin/gates/install-hooks.sh`. Every commit and push then meets `bin/gates/run-gates.sh`.
- **Never edit a file listed in `VENDORED`.** Those are Ymir's gates, copied byte for byte. Change them in Ymir, then
  run `bin/gates/vendor-sync.sh --update <ymir-commit>`.
- **The deny list is never committed.** A seat reads it from the operator's home; CI reads the
  `VALASKJALF_DENY_LIST` secret, which `bin/gates/deny-seed.sh` writes from the home.

## How work leaves

- A branch and a pull request. Never a push to `main`; the pre-push hook refuses it.
- One fix note per change in `docs/fixes/<component>/`, and a test when behaviour changes.
- Stage named files only. No AI attribution anywhere.

## The commands

| Command | Does |
|---|---|
| `bin/gates/run-gates.sh staged` | The gates over what is staged (the pre-commit hook) |
| `bin/gates/run-gates.sh range <base> <head>` | The gates over what a push or pull request adds |
| `bin/gates/run-gates.sh tree` | Every tracked file, and gitleaks over the whole history (CI) |
| `bash tests/gates.test.sh` | Each gate refuses its planted fault, and a clean change passes |
| `bin/gates/vendor-sync.sh --check` | The borrowed gates still match Ymir |

## CHANGE LOG

- **2026-11-25** — written with the gates, before any code landed (Ymir's plan 371).
