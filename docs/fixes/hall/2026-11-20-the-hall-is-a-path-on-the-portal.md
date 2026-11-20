# The hall is a path on the suite's portal, at four breakpoints

**Component:** valaskjalf (`static/index.html`, `static/hall.js`, `static/hall.css`, `server.py`,
`runbooks/raise-valaskjalf.md`, `tests/shots.mjs`). **Date:** 2026-11-20. **Plan:** 334, and his word that day:
*"Valaskjálf must be online so I can see it."*

## What was wrong

- The page asked for `/static/…` and `/api/…` by absolute address, so it worked only at the root of a host of
  its own.
- The runbook asked for a new host name and a new gate rule, both of which need the operator's own hands.
- The default port, 8491, collides with the suite's own growth proxy on the host that serves the gate.
- The layout tiers were 700, 1199 and 1399 px, not the plan's 390, 768, 1024 and 1440.

## What changed

- Every request the page makes is **relative**. The same page works at `/` on loopback and at `/valaskjalf/`
  behind the portal, where `handle_path` strips the prefix before the hall sees it.
- The runbook routes the hall as a **path on the portal**, behind the same sign-in door as the desk (`/api/authz`,
  the session Dex issued). The sign-in door decides who is signed in. The hall then lets in one identity
  (`VALASKJALF_OPERATOR`), and anyone else the suite invites gets 403.
- The default port is **8495**.
- The tiers are phone up to 767 px (proved at 390), tablet 768 to 1023 (icon rail, two columns), laptop 1024 to
  1439 (240 px rail, two columns, landscape room side by side), and desktop from 1440 (three columns).
- A seat's state is a badge on its row and on its mention chip. Mentioning a working seat says *"is in a task — the
  line will wait in its queue; or send an Eindri instead"*. A silent or asleep seat *"cannot answer now"*.
- The layout proof can walk the real gate with a signed-in cookie (`SHOTS_COOKIE_FILE`), and sends no
  `Remote-User` header when it does.

## Proof

35 of 35 measurements pass on a loopback hall at 1440×900, 1024×768, 768×1024 and 390×844. That includes the
laptop's 240 px rail with list and composer side by side (404 | 320), and the phone composer above a simulated
keyboard.
