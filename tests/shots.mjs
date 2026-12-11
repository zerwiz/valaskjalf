// shots.mjs — prove the hall's layout at the three sizes, by screenshot and by measurement.
//
//   node apps/valaskjalf/tests/shots.mjs <base-url> <out-dir> <identity> [--states]
//
// For each size it opens the real page with the identity the gate would pass (Remote-User), takes the
// screenshots, and measures what the brief demands:
//   · no horizontal scroll at any size
//   · on touch sizes, every visible control and row is at least 40 px tall
//   · phone: the composer's bottom edge sits above the on-screen keyboard
//   · tablet 768: the rail is icons (64 px), the glance is two columns
//   · laptop 1024: the rail is 240 px, two columns; landscape room is list | composer
// SHOTS_COOKIE_FILE names a file holding a signed-in session cookie (`name=value`) for a base behind the real
// gate; then no Remote-User header is sent, so the proof walks through the gate exactly as a browser does.
//   · desktop: the rail is 240 px, it narrows with Ctrl+B and the choice survives a reload
// A headless browser has no on-screen keyboard, so the phone keyboard is SIMULATED: the visual viewport is
// shrunk by 336 px (a common phone keyboard height) and a labelled block is drawn where the keyboard sits.
// The page's own visualViewport handler does the rest. Exit 1 if any measurement fails.
import { createRequire } from "node:module";
import fs from "node:fs";
// resolved through require so NODE_PATH (a global install) is honoured; ESM import ignores it
const { chromium } = createRequire(import.meta.url)("playwright");
import path from "node:path";

const [base, out, who] = process.argv.slice(2, 5);
const statesOnly = process.argv.includes("--states");
const cookie = process.env.SHOTS_COOKIE_FILE ? fs.readFileSync(process.env.SHOTS_COOKIE_FILE, "utf8").trim() : "";
if (!base || !out || !who) { console.error("usage: shots.mjs <base> <out> <identity> [--states]"); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const fails = [];
const ok = (cond, what) => { console.log(`${cond ? "PASS" : "FAIL"} ${what}`); if (!cond) fails.push(what); };

// SHOTS_CHROMIUM names a browser binary when the harness's own download is absent (e.g. /usr/bin/chromium)
const browser = await chromium.launch(process.env.SHOTS_CHROMIUM ? { executablePath: process.env.SHOTS_CHROMIUM } : {});
async function page(w, h, touch) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: touch ? 2 : 1,
    isMobile: touch && w < 768, hasTouch: touch, extraHTTPHeaders: cookie ? {} : { "Remote-User": who } });
  if (cookie) {
    const [name, ...rest] = cookie.split("=");
    await ctx.addCookies([{ name, value: rest.join("="), domain: new URL(base).hostname, path: "/", secure: true, httpOnly: true, sameSite: "Lax" }]);
  }
  const p = await ctx.newPage();
  await p.goto(base + "/#glance", { waitUntil: "networkidle" });
  await p.waitForSelector(".panel", { timeout: 20000 });
  await p.waitForTimeout(600);
  return { ctx, p };
}
const shot = (p, name, full = false) => p.screenshot({ path: path.join(out, name + ".png"), fullPage: full });
async function noHScroll(p, label) {
  // measured against the size asked for, not innerWidth: a phone widens its layout viewport to fit an overflow
  const [sw, iw] = await p.evaluate(() => [document.scrollingElement.scrollWidth, window.innerWidth]);
  const want = p.viewportSize().width;
  ok(sw <= want && iw <= want, `${label}: no horizontal scroll (scrollWidth ${sw}, layout ${iw} ≤ ${want})`);
}
async function rowsWhole(p, label) {
  const cut = await p.evaluate(() => [...document.querySelectorAll("#grid .panel .rows li")].filter((li) => {
    const box = li.closest(".rows").getBoundingClientRect(), r = li.getBoundingClientRect();
    return r.bottom > box.bottom + 1;
  }).length);
  ok(cut === 0, `${label}: no panel row is cut off by its panel (${cut} cut)`);
}
async function touchTargets(p, label) {
  const small = await p.evaluate(() => {
    const sel = "a, button, textarea, .rows li, .msg, [role=tab]";
    return [...document.querySelectorAll(sel)].filter((el) => {
      const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
      if (!r.width || !r.height || cs.visibility === "hidden" || el.closest("[hidden]")) return false;
      if (el.closest(".sentence") || el.closest(".attrib")) return false; // inline links in running prose
      return r.height < 40;
    }).map((el) => `${el.tagName.toLowerCase()}.${el.className}:${Math.round(el.getBoundingClientRect().height)}`);
  });
  ok(small.length === 0, `${label}: every control ≥ 40 px tall` + (small.length ? ` — ${small.slice(0, 6).join(" ")}` : ""));
}
const columns = (p) => p.evaluate(() => getComputedStyle(document.getElementById("grid")).gridTemplateColumns.split(" ").length);
const railWidth = (p) => p.evaluate(() => Math.round(document.getElementById("rail").getBoundingClientRect().width));

