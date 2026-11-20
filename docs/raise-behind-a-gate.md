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

**Proof:** `curl -s 127.0.0.1:8491/health` prints `ok`, and `curl -s -o /dev/null -w '%{http_code}' 127.0.0.1:8491/`
prints `403` (no identity, no entry).

## 3 · Route it through the gate

Add one site block to the proxy, with the same `forward_auth` the desk uses, so the gate establishes the identity
and passes it as `Remote-User`:

```
hall.example.org {
    forward_auth <the gate's address> {
        uri /api/authz/forward-auth
        copy_headers Remote-User Remote-Groups Remote-Name Remote-Email
    }
    reverse_proxy 127.0.0.1:8491
}
```

Then add **one** access rule to the gate, naming him alone, above any broader rule for the suite:

```
- domain: hall.example.org
  policy: two_factor
  subject: ['user:<the operator's identity>']
- domain: hall.example.org
  policy: deny
```

Reloading the proxy and the gate on the host needs the operator's own hands (`sudo` is his).

**Proof:** signed in as him, the address opens the glance. Signed in as anyone else, the hall answers
`this hall is not yours to enter`. Signed out, the gate's sign-in page appears.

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
