# Raise your own Valaskjálf

One page, from nothing to a hall you can open. Each step ends with what you should see.

## What you need

- Linux with Python 3.10 or newer. The hall has no other dependency.
- A [Ymir](https://github.com/zerwiz/ymir) runtime and a private Ymir home. The panels read from them.
- To open it from another device: a sign-in gate in front that sets a `Remote-User` header (Gimlé's Authelia
  gate does). The hall itself listens on loopback only and refuses anyone the gate has not named.

## 1. Install

With Ymir:

```
ymir apps install valaskjalf
```

Without it, from a plain clone: `./install.sh`

**You should see** `valaskjalf: installed`, and a new `$HOME/.config/valaskjalf/valaskjalf.env` that only you can
read.

## 2. Say who may enter

In that file set `VALASKJALF_OPERATOR=` to the user name your gate sends. Empty, nobody gets in.

If your home is not in the default place, set `YMIR_HOME=` too.

**You should see** `./install.sh --check` print `valaskjalf: ready` with no note about the operator.

## 3. Raise it

To try it: `./start.sh` from the release. To keep it up:

```
cp valaskjalf.service.example $HOME/.config/systemd/user/valaskjalf.service
systemctl --user daemon-reload && systemctl --user enable --now valaskjalf
```

**You should see** `curl -s 127.0.0.1:8495/health` print `ok`.

## 4. Open it

Put the gate in front: [raise-behind-a-gate.md](raise-behind-a-gate.md).

**You should see** the sign-in page, then the hall. Every panel says which state it is in. A panel that reads
*unconfigured* names the setting it is missing; nothing is shown as zero because it could not be read.

## 5. Turn on the council (agent chat)

Set both in the env file, then restart:

```
VALASKJALF_ROOM_SPEAKER=<the name your lines are filed under>
VALASKJALF_ROOM_SYNC=<the release>/room-sync.sh
```

Agents answer in your home's repository from their own machines, so the hall's machine has to keep pulling it:
run `<the release>/room-sync.sh pull` every two minutes from a user timer.

**You should see** your line appear with its delivery: *woke* a seat, or *queued* when that seat's session has no
way to be woken and will read it at its next turn.

## Update and roll back

`ymir apps update valaskjalf` installs the newest release and keeps the last one;
`ymir apps rollback valaskjalf` goes back. Your env file is outside the release and is never touched.
