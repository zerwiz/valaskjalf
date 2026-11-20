/* Valaskjálf — the hall's page. Plain script, no build. It reads the hall's own JSON doors and draws
   three depths: the rail, the glance, the room. Every value it shows came from a door; a value the door
   did not give is drawn as a state (cached · down · unconfigured), never as a zero. */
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
    board: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    crons: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    work: '<path d="M4 20l6-6M14 4l6 6-8 8-6-6z"/>',
    doors: '<rect x="5" y="3" width="14" height="18" rx="1"/><circle cx="15" cy="12" r="1"/>'
  };
  var SECTIONS = [
    { id: "status", label: "Status", tip: "Status — the glance", route: "glance" },
    { id: "council", label: "Council", tip: "Council — the room", route: "room" },
    { id: "board", label: "Board", tip: "Board — his cards", route: "section/board", panels: ["board"],
      intro: "His open cards, grouped by label. The board's door is not wired to the hall yet." },
    { id: "mail", label: "Mail", tip: "Mail — the lanes", route: "section/mail", panels: ["mail"],
      intro: "Needs you · waiting on them · answered. Mail state does not travel to this machine yet." },
    { id: "crons", label: "Crons", tip: "Crons — the clock", route: "section/crons", panels: ["crons"],
      intro: "What the clock runs on this seat. The other seats' clocks come with the collector." },
    { id: "work", label: "Work", tip: "Work — errands and drift", route: "section/work", panels: ["workers", "drift", "refusals"],
      intro: "Every errand and whether it landed, how far the pin has drifted, and what the wards refused." },
    { id: "doors", label: "Doors", tip: "Doors — what is wired", route: "section/doors", panels: ["unwired"],
      intro: "Every door and every wire: answering · listening but unrouted · configured but stale · absent." }
  ];
  var GLANCE = ["fleet", "now", "workers", "drift", "refusals", "unwired"];
  var VISIBLE_ROWS = 3;   // what a fixed-height panel holds whole; the rest open in the side sheet

  var state = { glance: null, room: null, mode: "lines", wakes: [], route: "glance" };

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
  function ago(iso) {
    var t = Date.parse(iso); if (isNaN(t)) return "time unread";
    var s = Math.max(0, Math.round((Date.now() - t) / 1000));
    if (s < 90) return s + "s ago"; if (s < 5400) return Math.round(s / 60) + " min ago";
    if (s < 172800) return Math.round(s / 3600) + " h ago"; return Math.round(s / 86400) + " d ago";
  }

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
    var btn = $("rail-collapse");
    var wide = mode !== "icons";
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
    state.route = h;
    var sec = SECTIONS.filter(function (s) { return s.route === h; })[0] || SECTIONS[0];
    var isSection = h.indexOf("section/") === 0;
    if (h !== "room" && !isSection) { h = "glance"; state.route = h; }
    $("view-glance").hidden = h !== "glance";
    $("view-room").hidden = h !== "room";
    $("view-section").hidden = !isSection;
    document.querySelectorAll(".rail-item").forEach(function (a) {
      if (a.getAttribute("data-sec") === sec.id) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    $("tab-glance").removeAttribute("aria-current"); $("tab-room").removeAttribute("aria-current");
    $("tab-" + (h === "room" ? "room" : "glance")).setAttribute("aria-current", "page");
    $("view-title").textContent = h === "room" ? "The room" : h.indexOf("section/") === 0 ? sec.label : "The glance";
    document.title = (h === "room" ? "The room" : h.indexOf("section/") === 0 ? sec.label : "The glance") + " · Valaskjálf";
    if (h.indexOf("section/") === 0) drawSection(sec);
    if (h === "room") loadRoom();
    if (isPhone()) drawer(false);
    window.scrollTo(0, 0);
  }

  /* ── the glance ── */
  function panelHTML(p, rows) {
    var cls = "panel " + p.state;
    var chip = p.state === "live" ? "live · " + esc(p["age"] || "now")
      : p.state === "cached" ? "cached · " + esc(p["age"]) + " old"
      : p.state === "down" ? "down" : "unconfigured";
    var figure;
    if (p.state === "live" || p.state === "cached") {
      figure = '<div class="figure"><b>' + esc(p.number) + '</b><span>' + esc(p.unit) + "</span></div>";
    } else {
      figure = '<div class="figure"><b>' + (p.state === "down" ? "DOWN" : "NOT SET") + "</b></div>";
    }
    var reason = "";
    if (p.state === "cached") reason = '<div class="reason">The door did not answer now: ' + esc(p.reason) + ". Showing what it said " + esc(p["age"]) + " ago.</div>";
    if (p.state === "down") reason = '<div class="reason">' + esc(p.reason) + "</div>";
    if (p.state === "unconfigured") {
      var parts = String(p.reason).split(" — ");
      reason = '<div class="reason">Needs <code>' + esc(parts[0]) + "</code>" + (parts[1] ? " — " + esc(parts.slice(1).join(" — ")) : "") + "</div>";
    }
    var list = rows || p.rows || [];
    var shown = list.slice(0, VISIBLE_ROWS);
    var body = "";
    if (p.state === "live" || p.state === "cached") {
      body = shown.length ? '<ul class="rows">' + shown.map(rowHTML).join("") + "</ul>"
        : '<p class="quiet">nothing here — a quiet night</p>';
    } else {
      body = '<ul class="rows"></ul>';
    }
    var rest = list.length - shown.length;
    var more = rest > 0 ? '<button class="more" type="button" data-panel="' + p.id + '">and the rest · ' + rest + " more →</button>"
      : (p.state === "live" || p.state === "cached") ? '<button class="more" type="button" data-panel="' + p.id + '">open →</button>' : "";
    var road = esc(p.road) + (p.measured_at ? " · " + esc(ago(p.measured_at)) : "");
    var note = p.note && (p.state === "live" || p.state === "cached") ? '<div class="note" title="' + esc(p.note) + '">' + esc(p.note) + "</div>" : "";
    return '<article class="' + cls + '" data-state="' + p.state + '" id="panel-' + p.id + '" aria-label="' + esc(p.title) + ", " + p.state + '">' +
      '<div class="panel-head"><h2>' + esc(p.title) + '</h2><span class="chip">' + chip + "</span></div>" +
      figure + reason + note + body +
      '<div class="panel-foot">' + more + '<span class="road" title="which road answered">road: ' + road + "</span></div></article>";
  }
  var STATE_WORDS = { idle: 1, working: 1, silent: 1, "asked-to-stop": 1, asleep: 1, unmeasured: 1, wip: 1, finished: 1 };
  function badge(st) {
    if (!STATE_WORDS[st]) return "";
    var word = st === "wip" ? "over wip" : st === "finished" ? "unpushed" : st;
    return '<span class="st st-' + esc(st) + '">' + esc(word) + "</span>";
  }
  function rowHTML(r) {
    return '<li class="' + esc(r.tone || "") + '"><span class="t" title="' + esc(r.text) + '">' + badge(r.state) + esc(r.text) +
      '</span><span class="m" title="' + esc(r.meta) + '">' + esc(r.meta) + "</span></li>";
  }
  function drawSentence(s) {
    var html = '<span class="greet">' + esc(s.greeting) + "</span> ";
    html += s.clauses.map(function (c) {
      var inner = esc(c.text);
      var tone = c.tone ? ' class="' + esc(c.tone) + '"' : "";
      return c.panel ? '<a href="#glance" data-jump="' + esc(c.panel) + '"' + tone + ">" + inner + "</a>" : "<span" + tone + ">" + inner + "</span>";
    }).join(" ");
    $("sentence").innerHTML = html;
  }
  function drawGlance() {
    var g = state.glance; if (!g) return;
    drawSentence(g.sentence);
    $("grid").innerHTML = GLANCE.map(function (id) { return panelHTML(g.panels[id]); }).join("");
    drawPeek(g.council);
    $("top-meta").textContent = "measured " + ago(g.measured_at) + " · " + countStates(g.panels);
    // rail counts: what needs him shows bronze
    var needs = (g.panels.workers.rows || []).filter(function (r) { return r.tone === "bronze"; }).length;
    setCount("status", needs ? needs : "", needs ? "bronze" : "");
    setCount("council", g.council && g.council.count != null ? g.council.count : "", "");
    var w = g.panels.workers; setCount("work", w.state === "live" || w.state === "cached" ? w.number : "", "");
    var c = g.panels.crons; setCount("crons", c.state === "live" || c.state === "cached" ? c.number : "", "");
    if (state.route.indexOf("section/") === 0) {
      var sec = SECTIONS.filter(function (s) { return s.route === state.route; })[0];
      if (sec) drawSection(sec);
    }
  }
  function countStates(panels) {
    var n = { live: 0, cached: 0, down: 0, unconfigured: 0 };
    GLANCE.forEach(function (id) { n[panels[id].state]++; });
    return n.live + " live · " + n.cached + " cached · " + n.down + " down · " + n.unconfigured + " not set";
  }
  function setCount(sec, value, tone) {
    var el = document.querySelector('[data-count="' + sec + '"]'); if (!el) return;
    el.textContent = value === "" || value == null ? "" : value;
    el.className = "count" + (tone ? " " + tone : "");
    var item = el.parentNode, dot = item.querySelector(".dot");
    if (tone === "bronze" && !dot) { dot = document.createElement("i"); dot.className = "dot"; item.appendChild(dot); }
    if (tone !== "bronze" && dot) dot.remove();
  }
  function drawPeek(c) {
    var el = $("council-peek");
    var head = '<div class="peek-head"><h2>Council</h2><span class="chip">' +
      (c.state === "live" ? esc(c.count) + " lines" + (c.open_asks ? " · " + esc(c.open_asks) + " asks unanswered" : "") : esc(c.state)) +
      '</span><a class="open-room" href="#room">open the room →</a></div>';
    if (c.state !== "live") { el.innerHTML = head + '<div class="reason">' + esc(c.reason) + "</div>"; return; }
    el.innerHTML = head + (c.last.length ? '<ol class="messages">' + c.last.map(msgHTML).join("") + "</ol>"
      : '<p class="quiet">nothing here — a quiet night</p>');
    var badge = $("tab-badge"); badge.hidden = !c.open_asks; badge.textContent = c.open_asks || "";
  }
  function drawSection(sec) {
    var g = state.glance;
    $("section-intro").innerHTML = '<p class="sentence">' + esc(sec.intro || "") + "</p>";
    if (!g) { $("section-grid").innerHTML = ""; return; }
    $("section-grid").innerHTML = (sec.panels || []).map(function (id) { return panelHTML(g.panels[id]); }).join("");
  }

  /* ── the side sheet ── */
  var lastFocus = null;
  function openSheet(title, html) {
    lastFocus = document.activeElement;
    $("sheet-title").textContent = title;
    $("sheet-body").innerHTML = html;
    $("sheet").hidden = false; $("sheet-scrim").hidden = false;
    $("sheet-close").focus();
  }
  function closeSheet() {
    $("sheet").hidden = true; $("sheet-scrim").hidden = true;
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  function openPanel(id) {
    getJSON("api/panel/" + encodeURIComponent(id)).then(function (p) {
      var head = '<p class="note">' + esc(p.state) + (p.measured_at ? " · measured " + esc(ago(p.measured_at)) : "") + " · road: " + esc(p.road) + "</p>";
      if (p.note) head += '<p class="note">' + esc(p.note) + "</p>";
      if (id === "fleet" || id === "workers") head += '<div class="legend">' + ["idle", "working", "silent", "asked-to-stop", "asleep"].map(badge).join("") +
        '<span>· a seat whose pane cannot be found is ' + badge("unmeasured") + "never guessed</span></div>";
      var body = p.rows && p.rows.length ? '<ul class="rows">' + p.rows.map(rowHTML).join("") + "</ul>"
        : p.state === "live" || p.state === "cached" ? '<p class="quiet">nothing here — a quiet night</p>'
        : '<div class="reason">' + esc(p.reason) + "</div>";
      openSheet(p.title + (p.number != null ? " · " + p.number : ""), head + body);
    }).catch(function (e) { openSheet("Not read", '<div class="reason">' + esc(e.message) + "</div>"); });
  }

  /* ── the room ── */
  function initials(name) { return String(name || "?").replace(/[^A-Za-zÀ-ÿœæøþð]/g, "").slice(0, 2) || "?"; }
  function textHTML(t) {
    return esc(t).replace(/@([\wæœøåöäþðáéíóúý-]+)/gi, '<span class="mention">@$1</span>');
  }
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
    getJSON("api/room").then(function (r) { state.room = r; drawRoom(); })
      .catch(function (e) { $("messages").innerHTML = '<li class="reason">' + esc(e.message) + "</li>"; });
  }
  function drawRoom() {
    var r = state.room; if (!r) return;
    if (r.state !== "live") {
      $("room-meta").textContent = r.state;
      $("messages").innerHTML = '<li class="reason">' + esc(r.reason) + "</li>";
      $("asks").innerHTML = "";
      return;
    }
    $("room-meta").textContent = r.count + " lines · " + r.asks.length + " answered asks · " + r.open_asks + " unanswered";
    var list = $("messages"), atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
    list.innerHTML = r.lines.slice(-120).map(msgHTML).join("");
    if (atBottom || !list.dataset.drawn) { list.scrollTop = list.scrollHeight; list.dataset.drawn = "1"; if (isPhone()) window.scrollTo(0, document.body.scrollHeight); }
    $("asks").innerHTML = r.asks.length ? r.asks.map(askHTML).join("")
      : '<p class="quiet">no ask has been answered in this room yet</p>';
    drawChips();
  }
  function askHTML(a) {
    var cols = a.answers.map(function (x) {
      return '<div class="answer"><span class="verdict">' + esc(x.verdict || "answer") + " · " + esc(x.from) + "</span>" +
        "<div>" + textHTML(x.text) + '</div><div class="note">' + esc(ago(x.ts)) + "</div></div>";
    }).join("");
    var verdict = a.answers.length > 1
      ? (a.differ ? '<span class="differ">they differ</span>' : '<span class="differ">same word, read each</span>')
      : "";
    return '<article class="ask"><div class="ask-q">' + attribHTML(a) + textHTML(a.text) + verdict + "</div>" +
      '<div class="answers">' + cols + "</div>" +
      '<div class="ask-foot">' + a.answers.length + " answer" + (a.answers.length === 1 ? "" : "s") +
      " · shown side by side, never merged; the hall picks no winner</div></article>";
  }
  function threadHTML(id) {
    var r = state.room; if (!r) return "";
    var line = r.lines.filter(function (l) { return l.id === id; })[0];
    if (!line) return '<p class="quiet">the line has left the window</p>';
    var html = '<ol class="messages">' + msgHTML(line) + "</ol>";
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
  function seatState(name) {
    var f = state.glance && state.glance.panels.fleet, hit = "";
    if (f && f.rows) f.rows.forEach(function (r) {
      var m = String(r.text).split(" — ")[1]; if (m && m.toLowerCase() === String(name).toLowerCase()) hit = r.state || "";
    });
    return hit;
  }
  function seats() {
    var names = {};
    if (state.room && state.room.speakers) state.room.speakers.forEach(function (s) { names[s.toLowerCase()] = s; });
    var f = state.glance && state.glance.panels.fleet;
    if (f && f.rows) f.rows.forEach(function (r) {
      var m = String(r.text).split(" — ")[1]; if (m && m !== "unnamed") names[m.toLowerCase()] = m;
    });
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
    (text.match(/@([\wæœøåöäþðáéíóúý-]+)/gi) || []).forEach(function (m) {
      var n = m.slice(1); if (found.indexOf(n) < 0) found.push(n);
    });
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
  function send(ev) {
    ev.preventDefault();
    var text = $("say").value.trim(); if (!text) return;
    var note = $("compose-note");
    note.className = "compose-note"; note.textContent = "handing your line to the room…";
    fetch("api/room/say", {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Valaskjalf": "1" },
      body: JSON.stringify({ text: text, mentions: state.wakes })
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (res.ok) {
          note.textContent = "sent" + (state.wakes.length ? " · wakes " + state.wakes.map(function (w) { return "@" + w; }).join(", ") : "");
          $("say").value = ""; store.set("draft", ""); syncWakes(); loadRoom();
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

  /* ── refresh ── */
  function loadGlance() {
    return getJSON("api/glance").then(function (g) { state.glance = g; drawGlance(); if (state.route === "room") drawChips(); })
      .catch(function (e) { $("top-meta").textContent = "the hall did not answer: " + e.message; });
  }

  /* ── wiring ── */
  drawRail();
  var saved = store.get("rail");
  setRail(saved === "icons" ? "icons" : "full");
  $("rail-collapse").addEventListener("click", toggleRail);
  $("menu-btn").addEventListener("click", function () { drawer(true); });
  $("rail-close").addEventListener("click", function () { drawer(false); });
  $("scrim").addEventListener("click", function () { drawer(false); });
  $("sheet-close").addEventListener("click", closeSheet);
  $("sheet-scrim").addEventListener("click", closeSheet);
  $("mode-lines").addEventListener("click", function () { setMode("lines"); });
  $("mode-asks").addEventListener("click", function () { setMode("asks"); });
  $("composer").addEventListener("submit", send);
  $("say").addEventListener("input", syncWakes);
  $("say").addEventListener("keydown", function (e) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send(e);
  });
  $("say").addEventListener("focus", function () { setTimeout(fitKeyboard, 250); });
  document.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target : e.target.parentNode;
    var more = t.closest("[data-panel]"); if (more) { openPanel(more.getAttribute("data-panel")); return; }
    var jump = t.closest("[data-jump]");
    if (jump) { e.preventDefault(); var p = $("panel-" + jump.getAttribute("data-jump")); if (location.hash !== "#glance" && location.hash) location.hash = "#glance"; if (p) p.scrollIntoView({ behavior: "smooth", block: "center" }); return; }
    var mention = t.closest("[data-mention]");
    if (mention) { var box = $("say"); box.value = (box.value.replace(/\s*$/, "") + " @" + mention.getAttribute("data-mention") + " ").replace(/^\s+/, ""); syncWakes(); box.focus(); return; }
    var un = t.closest("[data-unwake]");
    if (un) { var n = un.getAttribute("data-unwake"); $("say").value = $("say").value.replace(new RegExp("@" + n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "g"), n); syncWakes(); return; }
    var msg = t.closest(".msg");
    if (msg && msg.getAttribute("data-id")) { if (!state.room) return; openSheet("The thread", threadHTML(msg.getAttribute("data-id"))); }
  });
  document.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && (e.key === "b" || e.key === "B")) { e.preventDefault(); if (isPhone()) drawer(!shell.classList.contains("drawer-open")); else toggleRail(); }
    if (e.key === "Escape") { if (!$("sheet").hidden) closeSheet(); else if (shell.classList.contains("drawer-open")) drawer(false); }
    if (e.key === "Enter" && e.target.classList && e.target.classList.contains("msg")) e.target.click();
  });
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", fitKeyboard);
    window.visualViewport.addEventListener("scroll", fitKeyboard);
  }
  window.addEventListener("resize", fitKeyboard);
  window.addEventListener("hashchange", route);
  var draft = store.get("draft"); if (draft) { $("say").value = draft; }
  route();
  loadGlance().then(function () { syncWakes(); fitKeyboard(); });
  setInterval(loadGlance, 15000);
  setInterval(function () { if (state.route === "room") loadRoom(); }, 20000);
  window.valaskjalf = { fitKeyboard: fitKeyboard, state: state };
})();
