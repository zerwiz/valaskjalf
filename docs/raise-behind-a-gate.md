# Raise Valaskjálf behind the gate

This runbook puts the command hall on the host that serves the suite's gate, reachable only by the operator's
identity. Every step ends with a line that proves it worked.

> [!IMPORTANT]
> The hall carries machine names and the council's lines. It is opened **only** behind the gate, with **one**
> access rule naming one identity. It never gets a public route of its own, and it never binds beyond loopback.

## What it needs

- Python 3.10 or newer (standard library only).
- The hall installed by Ymir on the host (`bin/apps/apps.sh install valaskjalf`, into
  `~/.local/share/ymir-apps/valaskjalf/current`), and the operator's home synced there.
- The gate and the proxy already serving the suite (the suite's own install runbook).

## 1 · Write the environment file

The install wrote `~/.config/valaskjalf/valaskjalf.env` with the key names (`valaskjalf.env.example`). Fill at least these. Fill the values on the host; never in git.

```
VALASKJALF_OPERATOR=<the operator's identity, as the gate names him>
VALASKJALF_OPERATOR_NAME=<the name the morning sentence uses>
YMIR_HOME=<the operator's home on this host>
GIMLE_YMIR_ROOT=<the Ymir runtime on this host>
```

**Proof:** `grep -c '^VALASKJALF_OPERATOR=' ~/.config/valaskjalf/valaskjalf.env` prints `1`.

## 2 · Install and start the unit

```
cp ~/.local/share/ymir-apps/valaskjalf/current/valaskjalf.service.example ~/.config/systemd/user/valaskjalf.service
systemctl --user daemon-reload
systemctl --user enable --now valaskjalf
```

**Proof:** `curl -s 127.0.0.1:8495/health` prints `ok`, and `curl -s -o /dev/null -w '%{http_code}' 127.0.0.1:8495/`
prints `403` (no identity, no entry).

## 3 · Route it through the gate

The hall is a **path on the suite's portal**, behind the same sign-in as the desk: the portal asks the sign-in
door (`/api/authz`, the session Dex issued) before every request, and passes the person it found as `Remote-User`.
Add this block to the portal's Caddyfile **above** the final catch-all `handle`, next to `handle /desk*`:

```
redir /valaskjalf /valaskjalf/ 308
handle_path /valaskjalf/* {
    forward_auth <the sign-in door> {
        uri /api/authz
        copy_headers Remote-User Remote-Groups Remote-Name Remote-Email
        header_up X-Forwarded-Method {method}
        header_up X-Forwarded-Proto https
        header_up X-Forwarded-Host {host}
        header_up X-Forwarded-Uri {http.request.orig_uri}
        header_up X-Original-URL https://{host}{http.request.orig_uri}
    }
    reverse_proxy 127.0.0.1:8495
}
```

`handle_path` strips `/valaskjalf` before the hall sees the request, and the page asks for its files and doors by
relative address, so the same page works at `/` on loopback and at `/valaskjalf/` behind the portal. The sign-in
door decides who is signed in; the hall decides who may enter, and it lets in one identity
(`VALASKJALF_OPERATOR`). Anyone else the suite invites gets `this hall is not yours to enter`.

Back up the Caddyfile first (`cp Caddyfile.portal Caddyfile.portal.bak-valaskjalf-<date>`), then restart the
portal so it reads the file (`docker restart <the portal container>`; its admin endpoint is off, so a reload is a
restart).

**Proof, from outside the host:**

- signed out, a browser is sent to the sign-in (`302` to `/oidc/start`), and a script gets `401`;
- signed in as him, `/valaskjalf/` opens the glance;
- signed in as anyone else, the hall answers `403 this hall is not yours to enter`.

The layout proof can walk the real gate: put a signed-in session cookie (`gimle_session=<value>`) in a file
readable only by you, and run `SHOTS_COOKIE_FILE=<that file> node tests/shots.mjs
https://<the suite>/valaskjalf <out-dir> <identity>`. Delete the file afterwards.

### 3a · Reading the other seats (the collector)

The fleet and workers panels ask **every seat** with a road in the fleet registry (`$YMIR_HOME/hodd/data/fleet.json`:
`user` and `tailnet`). The seat on which the hall runs is read in-process; every other seat is asked over ssh with
fixed arguments — `ssh -o BatchMode=yes <user>@<tailnet> python3 -` — and `seatdoor.py` handed on
stdin, so a seat needs Python 3 and its own Ymir runtime, and no Gimlé checkout. The door only reads.

**Proof:** `ssh <seat> python3 - < seatdoor.py` prints one JSON line with `holder`, `errands`
and `faults`.

## 4 · Prove the shell

```
python3 tests/test_hall.py
```

**Proof:** the last line is `OK`.

## If it does not work

| What you see | Why | What to do |
|---|---|---|
| `the hall lets nobody in: VALASKJALF_OPERATOR is not set` | the unit did not read the environment file | check the `EnvironmentFile=` path, then restart the unit |
| a panel reads **NOT SET** | its value is unset on this host | the panel names the value; set it in the environment file |
| a panel reads **DOWN** | its door did not answer | the panel names the road; run that door by hand on the host |
| a panel reads **cached** | its door stopped answering after it once did | the reason and the age are on the panel; the cache is in `~/.local/state/valaskjalf/` and is safe to delete |

## 2026-11-21 · Live, and every row acts

The hall now pushes changes over a stream, wires every panel, and acts on a click. The steps above still stand. These
are added after them.

### 5 · Let the stream through the portal

Server-Sent Events need the proxy to pass each event as it is written. Caddy does this for `text/event-stream` on its
own; say it out loud anyway, so a later edit cannot buffer it. In the block from step 3, change the last line:

```
    reverse_proxy 127.0.0.1:8495 {
        flush_interval -1
    }
```

Restart the portal as in step 3.

**Proof:** signed in as him, open `/valaskjalf/`. The top bar reads `live stream`, not `polling every 15 s`. From a
shell on the host, `curl -sN -H 'Remote-User: <his identity>' 127.0.0.1:8495/api/stream | head -3` prints
`retry: 4000` and an `event: glance` line.

### 6 · Name the doors the panels read

Add these key names to `~/.config/valaskjalf/valaskjalf.env`. Fill the values on the host; never in git.

```
VALASKJALF_GITHUB_REPOS=<owner/name,owner/name — the repos whose PRs he watches>
VALASKJALF_MERGE_LOGIN=<his GitHub login>
VALASKJALF_BOARD_PLACE=<workspace>/<project — his place on the board>
VALASKJALF_SECRETS_DOOR=<the vault's emit command — prints KEY=value; only PLANE_API_TOKEN and PLANE_API_BASE are kept>
VALASKJALF_ROOM_SPEAKER=<the name of his own file in the room>
VALASKJALF_ROOM_SYNC=<the home's sync command, which carries the room file to the fleet>
```

Then `systemctl --user restart valaskjalf`.

**Proof:** `curl -s -H 'Remote-User: <his identity>' 127.0.0.1:8495/api/glance | python3 -c 'import json,sys;
print({k:v["state"] for k,v in json.load(sys.stdin)["panels"].items()})'` prints `live` for every panel whose door
answers on the host. A panel that does not answer is `down` or `unconfigured`, and its reason names what it lacks.

### 7 · Make the merge his

The hall merges only under his GitHub login. On the heart, `gh` must be signed in as him:

```
gh auth status
```

**Proof:** `curl -s -H 'Remote-User: <his identity>' 127.0.0.1:8495/api/merge-identity` prints `"ok": true` and his
login. If it prints another person's login, the hall refuses every merge and the button says so; sign `gh` in as him
(`gh auth login`, by his own hand) before anything else.

### 8 · Prove it

```
python3 tests/test_hall.py
```

**Proof:** the last line is `OK`, after 26 tests. Among them, a wake line written to the home reaches the page over
the stream inside 2 s, and a merge under any login but his is refused.
