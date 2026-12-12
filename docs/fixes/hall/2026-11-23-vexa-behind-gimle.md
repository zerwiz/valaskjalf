# 2026-11-23 — Vexa behind Gimlé (plan 349, phases 0-2)

Vexa (meeting bots and transcription) runs on the heart (vexa-lite, port 8056). Gimlé now reads it and exposes it through the MCP:

- **Phase 0**: `read_vexa()` in doors.py reads Vexa's `/health` through its gateway. A "Vexa" panel in the hall shows status, bots and transcripts.
- **Phase 1**: `vexa_mint_key(email, name)` creates a Vexa user and mints a key for a member.
- **Phase 2**: seven Vexa tools in the Gimlé MCP (`vexa_status`, `vexa_mint_key`, `vexa_send_bot`, `vexa_stop_bot`, `vexa_list_meetings`, `vexa_get_transcript`, `vexa_search`), each taking the member's Vexa key.
- **Phase 3** (owed): a Valaskjálf panel showing my meetings, my bots, transcripts.

Tests: 40 (hall) pass. The panel is live on the heart.
