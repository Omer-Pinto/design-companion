// Shared behaviour of the three mocks. Each mock page sets window.MOCK (look and level-1 view) before loading this.
(function () {
  const M = window.MAP, MOCK = window.MOCK || {};
  const $ = (s, r = document) => r.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const S = { zone: null, sel: null, prev: false, hl: null, box: null, more: false };
  const LABEL = { approved: "approved", pending: "waiting for you", affected: "back for approval", fork: "your choice", rejected: "rejected" };
  const MARK = { approve: "you approved", reject: "you rejected", needs_details: "you asked for details" };
  const CHANGE = { new: "New this round", changed: "Changed this round", back_for_approval: "Back for your approval" };
  const ORDER = ["approved", "affected", "pending", "fork", "rejected"];
  M.decisions.forEach(d => (d._orig = d.status));

  // ---- data helpers
  let prevCache;
  const prevList = () => M.decisions.filter(d => d.from_agents.change !== "new")
    .map(d => ({ ...d, status: d._orig, ...(d._prev || {}), from_agents: {}, from_human: {} }))
    .concat(M._removed);
  const list = () => (S.prev ? (prevCache ??= prevList()) : M.decisions);
  const byId = id => list().find(d => d.id === id);
  const zoneOf = id => M.zones.find(z => z.id === id);
  const look = d => (d.from_human.mark === "approve" ? "approved" : d.status);
  const needsYou = d => !S.prev && ["pending", "affected", "fork"].includes(d.status) && !d.from_human.mark;
  const touched = d => !!S.hl && (S.hl === "all" ? !!d.from_agents.change : d.from_agents.change === S.hl);
  function downstream(id) {
    const out = new Set(), q = [id];
    while (q.length) { const c = q.shift(); for (const d of list()) if (d.depends_on.includes(c) && !out.has(d.id)) { out.add(d.id); q.push(d.id); } }
    return [...out];
  }
  const trimSet = () => new Set(list().filter(d => d.status === "rejected").flatMap(d => downstream(d.id)));

  // layer = 1 + the deepest prerequisite inside the same set. No cycles expected.
  function layerOf(nodes) {
    const L = {}, by = Object.fromEntries(nodes.map(n => [n.id, n]));
    const f = n => (L[n.id] ??= Math.max(-1, ...n.deps.filter(x => by[x]).map(x => f(by[x]))) + 1);
    nodes.forEach(f);
    return L;
  }
  // rows by layer, each row centred; inside a row, order by where the prerequisites sit
  function place(nodes, L, o, rank) {
    const rows = []; nodes.forEach(n => (rows[L[n.id]] ??= []).push(n));
    const wide = Math.max(...rows.map(r => r.length)), gw = wide * o.W + (wide - 1) * o.gx, pos = {};
    rows.forEach((r, l) => {
      const b = n => { const xs = n.deps.map(d => pos[d]?.x).filter(x => x != null); return xs.length ? xs.reduce((a, c) => a + c, 0) / xs.length : gw / 2; };
      r.sort((a, c) => (rank ? rank(a) - rank(c) : 0) || b(a) - b(c));
      const rw = r.length * o.W + (r.length - 1) * o.gx;
      r.forEach((n, i) => (pos[n.id] = { x: (gw - rw) / 2 + i * (o.W + o.gx), y: l * (o.H + o.gy) }));
    });
    return { pos, w: gw, h: rows.length * (o.H + o.gy) - o.gy };
  }
  const curve = (sx, sy, tx, ty) => { const k = Math.max(24, (ty - sy) / 2); return `M${sx},${sy} C${sx},${sy + k} ${tx},${ty - k} ${tx},${ty - 7}`; };

  // zones with the arrows between them, worked out from the decisions' links
  function info() {
    const zs = M.zones.map(z => ({ id: z.id, deps: [] }));
    for (const d of list()) for (const p of d.depends_on) {
      const pz = byId(p)?.zone, z = zs.find(z => z.id === d.zone);
      if (pz && pz !== d.zone && !z.deps.includes(pz)) z.deps.push(pz);
    }
    const L = layerOf(zs);
    return zs.map(z => {
      const ds = list().filter(d => d.zone === z.id), counts = {};
      ds.forEach(d => (counts[look(d)] = (counts[look(d)] || 0) + 1));
      return { ...zoneOf(z.id), deps: z.deps, layer: L[z.id], ds, counts, waiting: ds.filter(needsYou).length, touched: ds.some(touched) };
    }).sort((a, b) => a.layer - b.layer);
  }
  const zoneLine = z => `${z.ds.length} decisions` + (z.waiting ? ` · ${z.waiting} waiting for you` : S.prev ? "" : " · nothing waiting");

  // ---- level 2 (and the one-graph mock): the topological graph
  const ARROW = `<defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker></defs>`;
  function renderGraph(el, ds) {
    const o = Object.assign({ W: 224, H: 132, gx: 26, gy: 58 }, MOCK.node || {});
    const nodes = ds.map(d => ({ id: d.id, deps: d.depends_on, zone: d.zone }));
    const zl = Object.fromEntries(info().map((z, i) => [z.id, i]));
    const P = place(nodes, layerOf(nodes), o, MOCK.flat ? n => zl[n.zone] : null);
    const ids = new Set(nodes.map(n => n.id)), trim = trimSet(), pad = 10;
    let edges = "", html = "";
    for (const d of ds) for (const p of d.depends_on) if (ids.has(p)) {
      const a = P.pos[p], b = P.pos[d.id], on = S.sel === d.id || S.sel === p;
      const quiet = !touched(d) && !touched(byId(p));
      const off = MOCK.flat && S.zone && d.zone !== S.zone && byId(p).zone !== S.zone;
      edges += `<path class="edge${on ? " on" : ""}${quiet ? " quiet" : ""}${off ? " off" : ""}" d="${curve(a.x + o.W / 2 + pad, a.y + o.H + pad, b.x + o.W / 2 + pad, b.y + pad)}" marker-end="url(#arr)"/>`;
    }
    for (const d of ds) {
      const p = P.pos[d.id], outside = d.depends_on.map(byId).filter(x => x && x.zone !== d.zone);
      const xz = !MOCK.flat && outside.length
        ? `<span class="xz" title="${esc(outside.map(x => zoneOf(x.zone).title + ": " + x.statement).join("\n"))}">depends on ${esc(zoneOf(outside[0].zone).title)}: ${esc(outside[0].statement)}${outside.length > 1 ? ` (+${outside.length - 1})` : ""}</span>` : "";
      const cls = ["node", "st-" + look(d), d.kind, touched(d) && "touched", S.sel === d.id && "sel", trim.has(d.id) && "trim",
        MOCK.flat && S.zone && d.zone !== S.zone && "off"].filter(Boolean).join(" ");
      html += `<button class="${cls}" data-id="${d.id}" style="left:${p.x + pad}px;top:${p.y + pad}px;width:${o.W}px;height:${o.H}px">
        <span class="top"><span>${esc(MOCK.flat ? zoneOf(d.zone).title : d.kind)}</span><span>${esc(trim.has(d.id) ? "will be trimmed" : d.from_human.mark ? MARK[d.from_human.mark] : LABEL[d.status])}</span></span>
        <span class="ttl">${esc(d.title)}</span><span class="stmt">${esc(d.statement)}</span>${xz}</button>`;
    }
    el.innerHTML = `<div class="graph" style="width:${P.w + pad * 2}px;height:${P.h + pad * 2}px"><svg width="${P.w + pad * 2}" height="${P.h + pad * 2}">${ARROW}${edges}</svg>${html}</div>`;
  }

  // ---- level 1, default look: zones as cards, in topological order too
  function zoneCards(el, zi) {
    const o = { W: 270, H: 132, gx: 44, gy: 52 }, pad = 10;
    const P = place(zi.map(z => ({ id: z.id, deps: z.deps })), Object.fromEntries(zi.map(z => [z.id, z.layer])), o);
    let edges = "", html = "";
    for (const z of zi) for (const p of z.deps) {
      const a = P.pos[p], b = P.pos[z.id];
      edges += `<path class="edge" d="${curve(a.x + o.W / 2 + pad, a.y + o.H + pad, b.x + o.W / 2 + pad, b.y + pad)}" marker-end="url(#arr)"/>`;
    }
    for (const z of zi) {
      const p = P.pos[z.id];
      html += `<button class="zcard${z.touched ? " touched" : ""}" data-zone="${z.id}" style="left:${p.x + pad}px;top:${p.y + pad}px;width:${o.W}px;height:${o.H}px">
        <h3>${esc(z.title)}</h3><p>${esc(z.summary)}</p>
        <span class="bar">${ORDER.map(s => (z.counts[s] ? `<i class="st-${s}" style="flex:${z.counts[s]}"></i>` : "")).join("")}</span>
        <small>${zoneLine(z)}${z.state === "complete" ? " · complete" : ""}</small></button>`;
    }
    el.innerHTML = `<div class="graph" style="width:${P.w + pad * 2}px;height:${P.h + pad * 2}px"><svg width="${P.w + pad * 2}" height="${P.h + pad * 2}">${ARROW}${edges}</svg>${html}</div>`;
  }

  // ---- the card: one decision in a few words; the rest is behind "More"
  function panel() {
    const el = $("#panel"), d = S.sel && byId(S.sel), shut = `<button class="x" data-act="shut" aria-label="Close">×</button>`;
    if (!d) {
      el.innerHTML = S.box === "report" ? `${shut}<p class="crumb">Round ${M.round}</p><p class="one">${esc(M.report.summary)}</p>`
        : S.box === "removed" ? `${shut}<p class="crumb">Removed this round</p>` + M.report.zones.flatMap(z => z.removed).map(r => `<p class="one"><s>${esc(r.statement)}</s><br><span class="hint">${esc(r.why)}</span></p>`).join("")
        : "";
      return;
    }
    const fa = d.from_agents, fh = d.from_human, down = downstream(d.id);
    const link = x => `<li><a data-id="${x.id}">${x.zone !== d.zone ? `<b>${esc(zoneOf(x.zone).title)}:</b> ` : ""}${esc(x.title)}</a></li>`;
    const deps = d.depends_on.map(byId).filter(Boolean), kids = list().filter(x => x.depends_on.includes(d.id));
    const btn = (v, t) => `<button data-act="mark" data-v="${v}" class="${fh.mark === v ? "on" : ""}">${t}</button>`;
    const say = fh.mark === "reject" || fh.mark === "needs_details" || fh.comment;
    el.innerHTML = `${shut}<p class="crumb">${esc(zoneOf(d.zone).title)} · ${d.kind} · <span class="pill st-${look(d)}">${fh.mark ? MARK[fh.mark] : LABEL[d.status]}</span></p>
      <h2>${esc(d.statement)}</h2>
      ${fa.reply || fa.change ? `<p class="one"><b>${fa.reply ? "Answer to your comment." : CHANGE[fa.change] + "."}</b> ${esc(fa.reply || fa.change_note)}</p>` : ""}
      ${d.options.map(o => `<button class="opt${fh.choice === o.id ? " on" : ""}" data-act="choice" data-v="${o.id}" ${S.prev ? "disabled" : ""}>${esc(o.text)}${o.id === d.recommended ? " <em>recommended</em>" : ""}</button>`).join("")}
      <div class="acts">${S.prev ? "" : btn("approve", "Approve") + btn("needs_details", "Needs details") + btn("reject", "Reject")}<button data-act="more" class="quiet${S.more ? " on" : ""}">More</button></div>
      ${!S.prev && say ? `<textarea id="cmt" rows="2" placeholder="Why? (goes back to the agents)">${esc(fh.comment)}</textarea>` : ""}
      ${fh.mark === "reject" && down.length ? `<p class="hint">The ${down.length} decision${down.length > 1 ? "s" : ""} under it will be trimmed too.</p>` : ""}
      ${S.more ? `<div class="more"><p>${esc(d.details)}</p>
        ${fa.reply && fa.change ? `<p><b>${CHANGE[fa.change]}.</b> ${esc(fa.change_note)}</p>` : ""}
        ${d._prev?.statement ? `<p class="was">Before: ${esc(d._prev.statement)}</p>` : ""}
        ${deps.length ? `<h5>Depends on</h5><ul>${deps.map(link).join("")}</ul>` : ""}
        ${kids.length ? `<h5>Needed by</h5><ul>${kids.map(link).join("")}</ul>` : ""}</div>` : ""}`;
  }

  // ---- top bar
  function bar() {
    const z = S.zone && zoneOf(S.zone), marks = M.decisions.filter(d => d.from_human.mark || d.from_human.comment).length;
    const waiting = M.decisions.filter(needsYou).length;
    const chip = (k, t, n = M.decisions.filter(d => d.from_agents.change === k).length) => (n ? `<button data-act="hl" data-v="${k}" class="chip${S.hl === k ? " on" : ""}">${n} ${t}</button>` : "");
    const where = MOCK.flat
      ? `<a data-act="focus" data-v="" class="${S.zone ? "" : "here"}">All zones</a>` + M.zones.map(q => `<a data-act="focus" data-v="${q.id}" class="${S.zone === q.id ? "here" : ""}">${esc(q.title)}</a>`).join("")
      : `<a data-act="home" class="${z ? "" : "here"}">Whole map</a>${z ? ` <span>›</span> <a class="here">${esc(z.title)}</a>` : ""}`;
    $("#bar").innerHTML = `<div class="brand"><b>${esc(M.title)}</b><span>round ${S.prev ? M.round - 1 + " (read-only)" : M.round} · slackness ${M.settings.slackness}</span></div>
      <nav class="crumbs">${where}</nav>
      <div class="tools">
        ${S.prev ? "" : `<button data-act="report" class="quiet">Round ${M.round}:</button>` + chip("new", "new") + chip("changed", "changed") + chip("back_for_approval", "back for approval") + chip("removed", "removed", M.report.zones.reduce((a, q) => a + q.removed.length, 0))}
        <button data-act="prev" class="${S.prev ? "on" : ""}">Last round</button>
        ${MOCK.queue ? `<button data-act="next" ${waiting ? "" : "disabled"}>Next for you (${waiting})</button>` : ""}
        <button class="primary" data-act="send">Send back (${marks})</button>
      </div>`;
  }

  function render() {
    document.body.classList.toggle("dimming", !!S.hl && S.hl !== "removed" && !S.prev);
    document.body.classList.toggle("overview", !MOCK.flat && !S.zone);
    bar();
    const stage = $("#stage");
    if (MOCK.flat) renderGraph(stage, list());
    else if (!S.zone) (MOCK.overview || zoneCards)(stage, info());
    else (MOCK.zoneView || renderGraph)(stage, list().filter(d => d.zone === S.zone));
    panel();
  }

  function act(a, v) {
    const d = S.sel && byId(S.sel);
    if (a === "home") { S.zone = null; S.sel = null; S.box = null; }
    else if (a === "hl") { S.hl = S.hl === v ? null : v; S.box = S.hl === "removed" ? "removed" : null; if (S.box) S.sel = null; }
    else if (a === "more") S.more = !S.more;
    else if (a === "shut") { S.sel = null; S.box = null; }
    else if (a === "prev") { S.prev = !S.prev; if (S.sel && !byId(S.sel)) S.sel = null; }
    else if (a === "report") { S.sel = null; S.box = S.box === "report" ? null : "report"; }
    else if (a === "focus") S.zone = v || null;
    else if (a === "next") {
      const all = M.decisions.map(x => ({ id: x.id, deps: x.depends_on })), L = layerOf(all);
      const q = [...M.decisions].sort((x, y) => L[x.id] - L[y.id]).filter(x => needsYou(x) || x.id === S.sel);
      const n = q[(q.findIndex(x => x.id === S.sel) + 1) % q.length];
      if (n) { S.sel = n.id; if (S.zone && !MOCK.flat) S.zone = n.zone; }
    }
    else if (a === "send") {
      const out = JSON.parse(JSON.stringify(M, (k, x) => (k[0] === "_" ? undefined : x))); out.sent_by = "human";
      $("#dlg").innerHTML = `<h2>What goes back to the agents</h2><p>The full map, with your replies in <code>from_human</code>.</p><pre>${esc(JSON.stringify(out, null, 2))}</pre><button data-act="close">Close</button>`;
      $("#dlg").showModal(); return;
    }
    else if (a === "close") { $("#dlg").close(); return; }
    else if (a === "mark" && d) { const h = d.from_human; h.mark = h.mark === v ? null : v; if (h.mark !== "approve") h.choice = null; d.status = h.mark === "reject" ? "rejected" : d._orig; }
    else if (a === "choice" && d) { d.from_human.choice = v; d.from_human.mark = "approve"; d.status = d._orig; }
    render();
  }

  document.addEventListener("click", e => {
    const t = e.target.closest("[data-act],[data-id],[data-zone]"); if (!t) return;
    if (t.dataset.act) return act(t.dataset.act, t.dataset.v);
    if (t.dataset.id) { const d = byId(t.dataset.id); if (!d) return; S.sel = d.id; S.box = null; if (S.zone && !MOCK.flat) S.zone = d.zone; }
    else { S.zone = t.dataset.zone; S.sel = null; S.box = null; }
    render();
  });
  document.addEventListener("input", e => { if (e.target.id === "cmt" && S.sel) byId(S.sel).from_human.comment = e.target.value; });

  // a link may open a view directly, for example mock.html#zone=api&sel=api-bulk&dim=1
  new URLSearchParams(location.hash.slice(1)).forEach((v, k) => { if (k in S) S[k] = v === "1" ? true : v; });
  window.DM = { S, trimSet, zoneOf, byId, place, layerOf, curve, esc, zoneLine, look, touched, list, render };
  render();
})();
