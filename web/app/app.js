// One page, no framework: the strip on top, the step's screen under it. Run against contract.py.
const q = new URLSearchParams(location.search);
const project = q.get("project"), design = q.get("design");
const STEPS = [["mode", "Running mode"], ["zones", "Zones"], ["map", "Design map"], ["tasks", "Task breakdown"], ["done", "Done"]];
const ORDER = STEPS.map(([k]) => k);
const $ = (id) => document.getElementById(id);

function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) if (v != null) k.startsWith("on") ? e.addEventListener(k.slice(2), v) : k === "text" ? (e.textContent = v) : e.setAttribute(k, v);
  e.append(...kids.flat().filter((x) => x != null));
  return e;
}
const enc = encodeURIComponent;
async function call(method, path, body) {
  const url = `/api${path}${path.includes("?") ? "&" : "?"}project=${enc(project || "")}`;
  const r = await fetch(url, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  const data = await r.json();
  if (!r.ok) { toast(data.error || r.statusText); throw new Error(data.error); }
  return data;
}
const D = `/designs/${enc(design || "")}`;
function toast(msg) { const t = $("toast") || document.body.appendChild(h("div", { id: "toast", class: "bad", style: "position:fixed;bottom:8px;left:12px" })); t.textContent = msg; }

let state, status, seen = "";
let goodMap = true; // false only on the map step with no round that passed its checks
let saving = Promise.resolve();
const DEFAULT_SETTINGS = { agent_runway: 3 }; // the map's default runway, used when no round exists yet
// While a round runs the server refuses edits, so the screen is read-only.
const elapsed = (s) => s.started_at ? `${Math.max(0, Math.round((Date.now() - Date.parse(s.started_at)) / 1000))} s` : "";
// A failed round allows only Run Round, like a running one allows only Stop: the rest of the screen is read-only.
const lock = (box) => { if (status.state === "running" || status.state === "failed") box.querySelectorAll("input,textarea,button").forEach((e) => (e.disabled = true)); return box; };

// ---------- first screen ----------
async function first() {
  const main = $("main");
  const folder = h("input", { id: "folder", value: project || "", placeholder: "/absolute/path/of/the/project" });
  const out = h("div", { id: "found", class: "stack" });
  const open = async (path) => {
    out.replaceChildren();
    const info = await fetch(`/api/project?path=${enc(path)}`).then((r) => r.json());
    if (!info.exists) return out.append(h("p", { class: "bad", text: "That folder does not exist." }));
    const list = await fetch(`/api/designs?project=${enc(path)}`).then((r) => r.json());
    const name = h("input", { id: "name", placeholder: "Name" }), feature = h("textarea", { id: "feature", placeholder: "The feature, in a few lines" });
    out.append(
      h("h2", { text: "Designs in this project" }),
      list.designs.length ? h("ul", {}, list.designs.map((d) => h("li", {}, h("a", { href: `?project=${enc(path)}&design=${enc(d.id)}`, text: d.title }), h("span", { class: "muted", text: `  (${d.step})` })))) : h("p", { class: "muted", text: "None yet." }),
      h("h2", { text: "Start a new design" }), name, feature,
      h("button", { id: "start", class: "go", text: "Start", onclick: async () => {
        const r = await fetch(`/api/designs?project=${enc(path)}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.value, feature: feature.value }) });
        const d = await r.json();
        if (!r.ok) return toast(d.error);
        location.href = `?project=${enc(path)}&design=${enc(d.id)}`;
      } }));
  };
  main.append(h("div", { class: "box stack" }, h("h2", { text: "Open a project folder" }), h("div", {}, folder, " ", h("button", { id: "open", onclick: () => open(folder.value) , text: "Open" })), out));
  if (project) open(project);
}

// ---------- strip ----------
const copyBtn = (cmd) => h("button", { class: "copy", text: "Copy", onclick: () => navigator.clipboard?.writeText(cmd).catch(() => {}) });

function strip() {
  const el = $("strip"), cur = state.step, i = ORDER.indexOf(cur);
  const idea = h("span", { class: "step past", text: "Idea" });
  const steps = h("div", { class: "steps" }, idea, STEPS.map(([k, label]) => h("span", { class: `step ${k === cur ? "now" : ORDER.indexOf(k) < i ? "past" : ""}`, "data-step": k, text: label })));
  const busy = status.state === "running", blocked = busy || status.state === "failed", working = ["zones", "map", "tasks"].includes(cur);
  const row = h("div", { class: "row" }, h("b", { text: state.title }), steps);
  if (i > 1) row.append(h("button", { id: "back", disabled: blocked ? "" : null, text: "Back", title: "Reopen the step before", onclick: () => act("POST", `${D}/steps/${ORDER[i - 1]}/reopen`) }));
  if (cur === "zones" || cur === "tasks" || !goodMap) row.append(h("button", { id: "run", disabled: busy ? "" : null, text: "Run Round", onclick: async () => { await saving; await act("POST", `${D}/steps/${cur}/run`); } }));
  if (working && goodMap) row.append(h("button", { id: "accept", class: "go", disabled: blocked ? "" : null, text: { zones: "Accept Zones", map: "Accept map", tasks: "Accept" }[cur], onclick: async () => { await saving; await act("POST", `${D}/steps/${cur}/accept`); } }));
  row.append(h("a", { id: "help", href: "/help", target: "_blank", text: "Help", title: "The map, explained" }));
  const ids = ["zones", "map", "tasks"].map((s) => [s, state.steps[s]]);
  row.append(h("details", { id: "sessions-box" }, h("summary", { text: "Sessions" }), h("div", { id: "sessions" }, ids.map(([s, v]) =>
    h("div", {}, h("b", { text: `${s} (${v.status}) ` }), v.session_id ? h("code", { text: v.session_id }) : h("span", { class: "muted", text: "no session yet" }), " ", v.reattach_command ? [h("code", { class: "reattach", text: v.reattach_command }), " ", copyBtn(v.reattach_command)] : null)))));
  el.replaceChildren(row);
  if (status.state !== "idle") el.append(running());
  el.hidden = false;
}

function running() {
  const s = status, box = h("div", { id: "running", class: "row" });
  if (s.state === "running") {
    box.append(...[h("b", { class: "ok", text: "Running" }), h("span", { id: "elapsed", text: elapsed(s) }), s.session_id ? h("code", { text: s.session_id }) : null, s.reattach_command ? h("code", { class: "reattach", text: s.reattach_command }) : null, s.reattach_command ? copyBtn(s.reattach_command) : null, h("span", { id: "live", class: "muted", text: s.live_line || "" }), h("button", { id: "stop", text: "Stop", onclick: (e) => { e.target.disabled = true; act("POST", `${D}/steps/${s.step}/stop`); } })].filter((x) => x != null)); // DOM append writes "null" for a null
  } else if (s.state === "failed") {
    box.append(h("b", { class: "bad", text: "The round failed:" }), h("ul", { id: "faults", style: "margin:0" }, s.faults.map((f) => h("li", { text: f }))), h("span", { id: "why-off", class: "muted", text: "Nothing can be changed until the round runs again. Only Run Round works." }));
  } else box.append(h("b", { class: "muted", text: "Stopped. Run Round to continue." }));
  return box;
}

// Sessions stays shut unless clicked; any click elsewhere, leaving it, or focus going to the map iframe closes it.
const closeSessions = (e) => { const d = $("sessions-box"); if (d && !(e && e.target instanceof Node && d.contains(e.target))) d.open = false; };
document.addEventListener("click", closeSessions);
window.addEventListener("blur", () => closeSessions());
document.addEventListener("mouseleave", () => closeSessions());

async function act(method, path, body) { await call(method, path, body); await refresh(true); }

// ---------- screens ----------
function mode() {
  return h("div", { class: "box stack" }, h("h2", { text: "Running mode" }), h("p", { class: "muted", text: state.feature }),
    h("div", {}, h("button", { id: "basic", class: "go", text: "Basic", onclick: () => act("PUT", `${D}/mode`, { mode: "basic" }) }), " ",
      h("button", { id: "advanced", disabled: "", text: "Advanced" }), h("span", { class: "muted", text: "  not available yet" })));
}

async function zones() {
  // The newest round may be a failed one (raw hand-in file): show the newest good one, and save changes on its number.
  let n = 0, round = { content: { zones: [] } };
  for (const i of [...state.steps.zones.rounds].reverse()) {
    const r = await call("GET", `${D}/steps/zones/rounds/${i}`);
    if (!r.failed) { n = i; round = r; break; }
  }
  const box = h("div", { class: "box stack" }, h("h2", { text: "Zones" }));
  // No round yet: an empty table, so zones can still be added (sent as new_zones).
  const saved = await call("GET", `${D}/steps/zones/changes`);
  // Built here, never copied from a blank answer: the checked Reply class needs every one of these.
  const ch = { map_id: round.content.map_id || design, round: n || 0, sent_by: "human", settings: round.content.settings || DEFAULT_SETTINGS, comment: saved.comment || "", zones: saved.zones || [], new_zones: saved.new_zones || [], decisions: saved.decisions || [] };
  if (saved.restored_from) ch.restored_from = saved.restored_from;
  const save = () => (saving = call("PUT", `${D}/steps/zones/changes`, ch).catch(() => {}));
  const zc = (id) => { let z = ch.zones.find((x) => x.id === id); if (!z) ch.zones.push((z = { id })); return z; };
  const body = h("tbody");
  const draw = () => {
    body.replaceChildren();
    const row = (id, title, summary, isNew) => {
      const tr = h("tr", { "data-zone": id }, h("td", { class: "t", text: title }), h("td", { class: "s", text: summary }),
        h("td", { class: "act" },
          h("button", { class: "edit", text: "Edit", onclick: () => edit(tr, id, title, summary, isNew) }), " ",
          h("button", { class: "delete", text: "Delete", onclick: () => {
            if (isNew) ch.new_zones = ch.new_zones.filter((z) => z.id !== id); else zc(id).delete = true;
            save(); draw();
          } })));
      body.append(tr);
    };
    for (const z of round.content.zones) {
      const c = ch.zones.find((x) => x.id === z.id) || {};
      if (!c.delete) row(z.id, c.rename ?? z.title, c.summary ?? z.summary, false);
    }
    for (const z of ch.new_zones) row(z.id, z.title, z.summary, true);
  };
  const edit = (tr, id, title, summary, isNew) => {
    const t = h("input", { class: "et", value: title }), s = h("input", { class: "es", value: summary });
    tr.replaceChildren(h("td", {}, t), h("td", {}, s), h("td", { class: "act" }, h("button", { class: "ok-edit", text: "OK", onclick: () => {
      if (isNew) Object.assign(ch.new_zones.find((z) => z.id === id), { title: t.value, summary: s.value });
      else {
        const o = round.content.zones.find((z) => z.id === id), c = zc(id); // only what changed; the other stays null
        c.rename = t.value !== o.title ? t.value : null;
        c.summary = s.value !== o.summary ? s.value : null;
      }
      save(); draw();
    } }), " ", h("button", { text: "Cancel", onclick: draw })));
  };
  const nt = h("input", { id: "new-title", placeholder: "New zone name" }), ns = h("input", { id: "new-summary", placeholder: "What it covers" });
  const add = h("button", { id: "add", text: "Add", onclick: () => {
    if (!nt.value.trim()) return;
    const base = nt.value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "zone"; // no Latin letters or digits: zone, zone-2, ...
    const taken = new Set([...round.content.zones, ...ch.new_zones].map((z) => z.id));
    let id = base;
    for (let k = 2; taken.has(id); k++) id = `${base}-${k}`;
    ch.new_zones.push({ id, title: nt.value.trim(), summary: ns.value });
    nt.value = ns.value = ""; save(); draw();
  } });
  const comment = h("textarea", { id: "comments", placeholder: "Comments for the agents", onchange: () => { ch.comment = comment.value; save(); } });
  comment.value = ch.comment;
  draw();
  box.append(h("table", {}, h("thead", {}, h("tr", {}, h("th", { text: "Name" }), h("th", { text: "Description" }), h("th"))), body),
    h("div", {}, nt, " ", ns, " ", add), comment);
  return lock(box);
}

async function tasks() {
  const box = h("div", { class: "box stack" }, h("h2", { text: "Task breakdown" }));
  const saved = await call("GET", `${D}/steps/tasks/changes`);
  const ch = { layout: saved.layout || "waves", comment: saved.comment || "" };
  const save = () => (saving = call("PUT", `${D}/steps/tasks/changes`, ch).catch(() => {}));
  const radio = (v, label) => h("label", {}, h("input", { type: "radio", name: "layout", value: v, ...(ch.layout === v ? { checked: "" } : {}), onchange: () => { ch.layout = v; save(); } }), ` ${label}  `);
  const comment = h("textarea", { id: "comments", placeholder: "Comments for the agents", onchange: () => { ch.comment = comment.value; save(); } });
  comment.value = ch.comment;
  box.append(h("div", {}, radio("waves", "Wave system"), radio("flat", "Flat list")), comment);
  if (state.steps.tasks.has_result) box.append(resultLink("tasks", "Task breakdown result"));
  return lock(box);
}
function resultLink(step, label) { return h("div", {}, h("a", { class: "result", "data-step": step, href: "#", text: label, onclick: async (e) => { e.preventDefault(); const r = await call("GET", `${D}/steps/${step}/result`); r.url ? (location.href = r.url) : toast("No result yet."); } })); }
function done() {
  return h("div", { class: "box stack" }, h("h2", { text: "Done" }), resultLink("map", "Design map result"), resultLink("tasks", "Task breakdown result"));
}

// ---------- the loop ----------
async function render() {
  const main = $("main"), cur = state.step;
  main.className = cur === "map" && goodMap ? "full" : "";
  if (cur === "map" && goodMap && $("map")) return; // never reload the map under the human's hands
  let view;
  if (cur === "map" && !goodMap) view = h("div", { id: "no-map", class: "box stack" }, h("h2", { text: "Design map" }), h("p", { class: "muted", text: "No map yet. Run Round starts the first round of the map: the code is analysed first, so it takes longer than the others." }));
  else if (cur === "map") view = h("iframe", { id: "map", src: `/map/?project=${enc(project)}&design=${enc(design)}` });
  else view = await { mode, zones, tasks, done }[cur]();
  main.replaceChildren(view);
}

async function hasGoodMap() {
  for (const i of [...state.steps.map.rounds].reverse()) if (!(await call("GET", `${D}/steps/map/rounds/${i}`)).failed) return true;
  return false;
}

async function refresh(force) {
  status = await call("GET", `${D}/status`);
  const sig = JSON.stringify([status.step, status.latest_round, status.state, status.faults]);
  if (force || sig !== seen) {
    seen = sig;
    state = await call("GET", `${D}/state`);
    goodMap = state.step !== "map" || await hasGoodMap();
    strip();
    await render();
  } else if (status.state === "running") {
    $("elapsed").textContent = elapsed(status);
    $("live").textContent = status.live_line || "";
  }
}

if (!design) first();
else refresh(true).then(function tick() { refresh(false).catch(() => {}).then(() => setTimeout(tick, 1000)); });
