// Kagaz front end. Plain JS, no build step.
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const api = async (path, body) => {
  const res = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
};
const STATUS = {
  ready: "Ready to apply", on_track: "On track", tight: "Tight", not_possible: "Not possible", missed: "Missed", ineligible: "Not eligible",
};
const fmt = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
const days = (n) => (n === 0 ? "today" : n === 1 ? "1 day" : `${n} days`);

let state = { sid: null, rep: null, cy: null, queries: {} };

function md(text) {
  // tiny markdown: **bold**, "- " bullets, paragraphs
  const lines = esc(text).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").split("\n");
  let html = "", inList = false;
  for (const l of lines) {
    if (l.startsWith("- ")) { if (!inList) { html += "<ul>"; inList = true; } html += `<li>${l.slice(2)}</li>`; }
    else { if (inList) { html += "</ul>"; inList = false; } if (l.trim()) html += `<p>${l}</p>`; }
  }
  return html + (inList ? "</ul>" : "");
}

function cite(src) {
  if (!src) return "";
  const s = typeof src === "string" ? state.rep.sources[src] : src;
  if (!s) return "";
  const title = esc(`${s.title}${s.note ? " — " + s.note : ""}`);
  return s.url ? `<a class="cite" href="${esc(s.url)}" target="_blank" rel="noopener" title="${title}">${esc(s.id)}</a>`
               : `<span class="cite" title="${title}">${esc(s.id)}</span>`;
}

async function init() {
  const [students, meta, queries] = await Promise.all([api("/api/students"), api("/api/meta"), api("/api/queries")]);
  state.queries = queries;
  $("#student").innerHTML = students.map((s) => `<option value="${esc(s.id)}">${esc(s.name)} · ${esc(s.course)}</option>`).join("");
  $("#today").textContent = `planning date ${meta.today}`;
  $("#store").textContent = `relate: ${meta.store}`;
  $("#mode").textContent = meta.llm ? "· Claude over graph tools" : "· graph router, no API key";
  $("#student").onchange = () => load($("#student").value);
  $("#reset").onclick = async () => { await api("/api/reset", {}); load(state.sid); };
  $("#askForm").onsubmit = (e) => { e.preventDefault(); const q = $("#q").value.trim(); if (q) ask(q); $("#q").value = ""; };
  renderQueries();
  const first = students.find((s) => s.id === "priya") || students[0];
  $("#student").value = first.id;
  load(first.id);
}

async function load(sid) {
  state.sid = sid;
  const [rep, graph] = await Promise.all([api(`/api/report/${sid}`), api(`/api/graph/${sid}`)]);
  state.rep = rep;
  renderHeadline(); renderSchemes(); renderToGet(); renderTrips(); renderReuse(); renderExpiring(); renderGraph(graph);
  renderSuggestions();
  $("#detail").innerHTML = `<h3>Details</h3><p class="muted">Pick a document or a scheme in the graph.</p>`;
}

function renderHeadline() {
  const r = state.rep, el = $("#headline");
  const elig = r.schemes.filter((s) => s.eligible);
  const tight = elig.filter((s) => s.status === "tight"), lost = elig.filter((s) => s.status === "not_possible");
  const first = r.to_get.filter((t) => t.start_day === 0).sort((a, b) => (b.critical - a.critical) || (b.unlocks - a.unlocks))[0];
  let h = `${esc(r.student.name)} qualifies for <b>${elig.length}</b> of ${r.schemes.length} schemes. `;
  if (lost.length) h += `${lost.length} can't be finished before its deadline. `;
  if (tight.length) h += `${tight.length} ${tight.length === 1 ? "is" : "are"} tight. `;
  if (first) h += `Start with the <b>${esc(first.name)}</b> today: it opens the way to ${first.unlocks} scheme${first.unlocks > 1 ? "s" : ""}.`;
  else h += "Every paper is in hand.";
  el.innerHTML = h;
}