// --live: the wired hall at phone (390) and desk (1440) — the morning sentence first, every row clickable, the action
// sheet, the merge confirm (shown, NEVER clicked through), a toast, the room's composer, and a short clip at desk size.
// It fires no act that changes anything: the only act it sends is one the hall must refuse (a card on a board the
// machine cannot reach), so the toast is drawn without touching a real record. Run it against a hall on loopback.
if (process.argv.includes("--live")) {
  for (const [w, h, touch, tag] of [[1440, 900, false, "desk-1440"], [390, 844, true, "phone-390"]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: touch ? 2 : 1,
      isMobile: touch, hasTouch: touch, extraHTTPHeaders: { "Remote-User": who },
      recordVideo: touch || !process.env.SHOTS_VIDEO ? undefined : { dir: out, size: { width: w, height: h } } });
    const p = await ctx.newPage();
    await p.goto(base + "/#glance", { waitUntil: "domcontentloaded" });
    await p.waitForSelector("#grid .panel", { timeout: 30000 });
    await p.waitForFunction(() => document.querySelector(".road-dot.stream"), null, { timeout: 15000 }).catch(() => {});
    await p.waitForTimeout(800);
    await noHScroll(p, tag);
    const m = await p.evaluate(() => {
      const g = document.querySelector(".sentence .greet").getBoundingClientRect();
      return { greetTop: Math.round(g.top), greetSize: parseFloat(getComputedStyle(document.querySelector(".sentence .greet")).fontSize),
        clauses: document.querySelectorAll(".sentence .clause").length,
        rows: document.querySelectorAll("#grid .rows li").length, clickable: document.querySelectorAll("#grid .rows li.can").length,
        stream: !!document.querySelector(".road-dot.stream") };
    });
    ok(m.greetTop < 140, `${tag}: the morning greeting is the first thing on the page (top ${m.greetTop} px)`);
    ok(m.greetSize >= 30, `${tag}: the greeting has room (${m.greetSize} px)`);
    ok(m.clauses >= 1, `${tag}: the sentence's clauses stand on their own lines (${m.clauses})`);
    ok(m.rows > 0 && m.clickable === m.rows, `${tag}: every glance row does something when clicked (${m.clickable}/${m.rows})`);
    ok(m.stream, `${tag}: the page hears the hall over the live stream`);
    await shot(p, `${tag}-after-glance`);
    await shot(p, `${tag}-after-glance-full`, true);
    // an alarm row → its actions
    await p.click("#panel-now li.can >> nth=0"); await p.waitForSelector("#sheet:not([hidden]) .acts"); await p.waitForTimeout(300);
    await shot(p, `${tag}-after-alarm-actions`);
    // a refused act draws the toast, and changes nothing: a card on a board this machine cannot reach
    await p.click('#sheet button.act:has-text("Make it a card")'); await p.waitForSelector(".toast.show"); await p.waitForTimeout(1500);
    await shot(p, `${tag}-after-toast`);
    // a PR → the merge confirm, which shows the gates and whose hand it is; it is NOT clicked
    if (await p.locator("#panel-prs li.can").count()) {
      await p.click("#panel-prs li.can >> nth=0"); await p.waitForSelector("#sheet:not([hidden]) .acts");
      await p.click('#sheet button.act.merge'); await p.waitForSelector(".merge-box", { timeout: 20000 }); await p.waitForTimeout(300);
      await shot(p, `${tag}-after-merge-confirm`);
      await p.keyboard.press("Escape");
    }
    // a seat → its actions
    await p.click("#panel-fleet li.can >> nth=0"); await p.waitForSelector("#sheet:not([hidden]) .acts"); await p.waitForTimeout(250);
    await shot(p, `${tag}-after-seat-actions`); await p.keyboard.press("Escape");
    // a section
    await p.goto(base + "/#section/alarms", { waitUntil: "domcontentloaded" }); await p.waitForTimeout(900);
    await shot(p, `${tag}-after-alarms`);
    await p.goto(base + "/#room", { waitUntil: "domcontentloaded" }); await p.waitForSelector("#messages .msg", { timeout: 20000 }); await p.waitForTimeout(500);
    await shot(p, `${tag}-after-room`);
    if (!touch) { await p.keyboard.press("?"); await p.waitForTimeout(300); await shot(p, `${tag}-after-keys`); }
    await ctx.close();
  }
  await browser.close();
  console.log(fails.length ? `${fails.length} FAILED` : "all measurements passed");
  process.exit(fails.length ? 1 : 0);
}

