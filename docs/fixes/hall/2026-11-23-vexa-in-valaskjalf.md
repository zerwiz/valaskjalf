# 2026-11-23 — Vexa in Valaskjalf (plan 349, phases 0-2)

Vexa (meeting bots and transcription) runs on the heart (vexa-lite, port 8056, healthy). Gimlé now reads it:

- **Phase 0**: `read_vexa()` in doors.py reads Vexa's `/health` through its gateway, with the admin key from the vault. A "Vexa" panel in the hall shows status, bots and transcripts.
- **Phase 1**: per-member Vexa user and key minting on first Google sign-in (owed: the access list code).
- **Phase 2**: Gimlé's MCP proxies Vexa's MCP tools per member (owed: the proxy).
- **Phase 3**: a Valaskjálf panel showing my meetings, my bots, transcripts (owed).

Tests: 40 (hall) pass. The panel is live on the heart.