function renderSchemes() {
  const r = state.rep;
  const order = { tight: 0, not_possible: 1, on_track: 2, ready: 3, missed: 4 };
  const list = [...r.schemes].sort((a, b) => (b.eligible - a.eligible) || ((order[a.status] ?? 9) - (order[b.status] ?? 9)));
  $("#schemeList").innerHTML = list.map((s) => {
    const st = s.eligible ? s.status : "ineligible";
    let body = "";
    if (s.eligible) {
      const left = Math.max(0, (new Date(s.deadline) - new Date(r.today)) / 864e5);
      const need = Math.max(0, (new Date(s.ready_on) - new Date(r.today)) / 864e5);
      const pct = left ? Math.min(100, (need / left) * 100) : 100;
      const slack = s.slack_days >= 0 ? `${s.slack_days} days to spare` : `${-s.slack_days} days short`;
      body = `<div class="meta"><span>Deadline ${fmt(s.deadline)}</span><span>Ready ${fmt(s.ready_on)}</span></div>
              <div class="bar ${st}"><i style="width:${pct}%"></i></div>
              <div class="why">${s.critical_path.length ? "Longest chain: " + s.critical_path.map((d) => esc(r.documents[d].name)).join(" → ") + ` · ${slack}` : "All papers in hand"}</div>`;
    } else {
      const fail = s.criteria.filter((c) => c.result !== "pass");
      body = `<div class="why">${fail.map((c) => `${esc(c.text)} ${cite(c.source)}`).join("<br>")}</div>`;
    }
    return `<div class="scheme ${st}" data-id="${esc(s.id)}">
      <span class="badge b-${st}">${STATUS[st]}</span>
      <div class="name">${esc(s.name)}</div><div class="prov">${esc(s.provider)}</div>${body}</div>`;
  }).join("");
  document.querySelectorAll(".scheme").forEach((el) => (el.onclick = () => showScheme(el.dataset.id)));
}

function renderToGet() {
  const r = state.rep;
  const items = [...r.to_get].sort((a, b) => (a.start_day - b.start_day) || (b.critical - a.critical) || (b.unlocks - a.unlocks));
  $("#toGet").innerHTML = items.length ? items.map((t) => `<li><a href="#" data-doc="${esc(t.doc)}">${esc(t.name)}</a>${t.critical ? '<span class="crit-tag">critical</span>' : ""}
      <span class="sub">${t.start_day === 0 ? "Can start today" : `Starts after day ${t.start_day}`} · ready ${t.receipt_only ? "(receipt) " : ""}in ${days(t.ready_day)} · ${esc(t.office)} · unlocks ${t.unlocks}</span></li>`).join("")
    : `<li class="muted">Nothing missing.</li>`;
  document.querySelectorAll("#toGet a").forEach((a) => (a.onclick = (e) => { e.preventDefault(); showDoc(a.dataset.doc); }));
}

function renderTrips() {
  const t = state.rep.trips;
  $("#trips").innerHTML = t.length ? t.map((x) => `<div class="trip"><b>${esc(x.office)}</b>${x.critical_items ? '<span class="crit-tag">critical</span>' : ""}
      <div>${x.documents.map(esc).join(", ")}</div><div class="muted">${esc(x.note)} · longest wait ${days(x.longest_wait_days)}</div></div>`).join("")
    : `<p class="muted">No trips needed right now.</p>`;
}

function renderReuse() {
  const r = state.rep.reuse;
  $("#reuse").innerHTML = r.length ? r.slice(0, 6).map((x) => `<li><b>${esc(x.name)}</b> serves ${x.used_by} schemes</li>`).join("") : `<li class="muted">No shared papers yet.</li>`;
}

function renderExpiring() {
  const r = state.rep.expiring;
  $("#expiring").innerHTML = r.length ? r.map((x) => `<li><a href="#" data-doc="${esc(x.doc)}">${esc(x.name)}</a> ${x.expired ? "expired" : "expires"} ${fmt(x.expires_on)}
      <span class="sub">${x.affects.length ? "Affects " + x.affects.map(esc).join(", ") : "Not used by your schemes"}</span></li>`).join("")
    : `<li class="muted">Nothing expires in the next 90 days.</li>`;
  document.querySelectorAll("#expiring a").forEach((a) => (a.onclick = (e) => { e.preventDefault(); showDoc(a.dataset.doc); }));
}

