# 2026-12-11 — the desk and share doors answer at their registered address

Plan 408, part C. The hall's door probe read two healthy services as broken since 2026-11-25.

| Door | Registered address | What happened | The fix |
|---|---|---|---|
| share | `…/share` | the service answered `GET /health` locally, but the edge routes only `/share…` to it, and a `GET` there was 404 | `GET /share` says the door is up; sharing stays a `POST` that names a person |
| desk | the MCP host's root | the MCP serves `/mcp` and `/health`; the root was 404 | `GET /` says the door is up and that it speaks `POST /mcp` |

The register was right in both cases; each service lacked the route.

**Test:** `python3 desk/tests/test_root_doors.py`.
**Takes effect** when `gimle-share.service` and `gimle-mcp.service` run this release.
