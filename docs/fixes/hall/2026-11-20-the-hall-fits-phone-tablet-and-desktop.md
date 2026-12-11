# The hall fits a phone, a tablet and a desktop, each with its own layout

**Component:** valaskjalf (`apps/valaskjalf/static/hall.css`, `hall.js`). **Date:** 2026-11-20. **Plan:** 334,
with the layout lessons of the voice plan's sidebar and drawer.

## What was wrong

The suite's earlier views had a composer that hid behind the phone's keyboard and a panel nobody could find. At
his word, the hall is proved on three kinds of screen, not two.

## What changed, per breakpoint

| Breakpoint | Layout |
|---|---|
| Phone, up to 700 px (proved at 390×844) | A bottom tab bar (Glance · Room). The rail is a drawer opened from the header, and it closes on navigation. Panels stack to one column. The composer is pinned above the tabs. When the keyboard opens, it moves to the keyboard's top edge, read from `visualViewport` and padded by `env(safe-area-inset-bottom)`, and the tabs step aside. |
| Tablet, 701 to 1199 px (proved at 768×1024 and 1024×768) | The rail is icons with tooltips, not a drawer. The glance is two columns. The room is full width. In landscape, the message list and the composer sit side by side. |
| Desktop, 1200 px and up (proved at 1440×900) | The rail is 240 px and pinned, and it narrows to icons with `Ctrl+B`. The choice survives a reload. The glance is three columns (two between 1200 and 1399 px). A thread opens in a side sheet. |

On every touch size, every control and row is at least 40 px tall, and nothing scrolls sideways.

## Proof

`node apps/valaskjalf/tests/shots.mjs <base> <out> <identity>` measures each of these and saves a screenshot per
size and view. 35 of 35 measurements pass. The phone keyboard is simulated in a headless browser by shrinking the
visual viewport by 336 px; the composer's bottom edge was at 502 px, above the keyboard's top at 508 px.
