# Raise Valaskjálf behind the gate

This runbook puts the command hall on the host that serves the suite's gate, reachable only by the operator's
identity. Every step ends with a line that proves it worked.

> [!IMPORTANT]
> The hall carries machine names and the council's lines. It is opened **only** behind the gate, with **one**
> access rule naming one identity. It never gets a public route of its own, and it never binds beyond loopback.

## What it needs

- Python 3.10 or newer (standard library only).
- A checkout of this repository on the host, and the operator's home synced there.
- The gate and the proxy already serving the suite (`runbooks/install.md`).

## 1 · Write the environment file

Create `~/.config/valaskjalf/valaskjalf.env` from these key names. Fill the values on the host; never in git.

```
VALASKJALF_OPERATOR=<the operator's identity, as the gate names him>
VALASKJALF_OPERATOR_NAME=<the name the morning sentence uses>
YMIR_HOME=<the operator's home on this host>
GIMLE_YMIR_ROOT=<the Ymir runtime on this host>
```

**Proof:** `grep -c '^VALASKJALF_OPERATOR=' ~/.config/valaskjalf/valaskjalf.env` prints `1`.

## 2 · Install and start the unit

```
cp apps/valaskjalf/valaskjalf.service.example ~/.config/systemd/user/valaskjalf.service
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
readable only by you, and run `SHOTS_COOKIE_FILE=<that file> node apps/valaskjalf/tests/shots.mjs
https://<the suite>/valaskjalf <out-dir> <identity>`. Delete the file afterwards.

### 3a · Reading the other seats (the collector)

The fleet and workers panels ask **every seat** with a road in the fleet registry (`hodd/data/fleet.json`:
`user` and `tailnet`). The seat on which the hall runs is read in-process; every other seat is asked over ssh with
fixed arguments — `ssh -o BatchMode=yes <user>@<tailnet> python3 -` — and `apps/valaskjalf/seatdoor.py` handed on
stdin, so a seat needs Python 3 and its own Ymir runtime, and no Gimlé checkout. The door only reads.

**Proof:** `ssh <seat> python3 - < apps/valaskjalf/seatdoor.py` prints one JSON line with `holder`, `errands`
and `faults`.

## 4 · Prove the shell

```
python3 apps/valaskjalf/tests/test_hall.py
```

**Proof:** the last line is `OK`.

## If it does not work

| What you see | Why | What to do |
|---|---|---|
| `the hall lets nobody in: VALASKJALF_OPERATOR is not set` | the unit did not read the environment file | check the `EnvironmentFile=` path, then restart the unit |
| a panel reads **NOT SET** | its value is unset on this host | the panel names the value; set it in the environment file |
| a panel reads **DOWN** | its door did not answer | the panel names the road; run that door by hand on the host |
| a panel reads **cached** | its door stopped answering after it once did | the reason and the age are on the panel; the cache is in `~/.local/state/valaskjalf/` and is safe to delete |