if (statesOnly) {
  for (const [w, h, touch, tag] of [[1440, 900, false, "desktop-1440x900"], [390, 844, true, "phone-390x844"]]) {
    const { ctx, p } = await page(w, h, touch);
    const states = await p.evaluate(() => [...document.querySelectorAll("#grid .panel")].map((e) => e.dataset.state));
    ok(["live", "cached", "down", "unconfigured"].every((s) => states.includes(s)), `${tag}: all four states drawn (${states.join(", ")})`);
    await shot(p, `${tag}-four-states`, true);
    await ctx.close();
  }
} else {
  // ── DESKTOP 1440×900 ──
  {
    const { ctx, p } = await page(1440, 900, false);
    ok((await railWidth(p)) === 240, `desktop: rail is 240 px (${await railWidth(p)})`);
    ok((await columns(p)) === 3, `desktop: glance in three columns (${await columns(p)})`);
    await noHScroll(p, "desktop"); await rowsWhole(p, "desktop");
    await shot(p, "desktop-1440x900-glance");
    await shot(p, "desktop-1440x900-glance-full", true);
    await p.click('#grid .more >> nth=0'); await p.waitForSelector("#sheet:not([hidden])"); await p.waitForTimeout(300);
    await shot(p, "desktop-1440x900-side-sheet"); await p.keyboard.press("Escape");
    await p.keyboard.press("Control+b"); await p.waitForTimeout(200);
    ok((await railWidth(p)) === 64, `desktop: Ctrl+B narrows the rail to icons (${await railWidth(p)})`);
    await p.hover('.rail-item[data-sec="council"]'); await p.waitForTimeout(200);
    await shot(p, "desktop-1440x900-rail-icons-tooltip");
    await p.reload({ waitUntil: "networkidle" }); await p.waitForTimeout(400);
    ok((await railWidth(p)) === 64, "desktop: the narrowed rail survives a reload");
    await p.keyboard.press("Control+b"); await p.waitForTimeout(200);
    await p.goto(base + "/#room", { waitUntil: "networkidle" }); await p.waitForSelector("#messages .msg"); await p.waitForTimeout(500);
    await shot(p, "desktop-1440x900-room");
    await p.click("#messages .msg >> nth=-1"); await p.waitForSelector("#sheet:not([hidden])"); await p.waitForTimeout(300);
    await shot(p, "desktop-1440x900-room-thread-sheet"); await p.keyboard.press("Escape");
    await p.click("#mode-asks"); await p.waitForTimeout(300);
    await shot(p, "desktop-1440x900-ask-the-council");
    await ctx.close();
  }
  // ── TABLET 768×1024 and LAPTOP 1024×768 ──
  for (const [w, h] of [[768, 1024], [1024, 768]]) {
    const tag = `${w >= 1024 ? "laptop" : "tablet"}-${w}x${h}`;
    const { ctx, p } = await page(w, h, true);
    const wantRail = w >= 1024 ? 240 : 64;
    ok((await railWidth(p)) === wantRail, `${tag}: rail is ${wantRail === 64 ? "icons" : "240 px"}, not a drawer (${await railWidth(p)} px)`);
    ok((await columns(p)) === 2, `${tag}: glance in two columns (${await columns(p)})`);
    ok(await p.evaluate(() => getComputedStyle(document.getElementById("tabs")).display === "none"), `${tag}: no bottom tabs`);
    await noHScroll(p, tag); await touchTargets(p, tag); await rowsWhole(p, tag);
    await shot(p, `${tag}-glance`);
    await p.hover('.rail-item[data-sec="work"]'); await p.waitForTimeout(200);
    await shot(p, `${tag}-rail-tooltip`);
    await p.goto(base + "/#room", { waitUntil: "networkidle" }); await p.waitForSelector("#messages .msg"); await p.waitForTimeout(500);
    const side = await p.evaluate(() => {
      const l = document.getElementById("messages").getBoundingClientRect(), c = document.getElementById("composer").getBoundingClientRect();
      return { sideBySide: c.left >= l.right - 1, listW: Math.round(l.width), composerW: Math.round(c.width) };
    });
    if (w > h) ok(side.sideBySide, `${tag}: landscape room puts list | composer side by side (${side.listW} | ${side.composerW})`);
    else ok(!side.sideBySide, `${tag}: portrait room keeps the composer under the list`);
    await noHScroll(p, tag + " room"); await touchTargets(p, tag + " room");
    await shot(p, `${tag}-room`);
    await ctx.close();
  }
  // ── PHONE 390×844 ──
  {
    const tag = "phone-390x844";
    const { ctx, p } = await page(390, 844, true);
    ok(await p.evaluate(() => getComputedStyle(document.getElementById("tabs")).display !== "none"), `${tag}: bottom tab bar shown`);
    ok((await columns(p)) === 1, `${tag}: panels stack to one column`);
    await noHScroll(p, tag); await touchTargets(p, tag); await rowsWhole(p, tag);
    await shot(p, `${tag}-glance`);
    await shot(p, `${tag}-glance-full`, true);
    await p.click("#menu-btn"); await p.waitForTimeout(350);
    const drawerX = await p.evaluate(() => Math.round(document.getElementById("rail").getBoundingClientRect().left));
    ok(drawerX === 0, `${tag}: the rail opens as a drawer from the header`);
    await shot(p, `${tag}-drawer`);
    await p.click('.rail-item[data-sec="council"]'); await p.waitForTimeout(500);
    ok(await p.evaluate(() => !document.getElementById("shell").classList.contains("drawer-open")), `${tag}: the drawer closes on navigation`);
    await p.waitForSelector("#messages .msg"); await p.waitForTimeout(400);
    await touchTargets(p, tag + " room"); await noHScroll(p, tag + " room");
    await shot(p, `${tag}-room`);
    // the keyboard, simulated: shrink the visual viewport and let the page's handler move the composer
    await p.tap("#say");
    await p.evaluate(() => {
      const KB = 336, vv = window.visualViewport;
      Object.defineProperty(vv, "height", { configurable: true, get: () => window.innerHeight - KB });
      Object.defineProperty(vv, "offsetTop", { configurable: true, get: () => 0 });
      vv.dispatchEvent(new Event("resize"));
      const k = document.createElement("div");
      Object.assign(k.style, { position: "fixed", left: 0, right: 0, bottom: 0, height: KB + "px", zIndex: 99,
        background: "repeating-linear-gradient(0deg,#2a2a2e 0 52px,#232327 52px 56px)", color: "#aaa",
        font: "12px monospace", display: "grid", placeItems: "center" });
      k.textContent = "on-screen keyboard (simulated: visualViewport shrunk by 336 px)";
      document.body.appendChild(k);
    });
    await p.type("#say", "Morning @seat-b — what landed overnight?");
    await p.waitForTimeout(300);
    const kb = await p.evaluate(() => {
      const c = document.getElementById("composer").getBoundingClientRect();
      return { bottom: Math.round(c.bottom), kbTop: window.innerHeight - 336, tabs: getComputedStyle(document.getElementById("tabs")).display };
    });
    ok(kb.bottom <= kb.kbTop, `${tag}: composer sits above the keyboard (bottom ${kb.bottom} ≤ keyboard top ${kb.kbTop})`);
    ok(kb.tabs === "none", `${tag}: the tab bar steps aside while the keyboard is open`);
    await shot(p, `${tag}-room-keyboard-open`);
    await ctx.close();
  }
}
await browser.close();
console.log(fails.length ? `${fails.length} FAILED` : "all measurements passed");
process.exit(fails.length ? 1 : 0);
