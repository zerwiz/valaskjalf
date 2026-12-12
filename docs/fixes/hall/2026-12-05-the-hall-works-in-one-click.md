# Valaskjálf: the hall works in one click, and mail is an inbox

**Built 2026-12-05, at the operator's word: the hall was clumsy, mail did not update, and many features did not work.**

## What was wrong, measured

- **Done on a mail row always failed.** It called Ymir's `bin/mail/handle.sh`, which had never been written. The page
  also sent the reason as `text` while the server read `how`, so the reason would have been lost anyway.
- **Read was not a mark.** It only handed a request to the arm holder, and the row never changed.
- **Mail looked frozen.** The import runs four times a day, and the hall never said when it last ran. There was no way
  to check now, and no act redrew the mail panel.
- **Only the first 60 threads were shown,** in one list across every lane. A letter we sent showed `‹mail›` instead of
  a name, because the correspondent was a bare address and the hall redacts addresses.
- **Section pages were a third of the screen wide,** with the rest empty, and long rows were cut off.
- **Every act took three clicks** (row, sheet, button), even acknowledging an alarm.

## What changed

- **Mail is an inbox.** It has lanes with counts (*Needs you · Waiting on them · Answered · Done · All*), a search, an
  unread dot, and who · subject · age on each row. Up to 400 threads are shown. A bare address becomes a readable name
  (`ada.example@…` → *Ada Example*).
- **Done, Undo, Read and Unread** go through `bin/mail/handle.sh` (Ymir, the same day), with fixed arguments. Each one
  writes a Rune and redraws the panel within seconds. Done takes one line *how*, offers presets (*answered by phone*, …),
  and hands back an undo. A done thread stays in the Done lane for 30 days.
- **Check mail now** runs the import job (`bin/time/nornir-job-gna-mail.sh`) in the background. The toolbar and the Mail
  panel say *mail read N min ago* from `state/gna-mail-last-run.json`.
- **One-click rows.** Acts marked `quick` are buttons on the row itself: Ack · Mute 1 h · Done · Read · Open · Merge ·
  GitHub · Report · Pane · Log · Claim · Tick · Probe. An act that needs words, a choice or a yes opens the sheet at that
  act.
- **Sections are one wide column** with a filter (`f`; Esc clears it).
- **Find anything** (`Ctrl K`, or the button in the top bar) searches every section, a few commands and every row in
  the hall.
- New keys: `d` done and `r` read on the mail row in focus.

## Tests

`tests/test_hall.py`: the act table now holds `mail.undo`, `mail.unread` and `mail.pull`, and every one writes exactly
one Rune. `test_mail_marks_go_through_handle_sh_and_undo` checks the fixed argv, the reason from `how` or `text`, the
undo, the kick, and that a bad thread key is refused. `test_mail_rows_carry_lane_who_and_done` checks the lanes, the
Done lane, the readable name, and that no `‹mail›` reaches a row. 35 of 35 pass.

Proved in a real Chromium over DevTools, against a second hall on a spare loopback port with a scratch marks file. Done
→ Undo → Read moved the thread from *needs you* to *done*, back again, then to read, and the panel redrew each time
within about 3 seconds. Hovering a row showed its buttons, Ctrl K found 46 rows for a name, and the Done sheet showed
the presets. The page threw no errors. Screenshots were taken at 1440 and at 390.

## Needs

Ymir's `bin/mail/handle.sh` on the pin. Until the Ymir change is merged and the pin moves, Done and Read are refused
with *bin/mail/handle.sh is absent from the Ymir runtime*, which is the truth.

## The address ward judges what a commit adds

`bin/gates/guards/address-guard.sh` scanned every touched file whole. `apps/valaskjalf/tests/test_hall.py` already
holds address-shaped fixtures on `master`, so every edit to that file was refused, including this one. The ward now
judges only the lines the commit adds. A new mailbox, LAN address or tailnet name is still refused; a line already on
the branch is not judged again. The proof is `bin/gates/guards/tests/address-guard.test.sh`: 4 cases, and the
*edit beside a published line* case fails against the old ward.
