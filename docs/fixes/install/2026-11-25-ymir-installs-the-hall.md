# Ymir installs the hall as an app

**Component:** install · **Date:** 2026-11-25 · **Plan:** Ymir's plan 371, part B

## What changed

The hall carries Ymir's app contract, so `bin/apps/apps.sh install valaskjalf` installs it into its own home
(`~/.local/share/ymir-apps/valaskjalf/`), never into a Ymir tree or the suite's deploy:

- `app.yaml` names the app, its loopback port, its unit, its state and config folders, and the Ymir doors it reads.
- `install.sh` checks for Python 3.10+, compiles every module, and on a first install writes the key names (no values)
  to `~/.config/valaskjalf/valaskjalf.env`. `install.sh --check` changes nothing. It never starts a service.
- `start.sh` raises the hall in the foreground with that environment file.
- `valaskjalf.env.example` lists the keys; `valaskjalf.service.example` now runs the installed release
  (`…/ymir-apps/valaskjalf/current/server.py`).
- The README and `docs/raise-behind-a-gate.md` say how to install, and every path names this repository's layout.

## Why

The operator's word: the hall is an app for Ymir with its own repository. An app in its own repo is found by
`bin/apps/app-path.sh` and updated, checked and rolled back by `bin/apps/apps.sh`, the same as every app that left.

## Owed

- On the heart, the running unit still runs the suite's deployed copy. Moving it to the installed release is one
  copy of the unit file and a restart, done by the helm after the release is proven.
- The suite's deploy stops carrying `apps/valaskjalf` once the installed hall serves: a separate change in the suite.
