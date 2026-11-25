#!/usr/bin/env bash
# start.sh — raise the hall in the foreground, on loopback, with the operator's own environment file.
# The unit (valaskjalf.service.example) does the same for a seat that keeps it up.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG="${YMIR_APP_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/valaskjalf}"
[ -f "$CONFIG/valaskjalf.env" ] && { set -a; . "$CONFIG/valaskjalf.env"; set +a; }
exec python3 "$HERE/server.py" "$@"