function renderGraph(g) {
  const color = { have: "#2f6b3a", todo: "#b3261e", expired: "#c27a12", receipt: "#3b5ba5", alt: "#a59d8f" };
  const schemeColor = { ready: "#2f6b3a", on_track: "#2f6b3a", tight: "#c27a12", not_possible: "#b3261e", missed: "#b3261e", ineligible: "#cfc7b8" };
  if (state.cy) state.cy.destroy();
  state.cy = cytoscape({
    container: $("#cy"),
    elements: [...g.nodes, ...g.edges],
    wheelSensitivity: 0.25,
    style: [
      { selector: "node", style: { label: "data(label)", "font-size": 10, "text-wrap": "wrap", "text-max-width": 110, "text-valign": "bottom", "text-margin-y": 4, color: "#1d2733", "font-family": "Georgia, serif" } },
      { selector: "node[kind='student']", style: { shape: "round-rectangle", width: 120, height: 34, "background-color": "#1d2733", color: "#fff", "text-valign": "center", "text-margin-y": 0, "font-size": 12 } },
      { selector: "node[kind='scheme']", style: { shape: "round-rectangle", width: 22, height: 22, "background-color": (n) => schemeColor[n.data("state")] || "#999", "border-width": 2, "border-color": "#1d2733" } },
      { selector: "node[kind='scheme'][state='ineligible']", style: { "border-color": "#cfc7b8", color: "#a59d8f" } },
      { selector: "node[kind='document']", style: { shape: "ellipse", width: 18, height: 18, "background-color": (n) => color[n.data("state")] } },
      { selector: "node[kind='document'][?critical]", style: { width: 24, height: 24, "border-width": 3, "border-color": "#1d2733" } },
      { selector: "node[kind='office']", style: { shape: "diamond", width: 16, height: 16, "background-color": "#efe7d6", "border-width": 1, "border-color": "#6b6457", color: "#6b6457", "font-size": 9 } },
      { selector: "edge", style: { width: 1.2, "line-color": "#cbbfa8", "curve-style": "bezier", "target-arrow-shape": "triangle", "target-arrow-color": "#cbbfa8", "arrow-scale": 0.7 } },
      { selector: "edge[kind='ineligible']", style: { "line-style": "dotted", "line-color": "#e2d9c6", "target-arrow-color": "#e2d9c6" } },
      { selector: "edge[kind='needs_any']", style: { "line-style": "dashed" } },
      { selector: "edge[kind='issued_at']", style: { "line-style": "dotted", "target-arrow-shape": "none" } },
      { selector: "edge[?critical]", style: { width: 3, "line-color": "#b3261e", "target-arrow-color": "#b3261e" } },
      { selector: ".hl", style: { "line-color": "#b3261e", "target-arrow-color": "#b3261e", width: 3, "z-index": 9 } },
      { selector: "node.hl", style: { "border-width": 3, "border-color": "#b3261e" } },
      { selector: ".faded", style: { opacity: 0.18 } },
    ],
    layout: { name: "breadthfirst", roots: "#st", directed: true, spacingFactor: 1.05, padding: 16,
      boundingBox: { x1: 0, y1: 0, w: $("#cy").clientWidth || 900, h: $("#cy").clientHeight || 520 } },
  });
  // critical chain edges between documents
  const r = state.rep;
  for (const s of r.schemes.filter((x) => x.eligible && x.critical_path.length > 1)) {
    for (let i = 0; i < s.critical_path.length - 1; i++) {
      state.cy.$id(`n:${s.critical_path[i + 1]}:${s.critical_path[i]}`).data("critical", s.status !== "on_track");
    }
  }
  state.cy.on("tap", "node", (e) => {
    const d = e.target.data();
    if (d.kind === "document") showDoc(d.ref);
    if (d.kind === "scheme") showScheme(d.ref);
  });
  state.cy.on("tap", (e) => { if (e.target === state.cy) state.cy.elements().removeClass("hl faded"); });
}

function focusNode(id) {
  const cy = state.cy; if (!cy) return;
  const n = cy.$id(id); if (!n.length) return;
  const hood = n.predecessors().union(n.successors()).union(n);
  cy.elements().addClass("faded").removeClass("hl");
  hood.removeClass("faded"); hood.addClass("hl"); n.removeClass("hl");
}

