#!/usr/bin/env bash
# install.sh — make this release ready (the app contract; Ymir's bin/apps/apps.sh runs it).
#   install.sh          check Python, compile every module, write the config skeleton if there is none
#   install.sh --check  change nothing; exit 1 naming what is not right
# Works alone too: from a plain clone, `./install.sh` then `./start.sh`.
#
# The hall has no dependencies, so there is nothing to build. It never starts or restarts a service: the operator
# seats the unit once (valaskjalf.service.example), and Ymir restarts only a unit that runs from this app's home.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
case "$HERE" in */ymir-runtime/apps/*|*/ymir/apps/*)
  printf 'error: refusing to install inside a Ymir tree (%s) — an installed app has its own home\n' "$HERE" >&2; exit 1 ;;
esac
CONFIG="${YMIR_APP_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/valaskjalf}"
STATE="${YMIR_APP_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/valaskjalf}"
MODULES=(server.py doors.py wires.py acts.py seatdoor.py)

python_ok() {
  command -v python3 >/dev/null 2>&1 || { printf 'error: python3 is not installed (the hall needs 3.10+)\n' >&2; return 1; }
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || { printf 'error: python3 %s is too old (the hall needs 3.10+)\n' "$(python3 -c 'import platform; print(platform.python_version())')" >&2; return 1; }
}

compiled() {  # every module parses; nothing is written into the release
  python3 - "${MODULES[@]}" <<'PY'
import sys
for path in sys.argv[1:]:
    with open(path, encoding="utf-8") as fh:
        compile(fh.read(), path, "exec")
PY
}

if [ "${1-}" = --check ]; then
  python_ok
  for f in "${MODULES[@]}" static/index.html static/hall.js static/hall.css; do
    [ -f "$f" ] || { printf 'error: %s is missing from this release\n' "$f" >&2; exit 1; }
  done
  compiled || { printf 'error: a module does not compile\n' >&2; exit 1; }
  if [ -f "$CONFIG/valaskjalf.env" ] && ! grep -Eq '^VALASKJALF_OPERATOR=.+' "$CONFIG/valaskjalf.env"; then
    printf 'note: VALASKJALF_OPERATOR is empty in %s — the hall lets nobody in until it is set\n' "$CONFIG/valaskjalf.env"
  fi
  printf 'valaskjalf: ready (python %s, %s modules)\n' "$(python3 -c 'import platform; print(platform.python_version())')" "${#MODULES[@]}"
  exit 0
fi

python_ok
compiled
mkdir -p "$STATE" "$CONFIG"
# The config lives OUTSIDE the release, so no update or rollback touches it. A first install writes the key names
# with empty values; a file that already exists is never changed, and no value is ever written here.
if [ ! -f "$CONFIG/valaskjalf.env" ]; then
  umask 077
  cp valaskjalf.env.example "$CONFIG/valaskjalf.env"
  printf 'valaskjalf: wrote the key names to %s — fill VALASKJALF_OPERATOR before it lets anyone in\n' "$CONFIG/valaskjalf.env"
fi
printf 'valaskjalf: installed — ./start.sh raises the hall on 127.0.0.1:%s\n' "${VALASKJALF_PORT:-8495}"
