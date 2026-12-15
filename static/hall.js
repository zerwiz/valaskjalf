/* Valaskjálf — the hall's page. Plain script, no build. It reads the hall's own doors and draws three depths: the
   rail, the glance, the room. Every value it shows came from a door; a value the door did not give is drawn as a
   state (cached · down · unconfigured), never as a zero.

   LIVE. One EventSource (api/stream) pushes a panel the moment its source changes. While the stream is shut the
   page polls every 15 s, and the top bar says which road is answering. Every panel's age ticks each second.

   EVERY ROW DOES SOMETHING. A click (or Enter) on a row opens its actions; each goes to api/act, through a door that
   already exists, and each leaves a Rune. A toast names what was sent and where, with an undo where the door has
   one. Keys: j/k move · Enter open · a acknowledge · s silence · m merge · d done (mail) · f filter · Ctrl K find anything ·
   g then g/r/m/w/b/c/d/a go · ? the keys.

   ONE CLICK. The commonest act on each kind of row is a button on the row itself (Ack, Done, Merge…); the side sheet
   still holds every act. A section page is one wide column with a filter; the mail section is an inbox with lanes. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var shell = $("shell"), root = document.documentElement;

  var store = {                                   // per-device conveniences only; the page works without them
    get: function (k) { try { return window.localStorage.getItem("valaskjalf." + k); } catch (e) { return null; } },
    set: function (k, v) { try { window.localStorage.setItem("valaskjalf." + k, v); } catch (e) { /* private window */ } }
  };

  var ICONS = {
    status: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    council: '<path d="M4 5h16v10H9l-5 4z"/>',
    alarms: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 21h4"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    crons: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    work: '<path d="M4 20l6-6M14 4l6 6-8 8-6-6z"/>',
    vexa: '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3zM19 10v2a7 7 0 0 1-14 0v-2M12 19v3"/>',
    doors: '<rect x="5" y="3" width="14" height="18" rx="1"/><circle cx="15" cy="12" r="1"/>',
    services: '<rect x="3" y="4" width="18" height="6" rx="1"/><rect x="3" y="14" width="18" height="6" rx="1"/><circle cx="7" cy="7" r="1"/><circle cx="7" cy="17" r="1"/>'
  };
  var SECTIONS = [
    { id: "status", label: "Status", tip: "Status — the glance (g g)", route: "glance", key: "g" },
    { id: "council", label: "Council", tip: "Council — the room (g r)", route: "room", key: "r" },
    { id: "alarms", label: "Alarms", tip: "Alarms — now, repeats, refusals (g a)", route: "section/alarms", key: "a",
      panels: ["now", "repeats", "refusals"],
      intro: "What rang, what keeps ringing, and what the wards refused. Click a row to acknowledge it or silence it." },
    { id: "mail", label: "Mail", tip: "Mail — the lanes (g m)", route: "section/mail", panels: ["mail"], key: "m",
      intro: "Your inbox, newest first, and its lanes. Done closes a thread (with one line how), Read marks it read, and new mail reopens either. New mail arrives by itself; Check mail now reads the mailbox at once and says what it found." },
    { id: "crons", label: "Crons", tip: "Crons — every seat's clock (g c)", route: "section/crons", panels: ["crons"], key: "c",
      intro: "What each seat's clock runs. Click a clock for its log, a job to ask its seat to run it now." },
    { id: "work", label: "Work", tip: "Work — PRs, errands, drift (g w)", route: "section/work", panels: ["prs", "workers", "drift"], key: "w",
      intro: "Open pull requests and their gates, every errand and whether it landed, and how far the pin has drifted." },
    { id: "services", label: "Services", tip: "Services — everything the house runs (g v)", route: "section/services", panels: ["services"], key: "v",
      intro: "Every service and container, judged on its own machine by the watchtower (Himinbjörg): up · down · restarting · failed · off. Red first." },
    { id: "doors", label: "Doors", tip: "Doors — what is wired (g d)", route: "section/doors", panels: ["unwired"], key: "d",
      intro: "Every door in the services register, probed: answering · listening but unrouted · configured but stale · absent. Then every Cloudflare tunnel: connected or dead, and whether anything answers behind it." }
  ];
  var GLANCE = ["fleet", "now", "workers", "mail", "work", "vexa", "prs", "drift"];
  var VISIBLE_ROWS = 4;   // what a glance panel holds whole; the rest open in the side sheet

  var state = { glance: null, room: null, mode: "lines", wakes: [], route: "glance", road: "connecting",
                replyTo: null, hidden: {}, filter: "", mailLane: store.get("mailView") || "inbox" };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function getJSON(url) {
    return fetch(url, { credentials: "same-origin", cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("the hall answered " + r.status);
      return r.json();
    });
  }
  function post(url, body) {
    return fetch(url, { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Valaskjalf": "1" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
        return r.status === 202 && j.job ? waitJob(j.job) : { ok: r.ok, j: j }; }); });
  }
  /* A click still running after 45 s is answered 202 with a job (a tunnel cuts a request silent for ~125 s); the
     answer is asked for every two seconds until it is there. */
  function waitJob(job) {
    return new Promise(function (z) { setTimeout(z, 2000); }).then(function () {
      return fetch("api/job?id=" + encodeURIComponent(job), { credentials: "same-origin", cache: "no-store" })
        .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) {
          return r.status === 202 ? waitJob(job) : { ok: r.ok, j: j }; }); }, function () { return waitJob(job); });
    });
  }
  function secs(iso) { var t = Date.parse(iso); return isNaN(t) ? null : Math.max(0, Math.round((Date.now() - t) / 1000)); }
  function ageWords(s) {
    if (s == null) return "time unread";
    if (s < 90) return s + "s"; if (s < 5400) return Math.round(s / 60) + " min";
    if (s < 172800) return Math.round(s / 3600) + " h"; return Math.round(s / 86400) + " d";
  }
  function ago(iso) { var s = secs(iso); return s == null ? "time unread" : ageWords(s) + " ago"; }

  /* ── the rail ── */
  function drawRail() {
    $("rail-nav").innerHTML = SECTIONS.map(function (s) {
      return '<a class="rail-item" href="#' + s.route + '" data-sec="' + s.id + '" data-tip="' + esc(s.tip) + '" aria-label="' + esc(s.label) + '">' +
        '<span class="ico" aria-hidden="true"><svg viewBox="0 0 24 24">' + ICONS[s.id] + '</svg></span>' +
        '<span class="label">' + esc(s.label) + '</span><span class="count" data-count="' + s.id + '"></span></a>';
    }).join("");
  }
  function setRail(mode) {
    shell.setAttribute("data-rail", mode);
    var btn = $("rail-collapse"), wide = mode !== "icons";
    btn.setAttribute("aria-label", wide ? "Narrow the rail to icons" : "Widen the rail");
    btn.setAttribute("data-tip", wide ? "Narrow the rail (Ctrl+B)" : "Widen the rail (Ctrl+B)");
    btn.querySelector(".label").innerHTML = (wide ? "Narrow the rail" : "Widen the rail") + " <kbd>Ctrl B</kbd>";
    store.set("rail", mode);
  }
  function toggleRail() { setRail(shell.getAttribute("data-rail") === "icons" ? "full" : "icons"); }
  function isPhone() { return window.matchMedia("(max-width:767px)").matches; }
  function drawer(open) {
    shell.classList.toggle("drawer-open", open);
    $("scrim").hidden = !open;
    $("menu-btn").setAttribute("aria-expanded", open ? "true" : "false");
    if (open) { var first = document.querySelector(".rail-item"); if (first) first.focus(); }
  }

  /* ── routing: #glance · #room · #section/<id> ── */
  function route() {
    var h = (location.hash || "#glance").slice(1);
    var isSection = h.indexOf("section/") === 0;
    if (h !== "room" && !isSection) h = "glance";
    state.route = h;
    var sec = SECTIONS.filter(function (s) { return s.route === h; })[0] || SECTIONS[0];
    $("view-glance").hidden = h !== "glance";
    $("view-room").hidden = h !== "room";
    $("view-section").hidden = !isSection;
    document.querySelectorAll(".rail-item").forEach(function (a) {
      if (a.getAttribute("data-sec") === sec.id) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    $("tab-glance").removeAttribute("aria-current"); $("tab-room").removeAttribute("aria-current");
    $("tab-" + (h === "room" ? "room" : "glance")).setAttribute("aria-current", "page");
    var title = h === "room" ? "The room" : isSection ? sec.label : "The glance";
    $("view-title").textContent = title;
    document.title = title + " · Valaskjálf";
    if (isSection) { if (state.secShown !== sec.id) state.filter = ""; state.secShown = sec.id; drawSection(sec, true); } else state.secShown = "";
    if (h === "room") { if (state.room) drawRoom(); else loadRoom(); }
    if (isPhone()) drawer(false);
    window.scrollTo(0, 0);
  }

  /* ── the glance ── */
  function chipText(p) {
    if (p.state === "live") return "live · " + esc(ageWords(secs(p.measured_at)));
    if (p.state === "cached") return "cached · " + esc(ageWords(secs(p.measured_at))) + " old";
    return p.state === "down" ? "down" : "not set";
  }
  function hideKey(r) {
    var a = (r && r.act) || {};
    if (a.thread) return "mail:" + a.thread;
    return ((a.type === "alarm" || a.type === "wake") && a.key) || (r && r.ref) || "";
  }
  function matches(r, q) {
    if (!q) return true;
    var hay = (r.text + " " + r.meta).toLowerCase();
    return q.toLowerCase().split(/\s+/).every(function (w) { return !w || hay.indexOf(w) >= 0; });
  }
  function visibleRows(p, q) {
    return (p.rows || []).filter(function (r) { var k = hideKey(r); return !(k && state.hidden[k]) && matches(r, q); });
  }
  function panelHTML(p, full) {
    var live = p.state === "live" || p.state === "cached";
    var figure = live ? '<div class="figure"><b>' + esc(p.number) + '</b><span>' + esc(p.unit) + "</span></div>"
      : '<div class="figure"><b>' + (p.state === "down" ? "DOWN" : "NOT SET") + "</b></div>";
    var reason = "";
    if (p.state === "cached") reason = '<div class="reason">The door did not answer now: ' + esc(p.reason) + ". Showing its last answer.</div>";
    if (p.state === "down") reason = '<div class="reason">' + esc(p.reason) + "</div>";
    if (p.state === "unconfigured") {
      var parts = String(p.reason).split(" — ");
      reason = '<div class="reason">Needs <code>' + esc(parts[0]) + "</code>" + (parts[1] ? " — " + esc(parts.slice(1).join(" — ")) : "") + "</div>";
    }
    var list = visibleRows(p, full ? state.filter : ""), shown = full ? list : list.slice(0, VISIBLE_ROWS);
    var body = live ? (shown.length ? '<ul class="rows">' + shown.map(function (r) { return rowHTML(r, p.id, (p.rows || []).indexOf(r)); }).join("") + "</ul>"
      : '<p class="quiet">' + (full && state.filter ? "no row matches “" + esc(state.filter) + "”" : "nothing here — a quiet night") + "</p>") : "";
    var rest = list.length - shown.length;
    var extra = p.id === "prs" && live ? greenButton(p) : "";
    var more = rest > 0 ? '<button class="more" type="button" data-panel="' + p.id + '">and the rest · ' + rest + " more →</button>"
      : live && !full ? '<button class="more" type="button" data-panel="' + p.id + '">open →</button>' : "";
    return '<article class="panel ' + p.state + (full ? " full" : "") + '" data-state="' + p.state + '" id="panel-' + p.id + '" aria-label="' + esc(p.title) + ", " + p.state + '">' +
      '<div class="panel-head"><h2>' + esc(p.title) + '</h2><span class="chip" data-age="' + esc(p.measured_at || "") + '" data-st="' + p.state + '">' + chipText(p) + "</span></div>" +
      figure + reason + body +
      '<div class="panel-foot">' + (p.state === "live" ? "" : '<button class="more" type="button" data-report="' + esc(p.id) + '">report this →</button>') + more + extra + (p.pulled_at ? '<span class="fresh" data-pulled="' + esc(p.pulled_at) + '" title="when the mailbox itself was last read">' + pulledWords(p.pulled_at) + "</span>" : "") +
      '<span class="road" title="' + esc(p.note || "which road answered") + '">road: ' + esc(p.road) + "</span></div></article>";
  }
  /* green = measured green and approved, as the server reads it (wires.second_click_reasons): no reason listed in
     act.why. "no gates" and "running" are amber, never green — a green that was not measured is not a green. */
  function isGreen(a) { return !!a && Array.isArray(a.why) && a.why.length === 0 && a.gate_tone === "" && !a.draft; }
  function greenButton(p) {
    var green = (p.rows || []).filter(function (r) { return isGreen(r.act); });
    return green.length ? '<button class="more go" type="button" data-green="1">merge all green · ' + green.length + "</button>" : "";
  }
  var STATE_WORDS = { held: 1, idle: 1, working: 1, silent: 1, "asked-to-stop": 1, asleep: 1, unmeasured: 1, wip: 1, finished: 1, off: 1 };
  function badge(st) {
    if (!STATE_WORDS[st]) return "";
    var word = st === "wip" ? "over wip" : st === "finished" ? "unpushed" : st;
    return '<span class="st st-' + esc(st) + '">' + esc(word) + "</span>";
  }
  /* EVERY row acts: it opens a sheet with what its kind can do, plus put it away, hand it to an agent, open its PR */
  function rowHTML(r, pid, i) {
    return '<li class="' + esc(r.tone || "") + ' can" tabindex="0" role="button" data-p="' + esc(pid) + '" data-i="' + i + '" aria-haspopup="dialog"' +
      '><span class="t" title="' + esc(r.text) + '">' + badge(r.state) + esc(r.text) +
      '</span><span class="m" title="' + esc(r.meta) + '">' + esc(r.meta) + "</span>" + quickHTML(r, pid, i) + '<span class="go-ico" aria-hidden="true">›</span></li>';
  }
  function actionsFor(r, p) {
    var a = r.act || { type: "note" }, list = ACTIONS[a.type] ? ACTIONS[a.type](a, r, p) : [];
    var subject = ((p && p.title) || "row") + ": " + r.text + " (" + r.meta + ")";
    var ref = hideKey(r);
    var alarmLike = a.type === "alarm" || a.type === "wake";
    var keys = a.keys || (ref && !a.thread ? [ref] : []);
    var url = a.url || (String(r.text + " " + r.meta).match(/https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/\d+/) || [""])[0];
    if (url && !list.some(function (x) { return x.href === url; })) list.push({ label: "Open the pull request", quick: "PR", href: url });
    list.push({ label: "Let an agent mend it", quick: "Mend", kind: "alarm.mend",
      body: { subject: subject, keys: a.thread ? [] : keys, machine: a.machine || "" }, hide: a.thread ? "" : ref,
      confirm: "File this in the problem register and wake the arm holder" + (a.thread ? "?" : ", and put it away for a day?") });
    if (!a.thread && keys.length) {
      if (!alarmLike) list.push({ label: "Acknowledge (put it away)", key: "a", kind: "alarm.ack", body: { keys: keys, text: r.text }, hide: ref });
      list.push({ label: "Silence for a day (say why)", input: "Why can it wait a day?", field: "why", kind: "alarm.silence",
        body: { keys: keys, hours: 24, text: r.text }, hide: ref });
    }
    return list;
  }
  /* the row's own buttons: the acts marked quick, one click each (an act that needs words or a yes opens the sheet) */
  function quickHTML(r, pid, i) {
    var p = state.glance && state.glance.panels[pid], list;
    try { list = actionsFor(r, p); } catch (e) { return ""; }
    var out = list.map(function (x, n) {
      if (!x.quick || x.disabled || x.quick === "Mend") return "";
      if (x.href) return '<a class="q" href="' + esc(x.href) + '" target="_blank" rel="noopener noreferrer" title="' + esc(x.label) + '">' + esc(x.quick) + " ↗</a>";
      return '<button type="button" class="q' + (x.qtone ? " " + x.qtone : "") + '" data-q="' + n + '" data-qp="' + esc(pid) + '" data-qi="' + i + '" title="' + esc(x.label) + '">' + esc(x.quick) + "</button>";
    }).join("");
    return out ? '<span class="quick">' + out + "</span>" : "";
  }
  function pulledWords(iso) { var s = secs(iso); return s == null ? "" : "mail read " + ageWords(s) + " ago"; }
  function drawSentence(s) {
    var clauses = s.clauses.map(function (c) {
      var inner = esc(c.text), tone = c.tone ? " " + esc(c.tone) : "";
      return "<li class='clause" + tone + "'>" + (c.panel ? '<a href="#glance" data-jump="' + esc(c.panel) + '">' + inner + ' <span aria-hidden="true">→</span></a>' : inner) + "</li>";
    }).join("");
    $("sentence").innerHTML = '<p class="greet">' + esc(s.greeting) + '</p><ul class="clauses">' + clauses + "</ul>";
  }
  function drawGlance() {
    var g = state.glance; if (!g) return;
    drawSentence(g.sentence);
    $("grid").innerHTML = GLANCE.map(function (id) { return g.panels[id] ? panelHTML(g.panels[id]) : ""; }).join("");
    drawPeek(g.council);
    drawMeta();
    drawCounts();
    if (state.route.indexOf("section/") === 0) {
      var sec = SECTIONS.filter(function (s) { return s.route === state.route; })[0];
      if (sec) drawSection(sec);
    }
  }
  function drawMeta() {
    var g = state.glance; if (!g) return;
    var n = { live: 0, cached: 0, down: 0, unconfigured: 0 };
    Object.keys(g.panels).forEach(function (id) { n[g.panels[id].state]++; });
    $("top-meta").innerHTML = '<span class="road-dot ' + esc(state.road) + '" title="how the page hears the hall"></span>' +
      esc(state.road === "stream" ? "live stream" : state.road === "poll" ? "polling every 15 s (stream shut)" : "connecting…") +
      '<span class="counts" title="the state of the hall\'s panels, not of the doors"> · panels: ' + n.live + " live · " + n.cached + " cached · " + n.down + " down · " + n.unconfigured + " not set</span>";
  }
  function drawCounts() {
    var g = state.glance; if (!g) return;
    var P = g.panels;
    var needs = (P.workers.rows || []).filter(function (r) { return r.tone === "bronze"; }).length;
    setCount("status", needs || "", needs ? "bronze" : "");
    /* The rail counts what waits on him. The council's badge is its unanswered asks, never its line total (that
       read 44 on 2026-11-25 and looked like 44 things owed); the line total stays in the room's own header. */
    setCount("council", g.council && g.council.open_asks ? g.council.open_asks : "", "bronze");
    function num(id, tone) { var p = P[id]; setCount(id === "now" ? "alarms" : id === "prs" ? "work" : id === "unwired" ? "doors" : id, p && (p.state === "live" || p.state === "cached") && p.number ? p.number : "", tone || ""); }
    num("now", "bronze"); num("mail", "bronze"); num("prs"); num("crons", "red"); num("unwired", "bronze"); num("services", "bronze");
  }
  function setCount(sec, value, tone) {
    var el = document.querySelector('[data-count="' + sec + '"]'); if (!el) return;
    el.textContent = value === "" || value == null ? "" : value;
    el.className = "count" + (tone && value ? " " + tone : "");
    var item = el.parentNode, dot = item.querySelector(".dot");
    if (tone === "bronze" && value && !dot) { dot = document.createElement("i"); dot.className = "dot"; item.appendChild(dot); }
    if ((tone !== "bronze" || !value) && dot) dot.remove();
  }
  function drawPeek(c) {
    var el = $("council-peek");
    var head = '<div class="peek-head"><h2>Council</h2><span class="chip">' +
      (c.state === "live" ? esc(c.count) + " lines" + "" : esc(c.state)) +
      '</span>' + (c.state === "live" && c.open_asks ? '<button type="button" class="more" data-asks="1">' + esc(c.open_asks) + " asks unanswered →</button>" : "") + '<a class="open-room" href="#room">open the room →</a></div>';
    if (c.state !== "live") { el.innerHTML = head + '<div class="reason">' + esc(c.reason) + "</div>"; return; }
    el.innerHTML = head + (c.last.length ? '<ol class="messages">' + c.last.map(msgHTML).join("") + "</ol>"
      : '<p class="quiet">nothing here — a quiet night</p>');
    var b = $("tab-badge"); b.hidden = !c.open_asks; b.textContent = c.open_asks || "";
  }
  function drawSection(sec, fresh) {
    var g = state.glance;
    if (fresh || !$("filter")) {
      var isMail = sec.id === "mail";
      $("section-intro").innerHTML = '<p class="intro">' + esc(sec.intro || "") + "</p>" +
        '<div class="toolbar">' + (isMail ? '<div class="seg lanes" id="mail-lanes" role="tablist" aria-label="Mail lanes"></div>' : "") +
        '<label class="sr" for="filter">Filter these rows</label><input id="filter" class="filter" type="search" autocomplete="off" placeholder="' +
        (isMail ? "Search mail — a name, a subject" : "Filter these rows") + '  (f)" value="' + esc(state.filter) + '">' +
        (isMail ? '<button type="button" class="ghost pull" id="mail-pull" title="Read the mailbox now, ahead of the next timed read">↻ Check mail now</button>' +
          '<span class="fresh" id="mail-fresh"></span>' : "") + "</div>";
      $("filter").addEventListener("input", function () { state.filter = this.value; drawSection(sec, false); });
      if (isMail) $("mail-pull").addEventListener("click", pullMail);
    }
    if (!g) { $("section-grid").innerHTML = ""; return; }
    if (sec.id === "mail" && g.panels.mail) { drawMail(g.panels.mail); return; }
    $("section-grid").innerHTML = (sec.panels || []).map(function (id) { return g.panels[id] ? panelHTML(g.panels[id], true) : ""; }).join("");
  }

  /* ── the mail section: an inbox with lanes ── */
  var LANES = [["inbox", "Inbox"], ["needs-you", "Needs you"], ["waiting-on-them", "Waiting on them"], ["answered", "Answered"], ["done", "Done"], ["all", "All"]];
  function inLane(r, lane) { return lane === "all" || (lane === "inbox" ? !!r.act.inbound : r.act.lane === lane); }
  function drawMail(p) {
    var counts = p.counts || {}, lane = state.mailLane;
    var hidden = function (r) { var k = hideKey(r); return k && state.hidden[k]; };
    $("mail-lanes").innerHTML = LANES.map(function (l) {
      var n = (p.rows || []).filter(function (r) { return r.act && inLane(r, l[0]) && !hidden(r); }).length;
      return '<button type="button" role="tab" data-lane="' + l[0] + '" aria-selected="' + (lane === l[0]) + '">' + esc(l[1]) +
        ' <b class="' + (l[0] === "needs-you" && n ? "hot" : "") + '">' + n + "</b></button>";
    }).join("");
    var fresh = $("mail-fresh");
    if (fresh) { fresh.setAttribute("data-pulled", p.pulled_at || ""); fresh.textContent = state.pulling ? "checking the mailbox…" : state.pullSaid || pulledWords(p.pulled_at); }
    var head = '<div class="panel-head"><h2>Mail</h2><span class="chip" data-age="' + esc(p.measured_at || "") + '" data-st="' + p.state + '">' + chipText(p) + "</span></div>";
    if (p.state !== "live" && p.state !== "cached") {
      $("section-grid").innerHTML = '<article class="panel full ' + p.state + '" id="panel-mail">' + head + '<div class="reason">' + esc(p.reason) + "</div></article>";
      return;
    }
    var rows = (p.rows || []).map(function (r, i) { return { r: r, i: i }; }).filter(function (x) {
      return x.r.act && inLane(x.r, lane) && !hidden(x.r) && matches(x.r, state.filter);
    });
    if (lane === "inbox" || lane === "all") rows.sort(function (a, b) { return String(b.r.act.at || "").localeCompare(String(a.r.act.at || "")); });
    var empty = state.filter ? "no thread matches “" + esc(state.filter) + "”" : lane === "needs-you" ? "Nothing needs you. The inbox is clear." : "nothing in this lane";
    $("section-grid").innerHTML = '<article class="panel full mailbox ' + p.state + '" id="panel-mail">' + head +
      (p.state === "cached" ? '<div class="reason">The door did not answer now: ' + esc(p.reason) + ". Showing its last answer.</div>" : "") +
      (rows.length ? '<ul class="rows inbox">' + rows.map(function (x) { return mailRowHTML(x.r, x.i); }).join("") + "</ul>" : '<p class="quiet">' + empty + "</p>") +
      '<div class="panel-foot"><span class="note">' + rows.length + " shown · " + esc(p.number) + " " + esc(p.unit) + '</span><span class="road" title="' + esc(p.note || "") + '">road: ' + esc(p.road) + "</span></div></article>";
  }
  function mailRowHTML(r, i) {
    var a = r.act, who = a.who || r.text.split(" — ")[0], subj = a.subject || r.text;
    var days = a.age_days; var age = days == null ? "?" : days === 0 ? "today" : days + " d";
    var sub = a.lane === "done" ? "done · " + (a.how || "handled") : (a.messages || 0) + " msg" + (a.handled ? " · handled" : "") + (a.lane !== state.mailLane ? " · " + a.lane.replace(/-/g, " ") : "");
    return '<li class="can mrow' + (a.unread ? " unread" : "") + (r.tone ? " " + esc(r.tone) : "") + '" tabindex="0" role="button" data-p="mail" data-i="' + i + '" aria-haspopup="dialog">' +
      '<span class="udot" aria-label="' + (a.unread ? "unread" : "read") + '"></span>' +
      '<span class="who" title="' + esc(who) + '">' + esc(who) + "</span>" +
      '<span class="subj" title="' + esc(subj) + '">' + esc(subj) + '<span class="sub">' + esc(sub) + "</span></span>" +
      '<span class="sent">' + esc(age) + "</span>" + quickHTML(r, "mail", i) + "</li>";
  }
  function pullMail() {
    if (state.pulling) return;
    state.pulling = true; state.pullSaid = ""; var f = $("mail-fresh"); if (f) f.textContent = "checking the mailbox…";
    function done(words, tone) {
      state.pulling = false; state.pullSaid = words; toast(words, tone);
      var f = $("mail-fresh"); if (f) f.textContent = words;
      setTimeout(function () { if (state.pullSaid === words) state.pullSaid = ""; }, 60000);   // then the age again
      loadGlance();
    }
    post("api/act", { kind: "mail.pull" }).then(function (res) {
      done(res.ok ? res.j.said : "Not checked — " + (res.j.reason || "the hall refused"), res.ok ? "" : "red");
    }).catch(function () { done("Not checked — the hall did not answer", "red"); });
  }
  /* patch one panel where it is drawn, without redrawing the page */
  function patchPanel(view) {
    var g = state.glance; if (!g) return;
    g.panels[view.id] = view;
    if (view.id === "mail") {
      var t = Date.parse(view.measured_at || "");
      Object.keys(state.hidden).forEach(function (k) { if (k.indexOf("mail:") === 0 && t >= state.hidden[k] - 1000) delete state.hidden[k]; });
    }
    var sec = SECTIONS.filter(function (s) { return s.route === state.route; })[0];
    if (sec && (sec.panels || []).indexOf(view.id) >= 0) { drawSection(sec, false); drawMeta(); drawCounts(); return; }
    document.querySelectorAll("#panel-" + view.id).forEach(function (el) {
      var full = el.classList.contains("full");
      var tmp = document.createElement("div"); tmp.innerHTML = panelHTML(view, full);
      var fresh = tmp.firstChild; fresh.classList.add("flash");
      el.replaceWith(fresh);
      setTimeout(function () { fresh.classList.remove("flash"); }, 900);
    });
    drawMeta(); drawCounts();
  }
  function tickAges() {
    document.querySelectorAll("[data-pulled]").forEach(function (c) { if (!((state.pulling || state.pullSaid) && c.id === "mail-fresh")) c.textContent = pulledWords(c.getAttribute("data-pulled")); });
    document.querySelectorAll(".chip[data-age]").forEach(function (c) {
      var st = c.getAttribute("data-st"); var iso = c.getAttribute("data-age");
      if (st === "live") c.textContent = "live · " + ageWords(secs(iso));
      else if (st === "cached") c.textContent = "cached · " + ageWords(secs(iso)) + " old";
    });
  }

  /* ── the side sheet ── */
  var lastFocus = null;
  function openSheet(title, html) {
    if ($("sheet").hidden) lastFocus = document.activeElement;
    $("sheet-title").textContent = title;
    $("sheet-body").innerHTML = html;
    $("sheet").hidden = false; $("sheet-scrim").hidden = false;
    var first = $("sheet-body").querySelector("button.act, textarea, select");
    (first || $("sheet-close")).focus();
  }
  function closeSheet() {
    $("sheet").hidden = true; $("sheet-scrim").hidden = true;
    if (lastFocus && lastFocus.focus && document.contains(lastFocus)) lastFocus.focus();
  }
  function openPanel(id) {
    getJSON("api/panel/" + encodeURIComponent(id)).then(function (p) {
      state.glance.panels[id] = p;
      var head = '<p class="note">' + esc(p.state) + (p.measured_at ? " · measured " + esc(ago(p.measured_at)) : "") + " · road: " + esc(p.road) + "</p>";
      if (p.note) head += '<p class="note wrap">' + esc(p.note) + "</p>";
      if (id === "fleet" || id === "workers") head += '<div class="legend">' + ["held", "idle", "working", "silent", "asked-to-stop", "asleep"].map(badge).join("") +
        '<span>· a seat whose pane cannot be found is ' + badge("unmeasured") + "never guessed</span></div>";
      var rows = visibleRows(p);
      var body = rows.length ? '<ul class="rows">' + rows.map(function (r) { return rowHTML(r, id, (p.rows || []).indexOf(r)); }).join("") + "</ul>"
        : p.state === "live" || p.state === "cached" ? '<p class="quiet">nothing here — a quiet night</p>'
        : '<div class="reason">' + esc(p.reason) + "</div>";
      openSheet(p.title + (p.number != null ? " · " + p.number : ""), head + (id === "prs" ? greenButton(p) : "") + body);
    }).catch(function (e) { openSheet("Not read", '<div class="reason">' + esc(e.message) + "</div>"); });
  }

  /* ── actions: what each kind of row can do ── */
  function gmail(t) { return "https://mail.google.com/mail/u/0/#all/" + encodeURIComponent(t); }
  var ACTIONS = {
    alarm: function (a, r) {
      var keys = a.keys || [a.key], n = keys.length > 1 ? " all " + keys.length : "";
      var list = [
        { label: "Acknowledge" + n, key: "a", quick: "Ack", kind: "alarm.ack", body: { keys: keys, text: r.text }, hide: a.key },
        { label: "Silence" + n + " for 1 hour", key: "s", quick: "Mute 1 h", kind: "alarm.silence", body: { keys: keys, hours: 1, text: r.text }, hide: a.key }];
      if (a.members && a.members.length > 1) list.push({ label: "See all " + a.members.length + " lines", show: a.members.join("\n\n") });
      list.push({ label: "Open the source (the Runes line)", show: "The source: the Runes ledger ($YMIR_HOME/hodd/memory/runes_audit.md), carved by " + (a.actor || "?") + ".\n\n" + r.text + "\n\n" + r.meta });
      return list; },
    wake: function (a, r) { return [
      { label: "Acknowledge (leave the queue as it is; hide it here)", key: "a", quick: "Ack", kind: "alarm.ack", body: { key: a.key, text: r.text }, hide: a.key },
      { label: "Open the source (the wake line)", show: "The source: the wake queue (state/.wake-queue).\n\n" + r.text + "\n\n" + r.meta }]; },
    leftovers: function (a) { return [{ label: "See the " + a.count + " claims", show: (a.members || []).join("\n") }]; },
    seat: function (a) { return (a.state === "silent" ? [{ label: "Why is its road down? (fleet status)", quick: "Road", kind: "seat.road", body: { machine: a.machine }, read: true }] : []).concat([
      a.pane ? { label: "Read its pane's last lines", quick: "Pane", kind: "seat.read", body: { machine: a.machine, pane: a.pane }, read: true }
             : { label: "Read its pane — no pane recorded for this arm", disabled: true },
      { label: "Send it a line (the arm wire)", input: "Your line to the arm holder on " + a.machine, kind: "seat.tell", body: { machine: a.machine } },
      { label: "Ask it to stop at a safe point", kind: "seat.stop", body: { machine: a.machine }, confirm: "Ask the arm holder on " + a.machine + " to stop at a safe point?" },
      { label: "Mention it in the council", room: a.seat || a.machine }]); },
    errand: function (a) { var list = [
      { label: "Read its report", quick: "Report", kind: "errand.report", body: { id: a.id }, read: true },
      { label: "Steer it — one line into its pane", input: "One line to " + a.id, kind: "errand.steer", body: { id: a.id, machine: a.machine } }];
      if (a.asks || a.word === "needs-decision") list.splice(1, 0, { label: "Read its question", kind: "errand.question", body: { id: a.id }, read: true },
        { label: "Answer its question", input: "Your answer to " + a.id, kind: "errand.answer", body: { id: a.id, machine: a.machine } });
      list.push({ label: "Close it as done", kind: "errand.close", body: { id: a.id, machine: a.machine, terminal: "done" }, confirm: "Close " + a.id + " as done?" },
        { label: "Close it as failed", kind: "errand.close", body: { id: a.id, machine: a.machine, terminal: "failed" }, confirm: "Close " + a.id + " as failed?" });
      return list; },
    cron: function (a) { var list = [{ label: "Read " + a.machine + "'s cron log tail", quick: "Log", kind: "cron.tail", body: { machine: a.machine }, read: true }];
      if (a.job) list.push({ label: "Run " + a.job + " now (an ask to that seat)", kind: "cron.run", body: { machine: a.machine, job: a.job }, confirm: "Ask " + a.machine + " to run " + a.job + " now?" });
      return list; },
    pr: function (a) { return [
      { label: "Merge… (as you)", key: "m", quick: "Merge", qtone: "go", merge: a },
      a.url ? { label: "Open on GitHub", quick: "GitHub", href: a.url } : { label: "Open on GitHub — no link", disabled: true },
      { label: "Ask the heart's keeper to judge it", kind: "pr.judge", body: { repo: a.repo, number: a.number } }]; },
    vexa: function (a) { return [
      { label: "Probe Vexa now", kind: "door.probe", body: { id: "vexa" } }]; },
    work: function (a) { return [
      { label: "Read its claim", quick: "Claim", kind: "work.show", body: { key: a.key }, read: true },
      { label: "Steer the holder — one line", input: "Your line to the holder on " + a.seat, kind: "work.steer", body: { key: a.key, seat: a.seat } },
      { label: "Release it (the holder lets go)", kind: "work.release", body: { key: a.key, seat: a.seat }, confirm: "Release the claim on " + a.key + "?" }]; },
    mail: function (a) {
      var hk = "mail:" + a.thread, list = [];
      if (a.lane === "done") list.push({ label: "Undo Done — back to its lane", quick: "Undo", kind: "mail.undo", body: { thread: a.thread } });
      else list.push({ label: "Done — handled it (say how, or pick one)", key: "d", quick: "Done", qtone: "go", direct: { thread: a.thread, how: "handled" },
        input: "How it was handled (e.g. answered by phone, filed in Clients)", optional: true,
        presets: ["answered by phone", "answered in person", "no reply needed", "filed", "handled elsewhere"],
        kind: "mail.handle", body: { thread: a.thread }, hide: hk });
      list.push({ label: "Open the thread in Gmail", quick: "Open", href: gmail(a.thread) });
      list.push(a.unread ? { label: "Mark it read", key: "r", quick: "Read", kind: "mail.read", body: { thread: a.thread }, unread: false }
                         : { label: "Mark it unread", kind: "mail.unread", body: { thread: a.thread }, unread: true });
      return list.concat([
      { label: "Ask for a draft reply (waits for your approval; nothing is sent)", input: "What the reply should say (optional)", optional: true, kind: "mail.draft", body: { thread: a.thread, subject: a.subject } }]); },
    door: function (a) { return [{ label: "Probe every door now", key: "p", quick: "Probe", kind: "door.probe", body: { id: a.id } }]; },
    drift: function (a) { return [
      { label: "Ask " + a.machine + " to update its pin (build and flip a release from main)", kind: "seat.tell",
        body: { machine: a.machine, text: "update this seat's pin: build a release from origin/main and flip to it (bin/engine/release.sh), then say in the room what it runs now" },
        confirm: "Ask the arm holder on " + a.machine + " to update its pin? It is " + (a.behind == null ? "?" : a.behind) + " behind main." },
      { label: "Send " + a.machine + " a line", input: "Your line to the arm holder on " + a.machine, kind: "seat.tell", body: { machine: a.machine } }]; },
    panel: function (a) { return [{ label: "Open the " + a.panel + " panel", open: a.panel }]; }
  };
  var current = null;   // {row, panel, list}
  function rowOf(pid, i) {
    var p = state.glance && state.glance.panels[pid];
    return p && p.rows ? { p: p, r: p.rows[i] } : null;
  }
  function openActions(pid, i) {
    var hit = rowOf(pid, i); if (!hit || !hit.r) return;
    var a = hit.r.act || { type: "note" }, list = actionsFor(hit.r, hit.p);
    current = { pid: pid, i: i, row: hit.r, list: list };
    var html = '<div class="act-row ' + esc(hit.r.tone || "") + '"><div class="t">' + badge(hit.r.state) + esc(hit.r.text) + '</div><div class="m">' + esc(hit.r.meta) + "</div></div>" +
      '<div class="acts">' + list.map(function (x, n) {
        if (x.href) return '<a class="act" href="' + esc(x.href) + '" target="_blank" rel="noopener noreferrer"><kbd>' + (n + 1) + "</kbd>" + esc(x.label) + " ↗</a>";
        return '<button type="button" class="act' + (x.merge ? " merge" : "") + '" data-n="' + n + '"' + (x.disabled ? " disabled" : "") + "><kbd>" + (x.key || n + 1) + "</kbd>" + esc(x.label) + "</button>";
      }).join("") + "</div><div id='act-form'></div>" +
      '<p class="note wrap">Every action goes through a door the house already has and leaves a Rune. Nothing is deleted from here.</p>';
    openSheet(titleOf(a), html);
  }
  function titleOf(a) {
    return { alarm: "An alarm", wake: "A wake", seat: "Seat · " + (a.seat || a.machine), errand: "Errand · " + a.id, cron: "Clock · " + a.machine + (a.job ? " · " + a.job : ""),
      pr: "#" + a.number + " · " + a.repo, mail: "A mail thread", door: "Door · " + a.id,
      drift: "Drift · " + a.machine, leftovers: "Stale claims · " + a.seat }[a.type] || "Actions";
  }
  function choose(n) {
    var x = current && current.list[n]; if (!x || x.disabled) return;
    var form = $("act-form");
    if (x.open) { openPanel(x.open); return; }
    if (x.show) { form.innerHTML = "<pre class='lines'>" + esc(x.show) + "</pre>"; return; }
    if (x.room) { closeSheet(); location.hash = "#room"; setTimeout(function () { var box = $("say"); box.value = (box.value.replace(/\s*$/, "") + " @" + x.room + " ").replace(/^\s+/, ""); syncWakes(); box.focus(); }, 60); return; }
    if (x.merge) return mergeForm(x.merge);
    if (x.input) {
      form.innerHTML = (x.presets ? '<div class="presets">' + x.presets.map(function (t) { return '<button type="button" class="ghost preset">' + esc(t) + "</button>"; }).join("") + "</div>" : "") +
        '<label class="sr" for="act-text">' + esc(x.input) + '</label><textarea id="act-text" rows="3" placeholder="' + esc(x.input) + '"></textarea>' +
        '<div class="form-row"><button type="button" class="send" id="act-send">Send <kbd>Ctrl ↵</kbd></button><span class="note">' + esc(x.label) + "</span></div>";
      var ta = $("act-text"); ta.focus();
      var go = function () { var t = ta.value.trim(); if (!t && !x.optional) { ta.focus(); return; } var b = Object.assign({}, x.body); b[x.field || "text"] = t; fire(x, b); };
      $("act-send").onclick = go;
      form.querySelectorAll(".preset").forEach(function (b) { b.onclick = function () { ta.value = b.textContent; go(); }; });
      ta.onkeydown = function (e) { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); go(); } };
      return;
    }
    if (x.select) {
      if (!x.select.length) { form.innerHTML = '<p class="reason">the door gave no choices for this</p>'; return; }
      form.innerHTML = '<select id="act-sel">' + x.select.map(function (o) { return '<option value="' + esc(o[0]) + '">' + esc(o[1]) + "</option>"; }).join("") +
        '</select><div class="form-row"><button type="button" class="send" id="act-send">' + esc(x.label.replace("…", "")) + "</button></div>";
      $("act-sel").focus();
      $("act-send").onclick = function () { var b = Object.assign({}, x.body); b[x.field] = $("act-sel").value; fire(x, b); };
      return;
    }
    if (x.confirm) {
      form.innerHTML = '<p class="confirm">' + esc(x.confirm) + '</p><div class="form-row"><button type="button" class="send" id="act-yes">Yes, do it</button><button type="button" class="ghost" id="act-no">No</button></div>';
      $("act-yes").focus(); $("act-yes").onclick = function () { fire(x, x.body); }; $("act-no").onclick = function () { form.innerHTML = ""; };
      return;
    }
    fire(x, x.body);
  }
  function fire(x, body) {
    var row = current && current.row;
    if (x.hide) { state.hidden[x.hide] = Date.now(); redrawHidden(); }        // optimistic: the row leaves at once
    if (typeof x.unread === "boolean" && row && row.act) { row.act.unread = x.unread; redrawHidden(); }
    if (!x.read) closeSheet();
    toast("sending — " + x.label.toLowerCase() + "…", "");
    return post("api/act", Object.assign({ kind: x.kind }, body)).then(function (res) {
      if (res.ok && x.read) { openSheet(res.j.said || "Read", '<pre class="lines">' + esc((res.j.lines || []).join("\n")) + "</pre>"); toast(res.j.said, ""); return; }
      if (res.ok) { toast(res.j.said || "done", "", res.j.undo); return; }
      if (x.hide) { delete state.hidden[x.hide]; redrawHidden(); }       // the door refused: put it back
      if (typeof x.unread === "boolean" && row && row.act) { row.act.unread = !x.unread; redrawHidden(); }
      toast("Not done — " + (res.j.reason || "the hall refused"), res.j.state === "unconfigured" ? "amber" : "red");
    }).catch(function (e) {
      if (x.hide) { delete state.hidden[x.hide]; redrawHidden(); }
      toast("Not done — " + e.message, "red");
    });
  }
  function redrawHidden() { if (state.glance) drawGlance(); }
  /* a row's own button: one click; an act that wants words, a choice or a yes opens the sheet at that act */
  function quick(pid, i, n) {
    var hit = rowOf(pid, i); if (!hit || !hit.r) return;
    var list = actionsFor(hit.r, hit.p), x = list[n]; if (!x) return;
    current = { pid: pid, i: i, row: hit.r, list: list };
    if (x.direct) return fire(x, x.direct);
    if (x.input || x.select || x.confirm || x.merge || x.open || x.room || x.show) { openActions(pid, i); choose(n); return; }
    fire(x, x.body);
  }

  /* ── merge: one confirm that shows the gates and whose hand it is; anything but measured green and approved needs a second click ── */
  function mergeForm(a) {
    var form = $("act-form");
    form.innerHTML = '<p class="note">asking whose hand a merge would be…</p>';
    getJSON("api/merge-identity").then(function (id) {
      var red = a.gate_tone === "red";
      var why = Array.isArray(a.why) ? a.why : ["the gates were not read"];
      var second = !isGreen(a);   // pending, unmeasured, red, unapproved or conflicting: the second, explicit click
      var html = '<div class="merge-box ' + (red ? "red" : second ? "amber" : "") + '">' +
        '<p><b>#' + esc(a.number) + "</b> " + esc(a.title) + "</p>" +
        '<p class="note wrap">gates: ' + esc(a.gates || "unread") + " · review: " + esc(a.review || "?") + (a.draft ? " · draft" : "") +
        (a.mergeable && a.mergeable !== "mergeable" ? " · " + esc(a.mergeable) : "") + " · head " + esc(String(a.head || "").slice(0, 9)) + "</p>";
      if (!id.ok || a.draft) {
        html += '<p class="reason">Refused: ' + esc(a.draft ? "a draft is not merged; mark it ready for review first" : id.why) + "</p></div>";
        form.innerHTML = html; return;
      }
      html += '<div class="form-row"><label><input type="radio" name="how" value="merge" checked> merge commit</label><label><input type="radio" name="how" value="squash"> squash</label></div>' +
        '<div class="form-row"><button type="button" class="send merge" id="merge-yes">' + (second ? "Merge… (not green and approved)" : "Merge as " + esc(id.login)) + "</button>" +
        '<button type="button" class="ghost" id="merge-no">Not now</button></div>' +
        (second ? '<div id="anyway" hidden><p class="reason">Not green and approved: ' + esc(why.join("; ")) + ". Merging now puts it on main without that proof.</p>" +
          '<button type="button" class="send danger" id="merge-anyway">Merge anyway, as ' + esc(id.login) + "</button></div>" : "") + "</div>";
      form.innerHTML = html;
      $("merge-yes").focus();
      $("merge-no").onclick = function () { form.innerHTML = ""; };
      var how = function () { var c = form.querySelector('input[name="how"]:checked'); return c ? c.value : "merge"; };
      var body = function (anyway) { return { repo: a.repo, number: a.number, head: a.head, method: how(), anyway: anyway }; };
      $("merge-yes").onclick = function () { if (second) { $("anyway").hidden = false; $("merge-anyway").focus(); } else fire({ label: "Merge #" + a.number, kind: "pr.merge" }, body(false)); };
      if (second) $("merge-anyway").onclick = function () { fire({ label: "Merge #" + a.number + " anyway", kind: "pr.merge" }, body(true)); };
    }).catch(function (e) { form.innerHTML = '<p class="reason">' + esc(e.message) + "</p>"; });
  }
  function mergeGreen() {
    var p = state.glance && state.glance.panels.prs; if (!p) return;
    var green = (p.rows || []).filter(function (r) { return isGreen(r.act); });
    getJSON("api/merge-identity").then(function (id) {
      var html = '<p class="note wrap">Green gates and approved: ' + green.length + ". Each is merged as you, only if its head has not moved and its gate is still green.</p>" +
        '<ul class="rows">' + green.map(function (r) { return '<li><span class="t">' + esc(r.text) + '</span><span class="m">' + esc(r.meta) + "</span></li>"; }).join("") + "</ul>";
      if (!id.ok) html += '<p class="reason">Refused: ' + esc(id.why) + "</p>";
      else html += '<div class="form-row"><button type="button" class="send merge" id="green-yes">Merge all ' + green.length + " as " + esc(id.login) + '</button><button type="button" class="ghost" id="green-no">Not now</button></div>';
      openSheet("Merge all green", html);
      if (id.ok) {
        $("green-yes").onclick = function () {
          current = null;
          fire({ label: "Merge all green", kind: "pr.merge_green" }, { items: green.map(function (r) { return { repo: r.act.repo, number: r.act.number, head: r.act.head }; }) });
        };
        $("green-no").onclick = closeSheet;
      }
    });
  }

  /* ── the toast: what was sent, where, and an undo where the door has one ── */
  var toastTimer = null;
  function toast(text, tone, undo) {
    var el = $("toast");
    el.className = "toast show " + (tone || "");
    el.innerHTML = '<span>' + esc(text) + "</span>" + (undo ? '<button type="button" id="toast-undo">Undo <kbd>u</kbd></button>' : "") +
      '<button type="button" class="x" aria-label="Dismiss">✕</button>';
    el.querySelector(".x").onclick = function () { el.className = "toast"; };
    if (undo) $("toast-undo").onclick = function () { doUndo(undo); };
    state.undo = undo || null;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.className = "toast"; state.undo = null; }, undo ? 9000 : 6000);
  }
  function doUndo(u) {
    if (!u) return;
    if (u.key) { delete state.hidden[u.key]; redrawHidden(); }
    post("api/act", u).then(function (res) { toast(res.ok ? (res.j.said || "undone") : "Not undone — " + (res.j.reason || "refused"), res.ok ? "" : "red"); });
  }

  /* ── the room ── */
  function initials(name) { return String(name || "?").replace(/[^A-Za-zÀ-ÿœæøþð]/g, "").slice(0, 2) || "?"; }
  function textHTML(t) { return esc(t).replace(/@([\wæœøåöäþðáéíóúý-]+)/gi, '<span class="mention">@$1</span>'); }
  function attribHTML(m) {
    var missing = [];
    if (!m.machine) missing.push("machine");
    if (!m.harness) missing.push("harness");
    var parts = [];
    if (m.machine) parts.push(esc(m.machine));
    if (m.harness) parts.push(esc(m.harness));
    parts.push(esc(ago(m.ts)));
    return '<div class="attrib"><span class="who">' + esc(m.from) + "</span><span>" + parts.join(" · ") + "</span>" +
      (missing.length ? '<span class="unattributed" title="the line carries no ' + missing.join(" or ") + ' stamp">unattributed: ' + missing.join(", ") + "</span>" : "") + "</div>";
  }
  function msgHTML(m) {
    var person = m.via === "valaskjalf" || m.person;
    return '<li class="msg' + (person ? " person" : "") + '" tabindex="0" data-id="' + esc(m.id) + '">' +
      '<span class="avatar" aria-hidden="true">' + esc(initials(m.from)) + "</span><div>" + attribHTML(m) +
      '<div class="text">' + textHTML(m.text) + "</div></div></li>";
  }
  function loadRoom() {
    return getJSON("api/room").then(function (r) { state.room = r; drawRoom(); })
      .catch(function (e) { $("messages").innerHTML = '<li class="reason">' + esc(e.message) + "</li>"; });
  }
  function drawRoom() {
    var r = state.room; if (!r || state.route !== "room") return;
    if (r.state !== "live") {
      $("room-meta").textContent = r.state;
      $("messages").innerHTML = '<li class="reason">' + esc(r.reason) + "</li>";
      $("asks").innerHTML = "";
      return;
    }
    var carried = { carrying: " · carrying your line to the other seats…", failed: " · your last line did NOT reach the other seats" };
    $("room-meta").textContent = r.count + " lines · " + r.asks.length + " answered asks · " + r.open_asks + " unanswered" +
      ((r.carry && carried[r.carry.state]) || "") +
      (r.room_road ? " · your line: " + (r.room_road === "file" ? "your own room file" : "the room's door") : " · no writer here");
    var list = $("messages"), atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
    list.innerHTML = r.lines.slice(-120).map(msgHTML).join("");
    if (atBottom || !list.dataset.drawn) { list.scrollTop = list.scrollHeight; list.dataset.drawn = "1"; if (isPhone()) window.scrollTo(0, document.body.scrollHeight); }
    var answered = {}; r.lines.forEach(function (l) { if (l.answers) answered[l.answers] = 1; });
    var open = r.lines.filter(function (l) { return l.ask_id && !answered[l.ask_id]; });
    $("asks").innerHTML = (open.length ? '<p class="note">unanswered · tap one to reply or hand it on</p><ol class="messages">' + open.map(msgHTML).join("") + "</ol>" : "") +
      (r.asks.length ? r.asks.map(askHTML).join("") : '<p class="quiet">no ask has been answered in this room yet</p>');
    drawChips();
  }
  function askHTML(a) {
    var cols = a.answers.map(function (x) {
      return '<div class="answer"><span class="verdict">' + esc(x.verdict || "answer") + " · " + esc(x.from) + "</span>" +
        "<div>" + textHTML(x.text) + '</div><div class="note">' + esc(ago(x.ts)) + "</div></div>";
    }).join("");
    var verdict = a.answers.length > 1 ? (a.differ ? '<span class="differ">they differ</span>' : '<span class="differ">same word, read each</span>') : "";
    return '<article class="ask"><div class="ask-q">' + attribHTML(a) + textHTML(a.text) + verdict + "</div>" +
      '<div class="answers">' + cols + "</div>" +
      '<div class="ask-foot">' + a.answers.length + " answer" + (a.answers.length === 1 ? "" : "s") + " · shown side by side, never merged; the hall picks no winner</div></article>";
  }
  function threadHTML(id) {
    var r = state.room; if (!r) return "";
    var line = r.lines.filter(function (l) { return l.id === id; })[0];
    if (!line) return '<p class="quiet">the line has left the window</p>';
    var html = '<ol class="messages">' + msgHTML(line) + "</ol>" +
      '<div class="acts"><button type="button" class="act" id="reply-btn"><kbd>r</kbd>Reply to this line</button>' +
      '<button type="button" class="act" id="mention-btn"><kbd>2</kbd>Mention ' + esc(line.from) + " in a new line</button>" +
      '<button type="button" class="act" id="mend-btn"><kbd>3</kbd>Let an agent mend it</button></div>';
    var key = line.ask_id || line.answers;
    if (key) {
      var related = r.lines.filter(function (l) { return l.id !== id && (l.ask_id === key || l.answers === key); });
      html += '<p class="note">' + (line.ask_id ? "answers to this ask" : "the ask and its other answers") + " · " + related.length + "</p>";
      html += related.length ? '<ol class="messages">' + related.map(msgHTML).join("") + "</ol>" : '<p class="quiet">no answer yet</p>';
    }
    if (line.mentions && line.mentions.length) html += '<p class="note">mentions: ' + line.mentions.map(esc).join(", ") + "</p>";
    html += '<p class="note">line id ' + esc(line.id) + (line.reply_to ? " · replies to " + esc(line.reply_to) : "") + "</p>";
    return html;
  }
  function openThread(id) {
    openSheet("The thread", threadHTML(id));
    var line = (state.room.lines || []).filter(function (l) { return l.id === id; })[0]; if (!line) return;
    $("reply-btn").onclick = function () { setReply(line); closeSheet(); $("say").focus(); };
    $("mend-btn").onclick = function () { current = null; fire({ label: "Let an agent mend it", kind: "alarm.mend" }, { subject: "a council line from " + line.from + ": " + line.text }); };
    $("mention-btn").onclick = function () { closeSheet(); var box = $("say"); box.value = (box.value + " @" + line.from + " ").replace(/^\s+/, ""); syncWakes(); box.focus(); };
  }
  function setReply(line) {
    state.replyTo = line ? line.id : null;
    $("reply-chip").hidden = !line;
    $("reply-chip").innerHTML = line ? 'replying to <b>' + esc(line.from) + "</b>: " + esc(String(line.text).slice(0, 80)) + ' <button type="button" id="reply-x" aria-label="Stop replying">✕</button>' : "";
    if (line) $("reply-x").onclick = function () { setReply(null); };
  }
  function seatState(name) {
    var f = state.glance && state.glance.panels.fleet, hit = "";
    if (f && f.rows) f.rows.forEach(function (r) {
      var a = r.act || {}; if ([a.seat, a.machine].some(function (x) { return x && x.toLowerCase() === String(name).toLowerCase(); })) hit = r.state || "";
    });
    return hit;
  }
  function seats() {
    var names = {};
    if (state.room && state.room.speakers) state.room.speakers.forEach(function (s) { names[s.toLowerCase()] = s; });
    var f = state.glance && state.glance.panels.fleet;
    if (f && f.rows) f.rows.forEach(function (r) { var a = r.act || {}; var m = a.seat || a.machine; if (m && m !== "unnamed") names[m.toLowerCase()] = m; });
    delete names["lock-owner"]; delete names["review-watch"];
    return Object.keys(names).sort().map(function (k) { return names[k]; });
  }
  function drawChips() {
    $("chips").innerHTML = seats().map(function (s) {
      var st = seatState(s);
      return '<button type="button" data-mention="' + esc(s) + '" aria-label="Mention ' + esc(s) + (st ? ", " + esc(st) : "") + '">@' + esc(s) + badge(st) + "</button>";
    }).join("");
    $("wakes").innerHTML = state.wakes.map(function (s) {
      return '<button type="button" data-unwake="' + esc(s) + '" aria-label="Do not wake ' + esc(s) + '">@' + esc(s) + " ✕</button>";
    }).join("");
  }
  function syncWakes() {
    var text = $("say").value, found = [];
    (text.match(/@([\wæœøåöäþðáéíóúý-]+)/gi) || []).forEach(function (m) { var n = m.slice(1); if (found.indexOf(n) < 0) found.push(n); });
    state.wakes = found; drawChips(); store.set("draft", text);
    var busy = found.filter(function (n) { var st = seatState(n); return st === "working" || st === "asked-to-stop"; });
    var gone = found.filter(function (n) { var st = seatState(n); return st === "silent" || st === "asleep"; });
    var note = $("compose-note");
    if (busy.length || gone.length) {
      note.className = "compose-note amber";
      note.textContent = (busy.length ? "@" + busy.join(", @") + " is in a task — the line will wait in its queue; or send an Eindri instead. " : "") +
        (gone.length ? "@" + gone.join(", @") + " cannot answer now (" + gone.map(seatState).join(", ") + ")." : "");
    } else if (/in a task|cannot answer now/.test(note.textContent)) { note.className = "compose-note"; note.textContent = ""; }
  }
  function setMode(mode) {
    state.mode = mode;
    $("mode-lines").setAttribute("aria-selected", mode === "lines");
    $("mode-asks").setAttribute("aria-selected", mode === "asks");
    $("messages").hidden = mode !== "lines";
    $("asks").hidden = mode !== "asks";
  }
  function send(ev, ask) {
    if (ev) ev.preventDefault();
    var text = $("say").value.trim(); if (!text) { $("say").focus(); return; }
    var note = $("compose-note");
    var mentions = state.wakes.slice();
    if (ask) seats().forEach(function (s) { if (mentions.indexOf(s) < 0 && seatState(s)) mentions.push(s); });
    note.className = "compose-note"; note.textContent = ask ? "asking the council…" : "handing your line to the room…";
    post("api/room/say", { text: text, mentions: mentions, reply_to: state.replyTo, ask: !!ask }).then(function (res) {
      if (res.ok) {
        note.textContent = res.j.said || "sent";
        toast(res.j.said || "your line is in the room", "");
        $("say").value = ""; store.set("draft", ""); setReply(null); syncWakes(); loadRoom();
      } else {
        note.className = "compose-note " + (res.j.state || "down");
        note.textContent = (res.j.state === "unconfigured" ? "Not sent — the room has no writer here. Needs " : "Not sent — ") + (res.j.reason || "the hall refused");
      }
    }).catch(function (e) { note.className = "compose-note down"; note.textContent = "Not sent — " + e.message; });
  }

  /* ── the keyboard on a phone: keep the composer above it ── */
  function fitKeyboard() {
    var v = window.visualViewport; if (!v) return;
    var kb = Math.max(0, Math.round(window.innerHeight - v.height - v.offsetTop));
    root.style.setProperty("--kb", kb + "px");
    document.body.classList.toggle("kb-open", kb > 80);
    var c = $("composer"); if (c) root.style.setProperty("--composer-h", c.offsetHeight + "px");
  }

  /* ── live: the stream first, the poll only while it is shut ── */
  function loadGlance() {
    return getJSON("api/glance").then(function (g) { state.glance = g; drawGlance(); if (state.route === "room") drawChips(); })
      .catch(function (e) { $("top-meta").textContent = "the hall did not answer: " + e.message; });
  }
  var es = null;
  function connect() {
    if (!window.EventSource) { state.road = "poll"; return; }
    if (es) es.close();
    es = new EventSource("api/stream?topics=glance,room");
    es.addEventListener("open", function () { state.road = "stream"; drawMeta(); });
    var mine = es;
    es.addEventListener("error", function () {
      state.road = "poll"; drawMeta();
      // The browser retries a dropped line itself, but gives up for good on a refused one (a gateway mid-restart, a
      // sign-in that ran out): then the hall opens a new one, or the page polls until it is closed.
      if (mine.readyState === 2) setTimeout(function () { if (es === mine) connect(); }, 5000);
    });
    es.addEventListener("glance", function (e) { state.road = "stream"; state.glance = JSON.parse(e.data); drawGlance(); if (state.route === "room") drawChips(); });
    es.addEventListener("panel", function (e) { patchPanel(JSON.parse(e.data)); });
    es.addEventListener("measured", function (e) {
      var m = JSON.parse(e.data), p = state.glance && state.glance.panels[m.id]; if (!p) return;
      p.measured_at = m.measured_at; p.state = m.state;
      document.querySelectorAll("#panel-" + m.id + " .chip").forEach(function (c) { c.setAttribute("data-age", m.measured_at || ""); c.setAttribute("data-st", m.state); });
    });
    es.addEventListener("sentence", function (e) {
      var s = JSON.parse(e.data); if (!state.glance) return;
      state.glance.sentence = s.sentence; state.glance.council = s.council; drawSentence(s.sentence); drawPeek(s.council); drawCounts();
    });
    es.addEventListener("room", function (e) { state.room = JSON.parse(e.data); drawRoom(); });
  }

  /* ── keys ── */
  var gPending = 0;
  function focusRow(step) {
    var rows = [].slice.call(document.querySelectorAll(".view:not([hidden]) li.can, #sheet:not([hidden]) li.can"));
    if (!rows.length) return;
    var at = rows.indexOf(document.activeElement);
    var next = rows[Math.max(0, Math.min(rows.length - 1, at < 0 ? 0 : at + step))];
    next.focus(); next.scrollIntoView({ block: "nearest" });
  }
  function rowKey(kind) {
    var li = document.activeElement && document.activeElement.closest && document.activeElement.closest("li.can"); if (!li) return false;
    var hit = rowOf(li.getAttribute("data-p"), +li.getAttribute("data-i")); if (!hit) return false;
    var list = actionsFor(hit.r, hit.p);
    var x = list.filter(function (y) { return y.key === kind; })[0]; if (!x) return false;
    current = { pid: li.getAttribute("data-p"), i: +li.getAttribute("data-i"), row: hit.r, list: list };
    if (x.merge) { openActions(current.pid, current.i); choose(list.indexOf(x)); } else fire(x, x.direct || x.body);
    return true;
  }
  function helpSheet() {
    openSheet("The keys", '<ul class="keys">' + [["j / k", "next / previous row"], ["Enter", "open the row's actions"], ["1–9", "choose an action in the sheet"],
      ["Ctrl K", "find anything — a row, a section, a command"], ["f", "filter the rows of this section"], ["d", "done: close the mail thread in focus"], ["r", "read: mark the mail thread in focus read"],
      ["a", "acknowledge the alarm in focus"], ["s", "silence it for an hour"], ["m", "merge the PR in focus (asks first)"], ["u", "undo the last act, while its toast shows"],
      ["g g · g r · g a · g m · g c · g w · g d", "glance · room · alarms · mail · crons · work · doors"], ["/", "speak in the council"], ["Ctrl B", "narrow the rail"], ["Esc", "close"]]
      .map(function (k) { return "<li><kbd>" + esc(k[0]) + "</kbd> " + esc(k[1]) + "</li>"; }).join("") + "</ul>");
  }

  /* ── find anything (Ctrl K): every section, every command, every row the hall holds ── */
  var pal = { items: [], at: 0 };
  function palCommands() {
    var g = state.glance, list = SECTIONS.map(function (s) { return { kind: "go", label: "Go to " + s.label, sub: s.tip, run: function () { location.hash = "#" + s.route; } }; });
    list.push({ kind: "do", label: "Check mail now", sub: "read the mailbox out of turn", run: pullMail });
    list.push({ kind: "do", label: "Probe every door now", sub: "the Doors panel redraws when the answers are in", run: function () { fire({ label: "Probe the doors", kind: "door.probe" }, { id: "palette" }); } });
    if (g && g.panels.prs && (g.panels.prs.rows || []).some(function (r) { return isGreen(r.act); })) list.push({ kind: "do", label: "Merge all green", sub: "each as you, only if still green", run: mergeGreen });
    list.push({ kind: "do", label: "Speak in the council", sub: "the room's composer", run: function () { location.hash = "#room"; setTimeout(function () { $("say").focus(); }, 60); } });
    list.push({ kind: "do", label: "Show the keys", sub: "every shortcut", run: helpSheet });
    if (g) Object.keys(g.panels).forEach(function (pid) {
      var p = g.panels[pid];
      (p.rows || []).forEach(function (r, i) {
        list.push({ kind: "row", label: r.text, sub: p.title + " · " + r.meta, tone: r.tone, run: function () { openActions(pid, i); } });
      });
    });
    return list;
  }
  function openPalette() {
    $("palette").hidden = false; $("pal-scrim").hidden = false;
    var box = $("pal-q"); box.value = ""; palDraw(); box.focus();
  }
  function closePalette() { $("palette").hidden = true; $("pal-scrim").hidden = true; }
  function palDraw() {
    var q = $("pal-q").value.trim().toLowerCase(), words = q.split(/\s+/).filter(Boolean);
    var all = palCommands();
    pal.items = (words.length ? all.filter(function (x) { var hay = (x.label + " " + x.sub).toLowerCase(); return words.every(function (w) { return hay.indexOf(w) >= 0; }); })
      : all.filter(function (x) { return x.kind !== "row"; })).slice(0, 50);
    pal.at = 0;
    $("pal-list").innerHTML = pal.items.length ? pal.items.map(function (x, n) {
      return '<li role="option" data-pal="' + n + '" class="' + esc(x.kind) + " " + esc(x.tone || "") + '"' + (n === 0 ? ' aria-selected="true"' : "") + '><span class="k">' +
        (x.kind === "go" ? "go" : x.kind === "do" ? "do" : "row") + '</span><span class="t">' + esc(x.label) + '</span><span class="m">' + esc(x.sub || "") + "</span></li>";
    }).join("") : '<li class="quiet">nothing matches</li>';
  }
  function palMove(step) {
    var lis = $("pal-list").querySelectorAll("li[data-pal]"); if (!lis.length) return;
    pal.at = Math.max(0, Math.min(lis.length - 1, pal.at + step));
    lis.forEach(function (li, n) { if (n === pal.at) { li.setAttribute("aria-selected", "true"); li.scrollIntoView({ block: "nearest" }); } else li.removeAttribute("aria-selected"); });
  }
  function palPick(n) { var x = pal.items[n]; if (!x) return; closePalette(); x.run(); }
  function palKey(e) {
    if (e.key === "Escape") { e.preventDefault(); closePalette(); return; }
    if (e.key === "ArrowDown") { e.preventDefault(); palMove(1); return; }
    if (e.key === "ArrowUp") { e.preventDefault(); palMove(-1); return; }
    if (e.key === "Enter") { e.preventDefault(); palPick(pal.at); }
  }

  /* ── wiring ── */
  $("pal-q").addEventListener("input", palDraw);
  $("pal-scrim").addEventListener("click", closePalette);
  $("find-btn").addEventListener("click", openPalette);
  drawRail();
  setRail(store.get("rail") === "icons" ? "icons" : "full");
  $("rail-collapse").addEventListener("click", toggleRail);
  $("menu-btn").addEventListener("click", function () { drawer(true); });
  $("rail-close").addEventListener("click", function () { drawer(false); });
  $("scrim").addEventListener("click", function () { drawer(false); });
  $("sheet-close").addEventListener("click", closeSheet);
  $("sheet-scrim").addEventListener("click", closeSheet);
  $("mode-lines").addEventListener("click", function () { setMode("lines"); });
  $("mode-asks").addEventListener("click", function () { setMode("asks"); });
  $("composer").addEventListener("submit", function (e) { send(e, false); });
  $("ask-btn").addEventListener("click", function () { send(null, true); });
  $("say").addEventListener("input", syncWakes);
  $("say").addEventListener("keydown", function (e) { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send(e, false); });
  $("say").addEventListener("focus", function () { setTimeout(fitKeyboard, 250); });
  $("help-btn").addEventListener("click", helpSheet);
  document.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target : e.target.parentNode;
    if (t.closest("a.q")) return;                                    // a link on the row opens itself, not the sheet
    var q = t.closest("[data-q]"); if (q) { e.stopPropagation(); quick(q.getAttribute("data-qp"), +q.getAttribute("data-qi"), +q.getAttribute("data-q")); return; }
    var lane = t.closest("[data-lane]"); if (lane) { state.mailLane = lane.getAttribute("data-lane"); store.set("mailView", state.mailLane); var ms = SECTIONS.filter(function (s) { return s.id === "mail"; })[0]; drawSection(ms, false); return; }
    var pal = t.closest("[data-pal]"); if (pal) { palPick(+pal.getAttribute("data-pal")); return; }
    var green = t.closest("[data-green]"); if (green) { mergeGreen(); return; }
    var rep = t.closest("[data-report]");
    if (rep) { var bad = state.glance && state.glance.panels[rep.getAttribute("data-report")]; window.reportProblem(bad ? "The " + bad.title + " panel is " + bad.state + ": " + bad.reason : ""); return; }
    if (t.closest("[data-asks]")) { setMode("asks"); location.hash = "#room"; return; }
    var more = t.closest("[data-panel]"); if (more) { openPanel(more.getAttribute("data-panel")); return; }
    var act = t.closest("button.act[data-n]"); if (act) { choose(+act.getAttribute("data-n")); return; }
    var row = t.closest("li.can"); if (row) { openActions(row.getAttribute("data-p"), +row.getAttribute("data-i")); return; }
    var jump = t.closest("[data-jump]");
    if (jump) {
      e.preventDefault(); var id = jump.getAttribute("data-jump");
      var sec = SECTIONS.filter(function (s) { return (s.panels || []).indexOf(id) >= 0; })[0];
      if (GLANCE.indexOf(id) < 0 && sec) { location.hash = "#" + sec.route; return; }
      if (location.hash && location.hash !== "#glance") location.hash = "#glance";
      setTimeout(function () { var p = $("panel-" + id); if (p) { p.scrollIntoView({ behavior: "smooth", block: "center" }); p.classList.add("flash"); setTimeout(function () { p.classList.remove("flash"); }, 900); var r = p.querySelector("li.can"); if (r) r.focus({ preventScroll: true }); } }, 30);
      return;
    }
    var mention = t.closest("[data-mention]");
    if (mention) { var box = $("say"); box.value = (box.value.replace(/\s*$/, "") + " @" + mention.getAttribute("data-mention") + " ").replace(/^\s+/, ""); syncWakes(); box.focus(); return; }
    var un = t.closest("[data-unwake]");
    if (un) { var n = un.getAttribute("data-unwake"); $("say").value = $("say").value.replace(new RegExp("@" + n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "g"), n); syncWakes(); return; }
    var msg = t.closest(".msg");
    if (msg && msg.getAttribute("data-id") && state.room && t.closest("#messages, #asks, #sheet-body") ) { openThread(msg.getAttribute("data-id")); return; }
    if (msg && msg.closest("#council-peek")) { location.hash = "#room"; }
  });
  document.addEventListener("keydown", function (e) {
    var typing = /^(TEXTAREA|INPUT|SELECT)$/.test((e.target && e.target.tagName) || "");
    if ((e.ctrlKey || e.metaKey) && (e.key === "k" || e.key === "K")) { e.preventDefault(); if ($("palette").hidden) openPalette(); else closePalette(); return; }
    if (!$("palette").hidden) { palKey(e); return; }
    if ((e.ctrlKey || e.metaKey) && (e.key === "b" || e.key === "B")) { e.preventDefault(); if (isPhone()) drawer(!shell.classList.contains("drawer-open")); else toggleRail(); return; }
    if (e.key === "Escape" && e.target && e.target.id === "filter") { e.target.value = ""; state.filter = ""; e.target.blur(); var cs = SECTIONS.filter(function (x) { return x.route === state.route; })[0]; if (cs) drawSection(cs, false); return; }
    if (e.key === "Escape") { if (!$("sheet").hidden) closeSheet(); else if (shell.classList.contains("drawer-open")) drawer(false); return; }
    if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Enter" && e.target.classList && (e.target.classList.contains("msg") || e.target.classList.contains("can"))) { e.preventDefault(); e.target.click(); return; }
    if (!$("sheet").hidden && /^[1-9]$/.test(e.key) && current) { var b = $("sheet-body").querySelector('button.act[data-n="' + (+e.key - 1) + '"]'); if (b) { e.preventDefault(); b.click(); return; } }
    if (gPending && Date.now() - gPending < 1200) {
      gPending = 0;
      var sec = SECTIONS.filter(function (s) { return s.key === e.key; })[0];
      if (sec) { e.preventDefault(); location.hash = "#" + sec.route; }
      return;
    }
    if (e.key === "g") { gPending = Date.now(); return; }
    if (e.key === "j") { e.preventDefault(); focusRow(1); return; }
    if (e.key === "k") { e.preventDefault(); focusRow(-1); return; }
    if (e.key === "?") { e.preventDefault(); helpSheet(); return; }
    if (e.key === "f" && $("filter") && !$("view-section").hidden) { e.preventDefault(); $("filter").focus(); $("filter").select(); return; }
    if (e.key === "/") { e.preventDefault(); location.hash = "#room"; setTimeout(function () { $("say").focus(); }, 50); return; }
    if (e.key === "u" && state.undo) { e.preventDefault(); doUndo(state.undo); state.undo = null; return; }
    if (/^[asmxpdr]$/.test(e.key) && rowKey(e.key)) e.preventDefault();
  });
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", fitKeyboard);
    window.visualViewport.addEventListener("scroll", fitKeyboard);
  }
  window.addEventListener("resize", fitKeyboard);
  window.addEventListener("hashchange", route);
  var draft = store.get("draft"); if (draft) $("say").value = draft;
  route();
  loadGlance().then(function () { syncWakes(); fitKeyboard(); });
  connect();
  // A phone that slept holds a dead line that still looks open: back in view, open a fresh one.
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") connect(); });
  setInterval(function () { if (state.road !== "stream") loadGlance(); }, 15000);          // the fallback, only while the stream is shut
  setInterval(function () { if (state.road !== "stream" && state.route === "room") loadRoom(); }, 20000);
  setInterval(tickAges, 1000);
  window.valaskjalf = { fitKeyboard: fitKeyboard, state: state, openActions: openActions };
})();