async function showDoc(doc) {
  const r = state.rep, d = r.documents[doc];
  focusNode(`d:${doc}`);
  const [why, impact] = await Promise.all([api(`/api/why/${state.sid}/${doc}`), api(`/api/impact/${state.sid}/${doc}`)]);
  const held = doc in r.holds, todo = r.to_get.find((t) => t.doc === doc);
  const exp = r.holds[doc];
  let status = held ? (exp && exp < r.today ? `Expired on ${fmt(exp)}` : `You have it${exp ? `, valid until ${fmt(exp)}` : ""}`) : "You don't have it";
  if (todo) status += ` · ${todo.start_day === 0 ? "you can start today" : `start after day ${todo.start_day}`}, ready in ${days(todo.ready_day)}`;
  $("#detail").innerHTML = `<h3>${esc(d.name)}</h3>
    <p class="muted">${esc(d.how)}. ${esc(d.office)}, about ${days(d.days)}.</p>
    <p><b>${esc(status)}</b></p>
    <h4>Why you need it</h4>
    ${why.length ? why.map((w) => `<div class="chain">${w.chain.map((c, i) => `<span>${esc(c)}</span>`).join(" → ")} ${[...new Set(w.sources)].map(cite).join("")}</div>`).join("") : '<p class="muted">No scheme you qualify for needs it.</p>'}
    <h4>If it's missing or expired</h4>
    ${impact.length ? `<ul class="list small">${impact.map((i) => `<li>${esc(i.scheme)} <span class="sub">due ${fmt(i.deadline)} · via ${i.through.map(esc).join(", ")}</span></li>`).join("")}</ul>` : '<p class="muted">Nothing you apply for depends on it.</p>'}
    <div class="actions">${held && !(exp && exp < r.today) ? `<button class="ghost" id="unhold">Mark as not held</button>` : `<button id="hold">I have it now</button>`}</div>`;
  const btn = $("#hold") || $("#unhold");
  btn.onclick = async () => { await api("/api/hold", { sid: state.sid, doc, have: btn.id === "hold" }); await load(state.sid); showDoc(doc); };
}

function showScheme(id) {
  const r = state.rep, s = r.schemes.find((x) => x.id === id);
  focusNode(`s:${id}`);
  const crit = s.criteria.map((c) => `<li>${c.result === "pass" ? "✓" : c.result === "fail" ? "✗" : "?"} ${esc(c.text)} ${cite(c.source)}</li>`).join("");
  const reqs = (s.requirements || []).map((q) => `<li>${esc(q.name)} <span class="sub">${{ have: "in hand", missing: `to get, ${days(q.days)}`, expired: `expired, renew in ${days(q.days)}`, receipt: `application receipt is enough, ${days(q.days)}` }[q.state]}${q.conditional ? " · applies to your profile" : ""}</span></li>`).join("");
  $("#detail").innerHTML = `<h3>${esc(s.name)}</h3><p class="muted">${esc(s.provider)}. ${esc(s.benefit)}. Deadline ${fmt(s.deadline)}. ${cite(s.criteria[0]?.source)}</p>
    <h4>Rules</h4><ul class="list small">${crit}</ul>
    ${s.eligible ? `<h4>Papers</h4><ul class="list small">${reqs}</ul>` : ""}`;
}

function renderSuggestions() {
  const r = state.rep;
  const sug = ["What should I do first?", "Which schemes do I qualify for?"];
  const exp = r.expiring.find((x) => x.expired); if (exp) sug.push(`What if my ${exp.name.toLowerCase()} expired?`);
  const crit = r.to_get.find((t) => t.critical && t.start_day > 0); if (crit) sug.push(`Why do I need the ${crit.name.toLowerCase()}?`);
  const bad = r.schemes.find((s) => !s.eligible); if (bad) sug.push(`Why can't I get the ${bad.name}?`);
  sug.push("What's the capital of France?");
  $("#suggest").innerHTML = sug.map((q) => `<button type="button">${esc(q)}</button>`).join("");
  document.querySelectorAll("#suggest button").forEach((b) => (b.onclick = () => ask(b.textContent)));
  $("#chat").innerHTML = "";
}

async function ask(q) {
  const chat = $("#chat");
  chat.insertAdjacentHTML("beforeend", `<div class="msg me">${esc(q)}</div>`);
  chat.scrollTop = chat.scrollHeight;
  const a = await api("/api/ask", { sid: state.sid, question: q });
  chat.insertAdjacentHTML("beforeend", `<div class="msg bot">${md(a.answer)}<div>${a.citations.map(cite).join("")}</div>
    <div class="muted" style="font-size:11px;margin-top:4px">${esc(a.mode)}${a.intent ? " · " + esc(a.intent) : ""}</div></div>`);
  chat.scrollTop = chat.scrollHeight;
}

function renderQueries() {
  const pick = ["requires", "needs", "why", "impact", "leverage", "trips", "reuse", "expiring", "write_eligible", "write_must_get"];
  $("#queries").innerHTML = pick.map((k) => `<h4>${k}</h4><pre>${esc(state.queries[k])}</pre>`).join("");
}

init().catch((e) => { $("#headline").textContent = "Could not load Kagaz: " + e.message; });
