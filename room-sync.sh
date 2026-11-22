#!/usr/bin/env bash
# room-sync.sh — carry the room to the fleet without being blocked by this machine's own logs (2026-11-22).
#
# The heart writes append-only logs into the home (the Telegram log, the daily log) and leaves them uncommitted. When
# another machine pushes the same file, `home-sync.sh` refuses to merge, and the Allfather's room line stays here
# ("NOT carried yet"). For APPEND-ONLY files only (*.jsonl, $YMIR_HOME/hodd/memory/daily/*.md) this door keeps both sides:
# it sets this machine's copy aside, takes origin's, and appends back every line origin does not have — nothing is lost,
# nothing is rewritten (RULES/06). Any other overlapping file is left alone and the door says so.
#
#   room-sync.sh ship [<extra home path>…]   carry the room (and the healed logs), then push
#   room-sync.sh pull                        only bring the home current (the room's 2-minute timer)
# Config: YMIR_HOME (required) · VALASKJALF_ROOM_SPEAKER (the room file to ship; default allfather) ·
#         YMIR_ROOT (the runtime holding bin/vault/home-sync.sh; default $HOME/ymir-runtime).
set -u
H=${YMIR_HOME:?YMIR_HOME — the home to carry}
SYNC=${YMIR_ROOT:-$HOME/ymir-runtime}/bin/vault/home-sync.sh
SPEAKER=${VALASKJALF_ROOM_SPEAKER:-allfather}
MODE=${1:-ship}; shift || true
cd "$H" || exit 1
git fetch -q origin || { echo "room-sync: fetch failed" >&2; exit 1; }
healed=()
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
incoming=$(git diff --name-only HEAD origin/main)
local_changed=$( { git diff --name-only; git ls-files --others --exclude-standard; } | sort -u)
for f in $(comm -12 <(printf '%s\n' "$incoming" | sort -u) <(printf '%s\n' "$local_changed")); do
  case "$f" in
    *.jsonl|hodd/memory/daily/*.md) ;;
    *) echo "room-sync: $f changed here and upstream and is not append-only — left alone" >&2; continue ;;
  esac
  mkdir -p "$tmp/$(dirname "$f")"; cp "$f" "$tmp/$f"
  if git ls-files --error-unmatch "$f" >/dev/null 2>&1; then git checkout -q -- "$f"; else rm -f "$f"; fi
  healed+=("$f")
done
git -c user.name="${GIT_AUTHOR_NAME:-zerwiz}" -c user.email="${GIT_AUTHOR_EMAIL:-47485140+zerwiz@users.noreply.github.com}" \
  merge -q --no-edit origin/main 2>&1 | tail -1
for f in "${healed[@]}"; do
  [ -f "$f" ] || : > "$f"
  grep -vxF -f "$f" "$tmp/$f" | grep -v '^$' >> "$f" || true        # this machine's lines origin lacks, appended
done
[ "$MODE" = pull ] && { [ ${#healed[@]} -gt 0 ] && bash "$SYNC" ship "home: this machine's logs carried (room-sync)" "${healed[@]}"; exit 0; }
paths=("hodd/rooms/the-fleet/$SPEAKER.jsonl" "${healed[@]}" "$@")
bash "$SYNC" ship "room: the Allfather in the council" "${paths[@]}"
