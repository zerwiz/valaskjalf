/* report-problem.js — the "Report a problem" button, the same file in every app of the house.
   <script src="report-problem.js" data-endpoint="api/report" data-css="report-problem.css"
           data-mount=".top" data-page="Valaskjálf" data-header="X-Valaskjalf"></script>
   It posts {page, text} as JSON to the endpoint, which answers {said} or {reason}. No inline style, so it passes a
   strict content policy. data-mount: an element the button is put into; absent, it floats bottom right.
   window.reportProblem("words") opens it with the words filled in. */
(function () {
  "use strict";
  var me = document.currentScript, d = me.dataset;
  var css = document.createElement("link");
  css.rel = "stylesheet"; css.href = d.css || me.src.replace(/\.js(\?.*)?$/, ".css$1"); document.head.appendChild(css);
  function el(tag, attrs, text) {
    var n = document.createElement(tag);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (text) n.textContent = text;
    return n;
  }
  var mount = d.mount ? document.querySelector(d.mount) : null;
  var btn = el("button", { type: "button", "class": "rp-btn" + (mount ? "" : " rp-float"), "aria-haspopup": "dialog", "aria-label": "Report a problem" });
  btn.appendChild(el("span", { "aria-hidden": "true" }, "⚑"));
  btn.appendChild(el("span", { "class": "rp-label" }, "Report a problem"));
  (mount || document.body).appendChild(btn);

  var scrim = el("div", { "class": "rp-scrim" });
  var box = el("form", { "class": "rp-box", role: "dialog", "aria-modal": "true", "aria-label": "Report a problem" });
  var note = el("p", { "class": "rp-note", role: "status" });
  var area = el("textarea", { rows: "4", maxlength: "900", "aria-label": "What is wrong?", placeholder: "What is wrong? What did you expect?" });
  var row = el("div", { "class": "rp-row" });
  var send = el("button", { type: "submit", "class": "rp-send" }, "Send the report");
  var cancel = el("button", { type: "button", "class": "rp-cancel" }, "Cancel");
  row.appendChild(send); row.appendChild(cancel);
  box.appendChild(el("h2", {}, "Report a problem"));
  box.appendChild(area); box.appendChild(row); box.appendChild(note);
  scrim.hidden = true; box.hidden = true;
  document.body.appendChild(scrim); document.body.appendChild(box);

  function open(text) {
    note.textContent = ""; note.className = "rp-note"; send.disabled = false;
    if (typeof text === "string") area.value = text;
    scrim.hidden = false; box.hidden = false; area.focus();
  }
  function close() { scrim.hidden = true; box.hidden = true; btn.focus(); }
  btn.addEventListener("click", function () { open(); });
  cancel.addEventListener("click", close);
  scrim.addEventListener("click", close);
  box.addEventListener("keydown", function (e) { e.stopPropagation(); if (e.key === "Escape") close(); });
  box.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = area.value.trim(); if (!text) { area.focus(); return; }
    var headers = { "Content-Type": "application/json" };
    if (d.header) headers[d.header] = "1";
    var page = (d.page || document.title) + (location.hash ? " " + location.hash : "");
    send.disabled = true; note.className = "rp-note"; note.textContent = "sending…";
    fetch(d.endpoint || "api/report", { method: "POST", credentials: "same-origin", headers: headers, body: JSON.stringify({ page: page, text: text }) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { r: r, j: j }; }); })
      .then(function (x) {
        if (x.r.status === 202) { note.textContent = "Still filing it — it will be in the register."; area.value = ""; return; }
        if (!x.r.ok) throw new Error(x.j.reason || "the server answered " + x.r.status);
        note.textContent = x.j.said || "Sent."; area.value = "";
      })
      .catch(function (err) { note.className = "rp-note rp-bad"; note.textContent = "Not sent — " + err.message + ". Your words are still here."; send.disabled = false; });
  });
  window.reportProblem = open;
})();
