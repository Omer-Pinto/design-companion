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
const patience = () => AbortSignal.timeout(10000); // a call that never answers would stop the page from following the round
async function call(method, path, body) {
  const url = `/api${path}${path.includes("?") ? "&" : "?"}project=${enc(project || "")}`;
  const r = await fetch(url, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined, signal: patience() }).catch((e) => {
    if (method !== "GET") toast(e.name === "TimeoutError" ? "The server did not answer. Nothing was changed: try again." : "The server cannot be reached. Nothing was changed: is it still running?"); // a save or a click must not fail unseen
    throw e;
  });
  const data = await r.json();
  if (!r.ok) { toast(data.error || r.statusText); throw new Error(data.error); }
  return data;
}
const D = `/designs/${enc(design || "")}`;
const TOAST_MS = 7000; // long enough to read two lines; the x closes it sooner
let toastTimer;
function toast(msg) {
  $("toast")?.remove(); clearTimeout(toastTimer);
  const t = document.body.appendChild(h("div", { id: "toast", role: "alert" }, h("span", { text: msg }), h("button", { class: "x", "aria-label": "Dismiss", text: "×", onclick: () => t.remove() })));
  toastTimer = setTimeout(() => { t.classList.add("gone"); setTimeout(() => t.remove(), 400); }, TOAST_MS);
}

let state, status, seen = "", logLines = [], shown = null; // shown: the session id the top bar was last drawn with
let look = null; // the passed step being looked at ("idea" too); null: the current step
let goodMap = true; // false only on the map step with no round that passed its checks
let saving = Promise.resolve();
// What he typed and has not saved yet (a comment before its blur, a new zone half written), kept across a redraw of the screen.
// It belongs to one round of one step, and is dropped when a round starts: by then everything was saved and sent.
let typed = {};
let nothingToSend = false; // the task breakdown: a good plan, no comment typed and the same layout chosen, so a round would only throw the plan away
const typedOn = (key) => (typed.key === key ? typed : (typed = { key }));
const DEFAULT_SETTINGS = { agent_runway: 3 }; // the map's default runway, used when no round exists yet
// While a round runs the server refuses edits, so the screen is read-only.
const elapsed = (s) => { const t = Math.max(0, Math.round((Date.now() - Date.parse(s.started_at)) / 1000)); return s.started_at ? `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}` : ""; };
// A failed round allows only Run Round, like a running one allows only Stop: the rest of the screen is read-only.
const lock = (box) => { if (status.state === "running" || status.state === "failed") box.querySelectorAll("input,textarea,button").forEach((e) => (e.disabled = true)); return box; };

// ---------- first screen ----------
const STEP_SAYS = { mode: "Choosing the running mode", zones: "Choosing the zones", map: "On the design map", tasks: "On the task breakdown", done: "Done" };
// The folders opened lately are kept by this browser only: the server remembers nothing (F13).
const stored = (k) => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
const store = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} };
const recent = () => [stored("dc-recent")].flat().filter((p) => typeof p === "string");
const remember = (path) => store("dc-recent", [path, ...recent().filter((p) => p !== path)].slice(0, 6));
const field = (label, input) => h("label", { class: "field" }, h("span", { class: "cap", text: label }), input);

async function first() {
  const folder = h("input", { id: "folder", value: project || "", placeholder: "/full/path/of/the/project", spellcheck: "false", autocomplete: "off", onkeydown: (e) => e.key === "Enter" && open(folder.value) });
  const out = h("div", { id: "found" }), lately = h("div", { id: "recent" });
  const page = h("div", { class: "first" },
    h("div", { class: "hero" }, h("img", { class: "logo", src: "logo.svg", alt: "" }), h("h1", { text: "Design Companion" }),
      h("p", { class: "tag", text: "Design a feature with a team of agents, round by round: from the idea to a task breakdown." })),
    h("div", { class: "panel" }, h("label", { class: "cap", for: "folder", text: "The project's folder, on the machine that runs this site" }), h("div", { class: "line" }, folder,
      h("button", { id: "pick", text: "Pick…", onclick: () => pick((path) => { folder.value = path; open(path); }) }),
      h("button", { id: "open", class: "go", text: "Open", onclick: () => open(folder.value) })), lately),
    out);
  const offer = () => { // coming back is one click
    const list = recent();
    lately.replaceChildren(...(list.length ? [h("span", { class: "cap", text: "Opened lately" }), ...list.map((p) =>
      h("button", { class: "recent", title: p, onclick: () => { folder.value = p; open(p); } }, h("b", { text: p.split("/").pop() || p }), h("span", { text: p })))] : []));
  };
  let turn = 0; // Enter twice, or Open and then a recent row: only the last one asked for is drawn
  const open = async (given) => {
    const path = given.trim().replace(/(.)\/+$/, "$1"), mine = ++turn;
    const say = (text) => { page.classList.remove("open"); offer(); out.replaceChildren(h("p", { class: "bad note", role: "alert", text })); };
    const ask = (url) => fetch(url).then((r) => r.json()).catch(() => null); // null: no answer, or one that is not JSON
    out.replaceChildren();
    if (!path) return say("Type the full path of the folder, or pick it.");
    const info = await ask(`/api/project?path=${enc(path)}`);
    if (mine !== turn) return;
    if (info?.exists === false) store("dc-recent", recent().filter((p) => p !== path)); // a folder that is gone is not offered again
    if (!info?.exists) return say(info ? "That folder does not exist." : "The server did not answer. Try again.");
    const list = await ask(`/api/designs?project=${enc(path)}`);
    if (mine !== turn) return;
    if (!list?.designs) return say(list?.error || "The server did not answer. Try again.");
    page.classList.add("open"); remember(path); lately.replaceChildren();
    history.replaceState(null, "", `?project=${enc(path)}`); // the address holds the project, so it can be kept as a bookmark
    const at = (d) => ORDER.indexOf(d.step);
    const name = h("input", { id: "name", placeholder: "A short name: Team invitations", maxlength: "80" }), feature = h("textarea", { id: "feature", placeholder: "What should it do? A few lines are enough: the agents read the code themselves." });
    const err = h("p", { id: "start-err", class: "bad", role: "alert" });
    out.append(
      h("section", { class: "panel" }, h("h2", { text: "Designs in this project" }),
        list.designs.length ? list.designs.map((d) => h("div", { class: "design-row" }, h("a", { class: "design", href: `?project=${enc(path)}&design=${enc(d.id)}` },
          h("b", { text: d.title }),
          h("span", { class: "dots", "aria-hidden": "true" }, ORDER.slice(0, -1).map((_, i) => h("i", { class: i < at(d) || d.step === "done" ? "past" : i === at(d) ? "now" : null }))),
          h("span", { class: "says" }, d.running ? h("span", { class: "live", text: "A round is running" }) : null, d.step === "done" ? "Done" : `Step ${at(d) + 1} of ${ORDER.length - 1}: ${STEP_SAYS[d.step]}`)),
          trash(d, path, () => open(path)))) // beside the link, not inside it: the trash must not open the design
          : h("p", { id: "no-designs", class: "muted", text: "No design here yet. Start the first one." })),
      h("section", { class: "panel stack" }, h("h2", { text: "Start a new design" }), field("Name", name), field("The feature, in a few lines", feature), err,
        h("button", { id: "start", class: "go", text: "Start", onclick: async () => {
          err.textContent = "";
          if (!name.value.trim()) { err.textContent = "Give the design a name."; return name.focus(); }
          const r = await fetch(`/api/designs?project=${enc(path)}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.value, feature: feature.value }) });
          const d = await r.json();
          if (!r.ok) return (err.textContent = d.error || "The design was not started. Try again.");
          location.href = `?project=${enc(path)}&design=${enc(d.id)}`;
        } })));
  };
  $("main").append(page);
  offer();
  if (project) open(project);
}

// The trash of a design row. It asks first, in a dialog like the picker's: Escape or a click beside it keeps.
const TRASH = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l.9 12.5h9.2L17.5 7M10 11v5M14 11v5"/></svg>';
// A question before something that drops work: `no` keeps, and so do Escape and a click beside it.
function question({ title, text, no, yes, danger }, done) {
  const dlg = document.body.appendChild(h("dialog", { id: "ask", "aria-labelledby": "ask-title", onclose: () => dlg.remove(), onclick: (e) => e.target === dlg && dlg.close() },
    h("div", {}, h("h2", { id: "ask-title", text: title }), h("p", { text }),
      h("footer", {}, h("button", { id: "ask-no", autofocus: "", text: no, onclick: () => dlg.close() }),
        h("button", { id: "ask-yes", class: danger ? "danger" : "go", text: yes, onclick: () => { dlg.close(); done(); } })))));
  dlg.showModal();
}
function trash(d, path, done) {
  const ask = () => question({ title: `Delete ${d.title}?`, text: "Its zones, map and task breakdown are removed from the project's folder. This cannot be undone.", no: "Keep", yes: "Delete", danger: true }, async () => {
    const said = await fetch(`/api/designs/${enc(d.id)}?project=${enc(path)}`, { method: "DELETE" }).then((r) => r.ok || r.json().then((j) => j.error, () => "The server failed.")).catch(() => "The server did not answer.");
    if (said !== true) toast(`${d.title} was not deleted. ${said}`);
    else try { ["", ":zones"].forEach((k) => localStorage.removeItem(`read:${path}:${d.id}${k}`)); } catch {} // a new design of this name has read nothing
    done(); // the list is drawn again either way: it says what is there now
  });
  const b = h("button", { class: "trash", "aria-label": `Delete ${d.title}`, title: d.running ? "A round is running on this design. Stop it first." : `Delete ${d.title}`, disabled: d.running ? "" : null, onclick: ask });
  b.innerHTML = TRASH;
  return b;
}

// The folder picker: a browser of the server's disk, folders only. Typing the path by hand still works.
function pick(done) {
  let cur = null, turn = 0;
  const path = h("code", { id: "pick-path" }), note = h("p", { id: "pick-note", class: "bad", role: "alert" }), list = h("div", { id: "pick-list" });
  const hidden = h("input", { type: "checkbox", id: "pick-hidden", onchange: () => draw() });
  const dlg = document.body.appendChild(h("dialog", { id: "picker", "aria-labelledby": "pick-title", onclose: () => dlg.remove(), onclick: (e) => e.target === dlg && dlg.close() },
    h("header", {}, h("h2", { id: "pick-title", text: "Pick the project's folder" }), h("button", { class: "x", "aria-label": "Close", text: "×", onclick: () => dlg.close() })),
    path, note, list,
    h("footer", {}, h("label", { class: "check" }, hidden, " Show hidden folders"), h("button", { id: "pick-cancel", text: "Cancel", onclick: () => dlg.close() }),
      h("button", { id: "choose", class: "go", autofocus: "", text: "Choose this folder", onclick: () => { if (cur) { dlg.close(); done(cur.path); } } }))));
  const draw = () => {
    const shown = cur.entries.filter((e) => hidden.checked || !e.name.startsWith("."));
    path.textContent = cur.path;
    list.replaceChildren(...[cur.parent != null ? h("button", { class: "up", text: ".. (up)", onclick: () => go(cur.parent) }) : null, ...shown.map((e) => h("button", { text: e.name, onclick: () => go(e.path) })),
      shown.length ? null : h("p", { class: "muted", text: "No folders here." })].filter(Boolean));
  };
  const go = async (to) => {
    const mine = ++turn; // two quick clicks: the answer of the first must not replace the second's
    note.textContent = "";
    if (!cur) list.replaceChildren(h("p", { class: "muted", text: "Reading the folder…" }));
    const [ok, j] = await fetch(`/api/browse?path=${enc(to)}`).then(async (r) => [r.ok, await r.json()]).catch(() => [false, {}]);
    if (mine !== turn) return;
    if (ok) { cur = j; store("dc-folder", j.path); return draw(); }
    if (!cur && to) return go(""); // the folder shown last time is gone: start from the home folder
    if (!cur) list.replaceChildren();
    note.textContent = `${to.split("/").pop() || "The folder"}: ${j.error || "The server did not answer."}`; // the dialog stays on the folder it showed
  };
  dlg.showModal();
  go(stored("dc-folder") || "");
}

// ---------- strip ----------
const copyBtn = (cmd) => h("button", { class: "copy", text: "Copy", onclick: async (e) => {
  let ok = await navigator.clipboard?.writeText(cmd).then(() => true, () => false);
  if (!ok) { // plain http from another machine has no navigator.clipboard
    const t = document.body.appendChild(h("textarea", { style: "position:fixed;opacity:0" }));
    t.value = cmd; t.select(); ok = document.execCommand("copy"); t.remove();
  }
  e.target.textContent = ok ? "Copied" : "Not copied";
  setTimeout(() => (e.target.textContent = "Copy"), 1500);
} });

// Back asks first, and asks which earlier step: the steps after the chosen one start again from nothing, their rounds dropped.
const label = (k) => (k === "idea" ? "Idea" : STEPS.find(([x]) => x === k)[1]);
// Looking at a passed step asks the server for nothing but reads.
function see(e) { const k = e.currentTarget.dataset.step; look = k === state.step ? null : k; leave(); strip(); render(); }
function askBack(e) {
  e.stopPropagation();
  closeBack();
  const at = ORDER.indexOf(state.step), can = ORDER.slice(1, at); // the working steps before this one; the nearest is the usual one
  let to = can.at(-1);
  // What the chosen step costs: every step after it starts again from nothing, and its rounds are dropped (the done step has no rounds of its own).
  const says = () => {
    const lost = ORDER.slice(ORDER.indexOf(to) + 1, at + 1).filter((k) => state.steps[k]?.rounds?.length);
    return lost.length ? `You lose: ${lost.map((k) => label(k)).join(", ")}.` : "";
  };
  const pick = (k) => { to = k; for (const b of $("back-to").children) b.setAttribute("aria-pressed", String(b.dataset.step === k)); $("back-says").textContent = says(); };
  $("strip").firstChild.after(h("div", { id: "back-box", class: "band" },
    h("span", { text: can.length > 1 ? "Go back to" : `Go back to ${label(to)}?` }),
    can.length > 1 ? h("span", { id: "back-to", role: "group", "aria-label": "The step to go back to" }, can.map((k) => h("button", { "data-step": k, "aria-pressed": String(k === to), text: label(k), onclick: () => pick(k) }))) : null,
    h("span", { id: "back-says", text: says() }),
    h("button", { id: "back-yes", text: "Go back", onclick: async () => { closeBack(); typed = {}; await act("POST", `${D}/steps/${to}/reopen`); } }), // the step starts again: what was typed on it must not come back
    h("button", { id: "back-no", text: "Stay", onclick: closeBack })));
}
const closeBack = () => $("back-box")?.remove();
window.addEventListener("blur", closeBack); // a click inside the map leaves this page: the question is withdrawn, like Sessions
document.addEventListener("click", (e) => { if (!e.target.closest?.("#back-box")) closeBack(); });

// What only opens and closes has one look: a toggle that says whether it is open. Each opens a panel that floats over the
// page, so the page under it keeps its size and its place. Changes may stay open while he works, so it sits where the map
// has nothing of its own: on the left, under the map's title and over its key. The log and Sessions drop from their toggles.
const open = { changes: false, log: false, sessions: false }; // kept across a redraw of the bar
const tog = (id, opens, isOpen, onclick, props, ...kids) => h("button", { id, class: "tog", "aria-expanded": String(!!isOpen), "aria-controls": opens, onclick, ...props }, ...kids);
const col = (id, ...kids) => h("section", { id, hidden: open[id] ? null : "" }, ...kids);
function show(k, on) {
  open[k] = on;
  $(`${k}-box`)?.setAttribute("aria-expanded", String(on));
  if ($(k)) { $(k).hidden = !on; $(k).classList.toggle("in", on); }
  const r = onScreen();
  if (k === "changes" && on && r?.latest) { markRead(r.step, r.round.round); $("changes-box")?.classList.remove("unread"); }
}
// Help lies over the page, under the bar: the page below is not touched, so the map keeps its place and a typed comment stays.
let helpOpen = false, stopping = false; // stopping: Stop was clicked and the round has not stopped yet
function help(on) {
  const box = $("help-box"), was = helpOpen;
  helpOpen = on;
  if (on && !box.firstChild) box.append(h("div", { class: "sheet", role: "dialog", "aria-label": "Help: the map, explained" },
    h("header", {}, h("span", { class: "cap", text: "Help" }), h("button", { id: "help-x", class: "x", "aria-label": "Close the help", title: "Close (Esc)", text: "×", onclick: () => help(false) })),
    h("iframe", { id: "help-page", src: "/help", title: "The map, explained", onload: (e) => e.target.contentDocument?.addEventListener("keydown", (k) => k.key === "Escape" && help(false)) }))); // Escape typed inside the help page never reaches this one
  box.hidden = !on;
  $("help")?.setAttribute("aria-expanded", String(on));
  if (on) $("help-x").focus(); else if (was) $("help")?.focus();
}
$("help-box").addEventListener("click", (e) => e.target === e.currentTarget && help(false)); // a click beside the sheet closes it
// Escape closes what is open, the newest kind first: the question, the help, then the panels.
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if ($("back-box")) return closeBack();
  if (helpOpen) return help(false);
  for (const k in open) if (open[k]) show(k, false);
});

// An action that moves the design forward (or stops it): a compact button, an icon and a short word; its full name is its label and its tooltip. Back is plain words.
const ICONS = { run: '<path d="M6.5 4.2v11.6a.7.7 0 0 0 1.1.6l8.7-5.8a.7.7 0 0 0 0-1.2L7.6 3.6a.7.7 0 0 0-1.1.6z" fill="currentColor"/>',
  accept: '<path d="M4 10.5 8.2 14.5 16 5.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>', stop: '<rect x="5" y="5" width="10" height="10" rx="2" fill="currentColor"/>' };
function actBtn(id, icon, name, word, props) {
  const b = h("button", { id, class: "act", "aria-label": name, title: name, ...props });
  b.innerHTML = `<svg viewBox="0 0 20 20" width="13" height="13" aria-hidden="true">${ICONS[icon]}</svg>`;
  b.append(h("span", { text: word }));
  return b;
}
function strip() {
  shown = status.session_id;
  const el = $("strip"), cur = state.step, i = ORDER.indexOf(cur), s = status.state;
  // A passed step is a button to look at it; the current one too, while another is looked at.
  const step = (k) => { const past = ORDER.indexOf(k) < i, on = past || (k === cur && (look || asked()));
    return h(on ? "button" : "span", { class: `step ${k === cur ? "now" : past ? "past" : ""}${k === look ? " look" : ""}`, "data-step": k, "aria-current": k === cur ? "step" : null, text: label(k),
      title: on ? (k === cur ? `Return to ${label(k)}` : `Look at ${label(k)}`) : null, onclick: on ? see : null }); };
  const busy = s === "running", blocked = busy || s === "failed", working = ["zones", "map", "tasks"].includes(cur);
  // The actions that move the design stand together. While a round runs Stop is the only one, and takes their place.
  const acts = h("div", { class: "acts", role: "group", "aria-label": "Move the design" });
  const again = cur === "map" && (s === "stopped" || s === "failed"); // the map page runs the round only after "Send changes"
  const word = cur === "tasks" && state.steps.tasks.rounds.length ? "Send back for fixes" : "Run Round";
  const press = word === "Run Round" ? "Run" : "Send back"; // the button's word, as a sentence names it
  if (!busy) stopping = false;
  if (busy) acts.append(actBtn("stop", "stop", "Stop the round", "Stop", { disabled: stopping ? "" : null, onclick: async (e) => { // a redraw while it still runs must not hand back a Stop that works
      e.currentTarget.disabled = stopping = true;
      await call("POST", `${D}/steps/${status.step}/stop`).catch(() => (stopping = false));
      await refresh(true).catch(() => {}); } }));
  else if (!look) {
    if (i > 1) acts.append(h("button", { id: "back", class: "act", text: "Back", title: i > 2 ? "Back: reopen an earlier step" : `Back: reopen ${label(ORDER[1])}`, disabled: blocked ? "" : null, onclick: askBack })); // words, no icon: it moves nothing forward
    if (cur === "zones" || cur === "tasks" || !goodMap || again) acts.append(actBtn("run", "run", word, press, { ...(cur === "tasks" && nothingToSend ? { disabled: "", title: "Write a comment first" } : {}), onclick: async (e) => { e.currentTarget.disabled = true; await saving; typed = {}; await act("POST", `${D}/steps/${cur}/run`); } })); // saved and now sent: a round that fails at once must not bring it back
    if (working && goodMap) acts.append(actBtn("accept", "accept", ...Array(2).fill({ zones: "Accept Zones", map: "Accept map", tasks: "Accept" }[cur]), { class: "act go", disabled: blocked ? "" : null, onclick: async (e) => { e.currentTarget.disabled = true; await saving; await act("POST", `${D}/steps/${cur}/accept`); } }));
  }
  // The list of changes of the round on the screen, a map round or a zones round; a round without a list has no toggle.
  const on = onScreen(), points = on?.round.report?.points || [], n = on?.round.round, lead = (on?.round.report?.summary || "").trim();
  if (points.length && open.changes && on.latest) markRead(on.step, n);
  const views = h("div", { class: "views", role: "group", "aria-label": "Open and close" },
    tog("log-box", "log", open.log, () => show("log", !open.log), { title: "The log: what happened, and when" }, h("span", { class: "cap", text: "Log" }), h("span", { id: "status" })),
    points.length ? tog("changes-box", "changes", open.changes, () => show("changes", !open.changes), { class: `tog${!on.latest || isRead(on.step, n) ? "" : " unread"}`, title: `Round ${n}: what changed`, text: "Changes" }) : null,
    cur !== "mode" ? glimpseBtn() : null, // no round can have run on the mode step
    tog("sessions-box", "sessions", open.sessions, () => show("sessions", !open.sessions), { title: "Each agent's session, and the command that opens it in a terminal", text: "Sessions" }),
    tog("help", "help-box", helpOpen, () => help(!helpOpen), { title: "The map, explained", text: "Help" }));
  const says = (busy && status.live_line) || "";
  const row = h("div", { class: "row" }, h("a", { id: "home", href: "/app/", title: "Home: the opening page" }, h("img", { class: "logo", src: "logo.svg", alt: "Design Companion" })), h("b", { text: state.title, title: state.title }),
    h("nav", { class: "steps", "aria-label": "Steps" }, ["idea", ...ORDER].map(step)), acts, h("span", { id: "live", class: "muted", text: says, title: says }), views);
  // A round that was brought back carries the list of the round it came from: the heading says so.
  const from = on?.round.restored_from?.round;
  const drawer = h("div", { id: "drawer" },
    points.length ? col("changes", h("button", { id: "changes-x", class: "x", "aria-label": "Close the list of changes", title: "Close (Esc)", text: "×", onclick: () => show("changes", false) }),
      h("h3", {}, from ? `Round ${n} is round ${from} brought back` : `Round ${n}: what changed`, h("span", { class: "cap", text: `${points.length} point${points.length > 1 ? "s" : ""}` })),
      from ? h("p", { id: "brought", text: `These were round ${from}'s changes.` }) : null,
      lead ? h("p", { class: "lead", text: lead }) : null, // the agent's own words on the round, before its points
      h("ul", {}, points.map((p) => h("li", {}, h("b", { text: p.text }), p.sub?.length ? h("ul", {}, p.sub.map((t) => h("li", { text: t }))) : null)))) : null,
    h("div", { class: "pops" }, col("log"),
      col("sessions", h("h4", { class: "cap", text: "Sessions" }), ["zones", "map", "tasks"].map((k) => { const v = state.steps[k];
        return h("div", {}, h("b", { text: `${label(k)}: ${{ not_started: "not started", open: "open", accepted: "accepted" }[v.status] || v.status}` }), // the command names the session, so the id is not written twice
          v.reattach_command ? [h("code", { class: "reattach", text: v.reattach_command }), copyBtn(v.reattach_command)] : v.session_id ? h("code", { text: v.session_id }) : h("span", { class: "muted", text: "No session yet." })); }))));
  el.dataset.state = s;
  const at = Object.keys(open).map((k) => [k, $(k)?.scrollTop]); // where he had scrolled each panel
  el.replaceChildren(row, drawer);
  // What must be seen without opening anything: a band under the row.
  if (s === "failed") el.append(failedBand(status.faults, look ? `Return to ${label(cur)} and press ${press}.` : `Press ${press} to try again.`));
  if (look) el.append(h("div", { id: "looking", class: "band" }, h("span", { text: `You are looking at ${label(look)}, a step you passed. To read only.` }),
    h("button", { id: "look-back", class: "go", "data-step": cur, text: `Return to ${label(cur)}`, onclick: see })));
  drawLog();
  for (const [k, top] of at) if (top && $(k)) $(k).scrollTop = top;
  el.hidden = false;
}

// A failed round: one plain sentence and what to do, then the check's own lines, seen without a click (A13). The lines are
// written for the agent, which gets them when the round runs again, so they are set quieter and their heading says whose
// they are. A broken limits file is the one problem that is his to fix: the sentence says so.
const LIMITS_LINE = /^the limits file /;
function failedBand(faults, next) {
  const his = faults.some((f) => LIMITS_LINE.test(f)), n = faults.length;
  const says = his ? "The limits file cannot be used, so the round was not checked. Fix the file first."
    : n ? `The agent left ${n} problem${n === 1 ? "" : "s"} in its answer.` : "The agent's answer could not be used.";
  return h("div", { id: "failed", class: "band", role: "status" }, h("b", { class: "bad", text: "The round failed" }),
    h("span", { id: "failed-says", text: says }), h("span", { id: "why-off", class: "muted", text: `${next} Nothing else works until then.` }),
    n ? h("div", { id: "fault-box" }, h("span", { class: "cap", text: his ? "What is wrong in the file" : "As the agent gets " + (n === 1 ? "it" : "them") }),
      h("ul", { id: "faults" }, faults.map((f) => h("li", { text: f })))) : null);
}

// The log: newest line first with its time. Its toggle says, in a few whole words, what the design is doing now.
const clock = (at) => (isNaN(Date.parse(at)) ? "" : new Date(at).toTimeString().slice(0, 8));
const STEP_WORDS = { zones: "Zones", map: "Map", tasks: "Task breakdown" };
// A line says its step when its own words do not. The task breakdown's lines do: only that step has a builder and a reviewer,
// and "Task breakdown: " before every one of them made the list hard to read.
const said = (l) => (!STEP_WORDS[l.step] || l.step === "tasks" || l.text.startsWith(STEP_WORDS[l.step]) ? l.text : `${STEP_WORDS[l.step]}: ${l.text}`);
function drawStatus() {
  const el = $("status"), s = status.state, mine = logLines.filter((l) => l.step === status.step), last = mine.at(-1);
  if (!el) return;
  // The round is named by the log, never counted here. A round that just started has no line yet: the newest one is the round before.
  const fresh = (l) => /round \d+ (started|run again)$/.test(l.text) && !(Date.parse(l.at) < Date.parse(status.started_at) - 1000);
  const n = mine.findLast(s === "running" ? fresh : (l) => /round \d+/.test(l.text))?.text.match(/round (\d+)/)[1];
  const text = s === "idle" ? (last ? `${said(last).replace(/^(Zones|Map|Task breakdown) round/, "Round")} ${clock(last.at).slice(0, 5)}` : state.step === "done" ? "Done" : "No round yet")
    : n ? `Round ${n} ${s}` : { running: "Running", failed: "The round failed", stopped: "Stopped" }[s];
  if (el.dataset.k !== text) { el.dataset.k = text; el.title = s === "stopped" ? `${text}. Press Run to continue.` : text; el.replaceChildren(text, ...(s === "running" ? [" ", h("span", { id: "elapsed" })] : [])); }
  if ($("elapsed")) $("elapsed").textContent = elapsed(status);
}
function drawLog() {
  drawStatus();
  const box = $("log"), newest = [...logLines].reverse();
  if (!box || box.dataset.k === JSON.stringify(logLines)) return; // the open box keeps its scroll while nothing is new
  box.dataset.k = JSON.stringify(logLines);
  box.replaceChildren(h("h4", { class: "cap", text: "Log" }), ...(newest.length ? newest.map((l) => h("div", {}, h("span", { class: "muted", text: `${clock(l.at)}  ` }), said(l))) : [h("span", { class: "muted", text: "Nothing yet." })]));
}

// ---------- what the round changed ----------
// The agent's list of the round on the screen, behind a toggle of the bar: the latest good map round, or the zones round
// shown on the zones screen. Unlike the log it stays open while he works, so he can read a point and go look.
let mapRound = null; // the latest good map round, or null
let zoneRounds = [], zAt = null; // the good zones rounds, oldest first; and the number of an older one he is looking at (null: the latest)
const zShown = () => zoneRounds.find((r) => r.round === zAt) || zoneRounds.at(-1);
// { step, round (its content), latest }: what Changes speaks of. Only the latest round can be unread.
function onScreen() {
  const k = look || state.step, z = zShown();
  return k === "map" ? mapRound && { step: "map", round: mapRound, latest: true } : k === "zones" && z ? { step: "zones", round: z, latest: z === zoneRounds.at(-1) } : null;
}
const readKey = (step) => `read:${project}:${design}${step === "map" ? "" : `:${step}`}`; // the last round whose list he opened, per step, kept by the browser
const readMark = (step, n) => `${state.steps[step].session_id}:${n}`; // with its session: a step that started again has a round 1 he has not read
const isRead = (step, n) => { try { return localStorage.getItem(readKey(step)) === readMark(step, n); } catch { return false; } };
const markRead = (step, n) => { try { localStorage.setItem(readKey(step), readMark(step, n)); } catch {} };
async function latestMap() {
  for (const i of [...state.steps.map.rounds].reverse()) { const r = await call("GET", `${D}/steps/map/rounds/${i}`); if (!r.failed) return r.content; }
  return null;
}
// Every good zones round, for the strip of the zones screen. A failed round is the worker's raw file: it has no zones to show.
async function goodZones() {
  const all = await Promise.all(state.steps.zones.rounds.map((i) => call("GET", `${D}/steps/zones/rounds/${i}`)));
  return all.filter((r) => !r.failed).map((r) => ({ ...r.content, round: r.round })); // the number the server knows it by
}

// The task breakdown's lines of one run: from the last "round N started" or "round N run again" (the reviewer's own "started" lines do not count).
// A finished run stops at its "arrived" line. `done` is true when it did arrive.
function runOf() {
  const t = logLines.filter((l) => l.step === "tasks"), i = t.map((l) => /round \d+ (started|run again)$/.test(l.text)).lastIndexOf(true);
  const run = i < 0 ? [] : t.slice(i), end = run.findIndex((l) => / arrived$| shown as failed$| failed$/.test(l.text));
  return { lines: end < 0 ? run : run.slice(0, end + 1), done: end >= 0 };
}
// One event a line. The screen already says "Task breakdown", so a line does not; an item that went back is set in under its count.
function runList(lines, live) {
  const row = (l, i) => h("div", { class: [live && i === lines.length - 1 ? "cur" : "", /^To fix: /.test(l.text) ? "item" : ""].join(" ").trim() || null, ...(live && i === lines.length - 1 ? { "aria-current": "true" } : {}) },
    h("span", { class: "muted", text: `${clock(l.at)}  ` }), l.text.replace(/^Task breakdown round/, "Round").replace(/^To fix: /, "to fix: "));
  return h("div", { class: "run-lines" }, lines.length ? lines.map(row) : h("span", { class: "muted", text: "Starting…" }));
}
// The "now" box fills from the polling, without drawing the rest of the screen again.
function drawNow() {
  const box = $("now-lines"), run = runOf();
  if (!box || box.dataset.k === JSON.stringify(run.lines)) return;
  box.dataset.k = JSON.stringify(run.lines);
  box.replaceChildren(runList(run.lines, true));
}

// ---------- the terminal ----------
// The session of the running round (or of the last one) as the server saw it, like a terminal to read.
// The panel is under the bar, outside it, so a redraw of the bar leaves its lines and its scroll alone.
const KEEP = 20000; // lines kept on the page: a long round must not freeze it
let glOpen = false, gl = { start: null, n: 0, blocks: [], lines: 0, cut: false }; // blocks: { kind, pre, lines, el, open }; lines: how many the page holds
try { glOpen = localStorage["dc-glimpse"] === "1"; } catch {}
function glimpseBtn() {
  return h("button", { id: "glimpse-btn", class: "tog", "aria-expanded": String(glOpen), "aria-controls": "glimpse", text: "Terminal", title: "What the agent says and does, line by line", onclick: (e) => {
    glOpen = !glOpen;
    try { localStorage["dc-glimpse"] = glOpen ? "1" : ""; } catch {}
    e.currentTarget.setAttribute("aria-expanded", String(glOpen));
    glimpse().catch(() => {});
  } });
}
// Gradual exposure: the lines arrive whole and stay whole in the file; the page groups them into blocks by the marks of
// runner.stream_lines and shows little of each until he clicks. The agent's own words are never folded.
let glAll = false; // "Unfold all"
try { glAll = localStorage["dc-glimpse-all"] === "1"; } catch {}
const GL_KIND = { ">": "tool", "::": "notice", "<<": "given", "|": "out", "!": "bad", "~": "think" }, GL_SHOWN = { out: 3, think: 3, bad: 15 };
const glParse = (l) => { const m = /^((?:Builder: |Reviewer: )?(?: {4})?)(?:(>|::|<<)|  ([|!~]))(?: |$)/.exec(l); return m ? { pre: m[1], kind: GL_KIND[m[2] || m[3]], rest: l.slice(m[0].length) } : { pre: "", kind: "text", rest: l }; };
const glCount = (n) => `${n} line${n === 1 ? "" : "s"}`;
const glAtEnd = (box) => box.scrollHeight - box.scrollTop - box.clientHeight < 30;
// The one line of a folded tool call, notice or given text: what it is, and quietly how much is folded.
function glSum(b) {
  const rest = b.lines.slice(0, 50).map((l) => glParse(l).rest), n = b.lines.length;
  if (b.kind === "given") {
    const skill = /^Base directory for this skill: .*\/([^/]+)\/?$/.exec(rest[0]);
    return [`${b.pre}<< ${skill ? `Skill text: ${skill[1]}` : `Text given to the agent: ${(rest.find((x) => x.trim()) || "").slice(0, 80)}`}`, `  ${glCount(n)}`];
  }
  const field = (keys) => { for (const k of keys) { const f = rest.find((x) => x.startsWith(`  ${k}: `)); if (f) return f.slice(k.length + 4); } };
  const id = b.kind === "tool" ? field(["command", "file_path", "pattern", "skill", "description", "path", "url", "query"]) ?? (rest[1] || "").trim() : rest[0] === "session started" ? field(["model"]) : "";
  const hidden = n - 1 - (id ? 1 : 0);
  return [`${b.pre}${b.kind === "tool" ? ">" : "::"} ${rest[0]}${id ? `: ${id}` : ""}`, hidden > 0 ? `  + ${glCount(hidden)}` : null];
}
// Folded content gets no DOM: a block is one or two text nodes until it is unfolded.
function glDraw(b) {
  const open = b.open ?? glAll, n = b.lines.length, shown = GL_SHOWN[b.kind];
  const raw = (from, to) => h("div", { text: b.lines.slice(from, to).join("\n") });
  const hd = (text, more, sum) => h("button", { type: "button", class: `hd${sum ? " sum" : ""}`, "aria-expanded": String(open), title: open ? "Click to fold" : "Click to unfold", onclick: (e) => {
    const box = $("glimpse"), y = e.currentTarget.getBoundingClientRect().top;
    b.open = !open;
    glDraw(b);
    const now = b.el.querySelector(".hd"); // the row he clicked stays under his hand, and keeps the keyboard
    box.scrollTop += now.getBoundingClientRect().top - y;
    now.focus({ preventScroll: true });
  } }, h("span", { text }), more ? h("span", { class: "more", text: more }) : null);
  b.el.className = `blk ${b.kind}`;
  b.el.replaceChildren(...(b.kind === "text" || n === 1 || (shown && n <= shown + 1) || b.headless ? [raw(0)] // nothing worth folding, or its first line is gone: no one line can name it
    : open ? [hd(b.lines[0]), raw(1)]
    : shown ? [raw(0, shown), hd("", `${b.pre}    … ${glCount(n - shown).replace(" ", " more ")}`)]
    : [hd(...glSum(b), true)])); // one line, cut with three dots when the command is long: a click shows it whole
}
function glTake(box, lines) {
  const dirty = new Set();
  for (const l of lines) {
    const p = glParse(l), last = gl.blocks.at(-1), head = (p.kind === "tool" || p.kind === "notice") && /^\S/.test(p.rest); // "> Bash", ":: session started": a new block
    if (last && last.kind === p.kind && !head && (p.kind === "text" || last.pre === p.pre)) { last.lines.push(l); dirty.add(last); }
    else { const b = { kind: p.kind, pre: p.pre, lines: [l], el: h("div"), headless: (p.kind === "tool" || p.kind === "notice") && !head }; gl.blocks.push(b); dirty.add(b); box.append(b.el); }
  }
  gl.lines += lines.length;
  while (gl.lines > KEEP) { // only the oldest leave the page; the head says so and where they all are
    const b = gl.blocks[0], cut = Math.min(gl.lines - KEEP, b.lines.length);
    b.lines.splice(0, cut);
    b.headless = b.kind !== "text" && !GL_SHOWN[b.kind];
    gl.lines -= cut;
    gl.cut = true;
    if (b.lines.length) dirty.add(b); else { b.el.remove(); gl.blocks.shift(); dirty.delete(b); }
  }
  dirty.forEach(glDraw);
}
function glHead(box) {
  if (!$("glimpse-head")) box.prepend(h("div", { id: "glimpse-head" }, h("span", { id: "glimpse-note" }), h("button", { id: "glimpse-all", onclick: () => {
    glAll = !glAll;
    try { localStorage["dc-glimpse-all"] = glAll ? "1" : ""; } catch {}
    // the block he is reading stays where it is; at the end, he stays at the end
    const follow = glAtEnd(box), top = gl.blocks.find((b) => b.el.offsetTop + b.el.offsetHeight > box.scrollTop), by = top ? top.el.offsetTop - box.scrollTop : 0;
    gl.blocks.forEach((b) => { delete b.open; glDraw(b); });
    box.scrollTop = follow ? box.scrollHeight : top ? top.el.offsetTop - by : 0;
    glHead(box);
  } })));
  $("glimpse-all").textContent = glAll ? "Fold all" : "Unfold all";
  $("glimpse-note").textContent = gl.cut ? `The first lines are not shown. The whole round is in ${project}/.design-companion/${design}/stream.log` : gl.blocks.length ? "" : "No round has run yet.";
}
async function glimpse() {
  const box = $("glimpse"), at = gl.n, was = box.hidden;
  box.hidden = !glOpen || state?.step === "mode"; // no round can have run on the mode step, and no button there would close it
  if (box.hidden) return;
  const r = await call("GET", `${D}/stream?after=${at}`);
  if (at !== gl.n || box.hidden) return; // another look answered first
  if (r.start !== gl.start) { // another round's lines: start over, from its first line
    gl.blocks.forEach((b) => b.el.remove());
    gl = { start: r.start, n: 0, blocks: [], lines: 0, cut: false };
    if (at) return glimpse();
  }
  const follow = was || glAtEnd(box); // he scrolled up to read: stay there; just shown: the newest line
  gl.n = r.offset;
  gl.cut ||= r.skipped || r.lines.length > KEEP;
  glTake(box, r.lines.slice(-KEEP));
  glHead(box);
  if (follow) box.scrollTop = box.scrollHeight;
}

// The log and Sessions stay shut unless clicked; any click elsewhere, leaving the page, or focus going to the map iframe closes them.
const closeSessions = (e) => ["log", "sessions"].forEach((k) => { if (open[k] && !(e && e.target instanceof Element && e.target.closest(`#${k}, #${k}-box`))) show(k, false); });
document.addEventListener("click", closeSessions);
window.addEventListener("blur", () => closeSessions());
document.addEventListener("mouseleave", () => closeSessions());

async function act(method, path, body) { await call(method, path, body).catch(() => {}); await refresh(true).catch(() => {}); } // call said why on a toast; the bar is drawn again either way

// ---------- screens ----------
const idea = () => h("div", { class: "box stack" }, h("h2", { text: "Idea" }), h("p", { style: "white-space:pre-wrap", text: state.feature }));
function mode() {
  if (look) return h("div", { class: "box stack" }, h("h2", { text: "Running mode" }), h("p", { text: state.mode === "basic" ? "Basic" : state.mode }));
  const card = (cls, title, who, says, button, tag) => h("div", { class: `panel choice ${cls}` }, h("h3", { text: title }), h("p", { class: "cap", text: who }), h("p", { text: says }), h("div", { class: "line" }, button, tag));
  return h("div", { class: "mode stack" }, h("h2", { text: "Who does the work?" }), h("p", { class: "idea", text: state.feature }),
    h("div", { class: "choices" },
      card("", "Basic", "Claude Code agents", "One agent per step. Each is a Claude Code session on this machine: you can open it and talk to it.",
        h("button", { id: "basic", class: "go", text: "Use Basic", onclick: () => act("PUT", `${D}/mode`, { mode: "basic" }) })),
      card("off", "Advanced", "Dragonpit quorums", "Several agents debate every round and check each other.",
        h("button", { id: "advanced", disabled: "", text: "Use Advanced" }), h("span", { class: "muted", text: "Not available yet" }))),
    h("p", { class: "muted", text: "You pick once, for the whole design." }));
}

// The zones screen and its map (an iframe of the map page) point at each other: the planet in view lights its row, where the
// whole description is, and a click on a row goes to its planet.
let zLit = null;
const lightRow = () => document.querySelectorAll("tr[data-zone]").forEach((tr) => tr.classList.toggle("lit", tr.dataset.zone === zLit));
window.addEventListener("message", (e) => {
  if (e.origin !== location.origin || e.data?.dc !== "zone" || e.source !== $("zmap")?.contentWindow) return;
  zLit = e.data.id;
  lightRow();
  document.querySelector("tr.lit")?.scrollIntoView({ block: "nearest" });
});
const toPlanet = (id) => $("zmap")?.contentWindow?.postMessage({ dc: "focus", id: id === zLit ? null : id }, location.origin); // the lit row again: back to all the zones
// An older round on the screen: reading only, so it asks the server for nothing.
function zSee(n) { zAt = n; strip(); render(); }
function askRestore() {
  const old = zShown().round, last = zoneRounds.at(-1).round, next = Math.max(...state.steps.zones.rounds) + 1;
  question({ title: `Bring round ${old} back?`, text: `Round ${old}'s zones become round ${next}, the new latest. Your unsent edits on round ${last} are dropped; round ${last} itself stays.`, no: `Stay on round ${last}`, yes: "Bring it back" },
    async () => { // refused (a round started meanwhile): call says why on a toast, and he stays on the older round he was reading
      const done = await call("POST", `${D}/steps/zones/rounds/${old}/restore`, { note: "" }).then(() => true, () => false);
      if (done) { zAt = null; typed = {}; }
      await refresh(true).catch(() => {});
    });
}

async function zones() {
  // The newest round may be a failed one (raw hand-in file): the table works on the newest good one, and saves changes on its number.
  const last = zoneRounds.at(-1), on = zShown(), n = last?.round || 0, old = on !== last; // old: an older round, as it arrived
  const ro = !!look || old, off = status.state === "running" || status.state === "failed";
  const round = { content: on || { zones: [] } };
  zLit = null;
  const box = h("div", { class: "zones" }), side = h("div", { class: "stack" });
  const head = h("header", { class: "zhead" }, h("h2", { text: "Zones" }),
    last ? h("nav", { id: "zrounds", "aria-label": "Rounds" }, h("span", { class: "cap", text: "Rounds" }), zoneRounds.map((r) =>
      h(r === on ? "span" : "button", { class: `stop${r === on ? " view" : ""}`, "data-round": r.round, "aria-current": r === on ? "true" : null, "aria-label": `Round ${r.round}, as it arrived${r === last ? ", the latest" : ""}`, // the round on the screen is not a button
        title: r === on ? null : r === last ? "Back to the latest round" : `Look at round ${r.round}, as it arrived`, onclick: r === on ? null : () => zSee(r === last ? null : r.round) }, h("b", { text: r.round }), r === last ? h("small", { text: "latest" }) : null))) : null,
    old ? h("div", { id: "zold", role: "status" }, h("span", { text: `Round ${on.round} as it arrived` }), h("span", { class: "muted", text: look ? "To read only." : `To read only. Run and Accept work on round ${n}, the latest.` }),
      h("button", { id: "zlatest", text: "Back to the latest", onclick: () => zSee(null) }),
      look ? null : h("button", { id: "zrestore", class: "go", text: "Bring it back", disabled: off ? "" : null, title: off ? (status.state === "failed" ? "The last round failed. Press Run first." : "Not while a round runs.") : `Make round ${on.round} the latest again`, onclick: askRestore })) : null);
  // A round with no list of changes (the first) says its few words here; a later one says them in Changes.
  const says = (on?.report?.summary || "").trim();
  if (says && !on.report.points?.length) side.append(h("p", { id: "zsays", class: "idea", text: says }));
  // No round yet: an empty table, so zones can still be added (sent as new_zones).
  const saved = ro ? {} : await call("GET", `${D}/steps/zones/changes`); // looked at: the zones as they arrived, without the controls
  // Built here, never copied from a blank answer: the checked Reply class needs every one of these.
  const mine = ro ? {} : typedOn(`zones:${n}`);
  const ch = { map_id: round.content.map_id || design, round: n || 0, sent_by: "human", settings: round.content.settings || DEFAULT_SETTINGS, comment: mine.comment ?? saved.comment ?? "", zones: saved.zones || [], new_zones: saved.new_zones || [], decisions: saved.decisions || [] };
  if (saved.restored_from) ch.restored_from = saved.restored_from;
  const save = () => (saving = call("PUT", `${D}/steps/zones/changes`, ch).catch(() => {}));
  const zc = (id) => { let z = ch.zones.find((x) => x.id === id); if (!z) ch.zones.push((z = { id })); return z; };
  const body = h("tbody"), none = h("p", { id: "no-zones", class: "muted", text: "No zones yet. Press Run and the agent proposes them. You can add your own first." });
  const draw = () => {
    body.replaceChildren();
    const row = (id, title, summary, isNew) => {
      const tr = h("tr", { "data-zone": id, class: isNew ? "new" : null, title: isNew ? "Yours, not sent yet. It shows on the map after the next round." : "Show it on the map",
          onclick: isNew ? null : (e) => e.target.closest("button, input") || toPlanet(id) }, h("td", { class: "t", text: title }), h("td", { class: "s", text: summary }),
        ro ? null : h("td", { class: "act" },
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
    none.hidden = !!body.children.length;
    lightRow();
  };
  const edit = (tr, id, title, summary, isNew) => {
    const t = h("input", { class: "et", value: title, "aria-label": "Name" }), s = h("input", { class: "es", value: summary, "aria-label": "Description" });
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
  if (mine.comment != null && mine.comment !== (saved.comment || "")) save(); // typed, then the screen was drawn again before its blur: no "change" will come for it
  const nt = h("input", { id: "new-title", placeholder: "Billing", value: mine.title, oninput: () => (mine.title = nt.value) }), ns = h("input", { id: "new-summary", placeholder: "Who pays, and how", value: mine.summary, oninput: () => (mine.summary = ns.value) });
  const add = h("button", { id: "add", class: "go", text: "Add", onclick: () => {
    if (!nt.value.trim()) return nt.focus();
    const base = nt.value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "zone"; // no Latin letters or digits: zone, zone-2, ...
    const taken = new Set([...round.content.zones, ...ch.new_zones].map((z) => z.id));
    let id = base;
    for (let k = 2; taken.has(id); k++) id = `${base}-${k}`;
    ch.new_zones.push({ id, title: nt.value.trim(), summary: ns.value });
    nt.value = ns.value = mine.title = mine.summary = ""; save(); draw(); nt.focus(); // the panel stays open: zones are often added a few at a time
  } });
  const addBox = h("div", { id: "add-box", class: "panel", hidden: mine.adding ? null : "", onkeydown: (e) => e.key === "Enter" && e.target.tagName === "INPUT" && add.click() }, h("h3", { text: "A new zone" }),
    h("div", { class: "line" }, field("Name", nt), field("What it covers", ns), add, h("button", { id: "add-close", text: "Close", onclick: () => { addBox.hidden = true; foot.hidden = mine.adding = false; addZone.focus(); } })));
  const addZone = h("button", { id: "add-zone", text: "+ Add zone", onclick: () => { addBox.hidden = false; foot.hidden = mine.adding = true; nt.focus(); } }), foot = h("div", { class: "foot", hidden: mine.adding ? "" : null }, addZone);
  const comment = h("textarea", { id: "comments", placeholder: "What is missing, what is wrong, what to split or join", oninput: () => (mine.comment = comment.value), onchange: () => { ch.comment = comment.value; save(); } });
  comment.value = ch.comment;
  draw();
  side.append(h("div", { class: "panel table" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", { text: "Name" }), h("th", { text: "Description" }), ro ? null : h("th"))), body), none, ro ? null : foot));
  if (!ro) side.append(addBox, h("div", { class: "panel" }, field("Comments for the agents", comment)));
  // The same zones on the map, to look at only: the round as it arrived. What is edited here shows there after the next round.
  box.append(side, h("div", { class: "panel zmap" }, on
    ? [h("iframe", { id: "zmap", title: "The zones on the map", src: `/map/?project=${enc(project)}&design=${enc(design)}&step=zones&round=${on.round}` }), h("p", { class: "under" }, h("span", { class: "cap", text: `Round ${on.round}, as it arrived` }), ro ? null : "Your edits show here after the next round.")]
    : h("div", { id: "zmap-none" }, h("i", { class: "orbits" }), h("h3", { text: "No zones yet" }), h("p", { class: "muted", text: "After the first round the zones show here, as planets." }))));
  if (!look) lock(box);
  box.prepend(head); // after the lock: the strip only reads, so it works while a round runs and after a failed one
  box.classList.toggle("old", old);
  return box;
}

// The task breakdown: a summary to read in ten seconds. One heading that carries the round, the plan in one quiet line, how
// far the map is covered in two or three numbers, the reviewer's verdict, and under it what he may open or send. Three text styles on the whole screen (style.css, ".tb").
async function tasks() {
  const title = h("h2", { text: "Task breakdown" }), box = h("div", { class: "box tb" }, title);
  // The newest good round is the plan plus the reviewer's verdict (`review`, which may be null or missing).
  let n = 0, round = null;
  for (const i of [...state.steps.tasks.rounds].reverse()) {
    const r = await call("GET", `${D}/steps/tasks/rounds/${i}`);
    if (!r.failed) { n = i; round = r.content; break; }
  }
  if (round) { title.append(h("span", { id: "v-round", text: ` · round ${n}` })); box.append(...planLine(round)); }
  if (status.state === "running" && !look) box.append(h("div", { id: "now" }, h("p", { class: "label", text: "What is happening now" }), h("div", { id: "now-lines" })));
  if (round) box.append(verdict(round, await mapFacts()));
  if (look) return box;
  const run = runOf();
  if (round && status.state !== "running" && run.done) box.append(h("details", { id: "how", class: "fold" }, h("summary", { text: "How this round went" }), runList(run.lines, false)));
  const saved = await call("GET", `${D}/steps/tasks/changes`);
  const mine = typedOn(`tasks:${n}`);
  const ch = { layout: saved.layout || "waves", comment: mine.comment ?? saved.comment ?? "" };
  const save = () => (saving = call("PUT", `${D}/steps/tasks/changes`, ch).catch(() => {}));
  if (mine.comment != null && mine.comment !== (saved.comment || "")) save();
  // With a good plan on the screen, Run asks for a change: it is off until a comment is typed or the other layout is chosen (owner, 2026-12-02).
  const gate = () => {
    nothingToSend = !!round && !["running", "stopped", "failed"].includes(status.state) && !comment.value.trim() && ch.layout === (round.mode || "waves");
    const b = $("run");
    if (b && state.step === "tasks") { b.disabled = nothingToSend; b.title = nothingToSend ? "Write a comment first" : b.getAttribute("aria-label"); }
  };
  const radio = (v, label) => h("label", {}, h("input", { type: "radio", name: "layout", value: v, ...(ch.layout === v ? { checked: "" } : {}), onchange: () => { ch.layout = v; save(); gate(); } }), ` ${label}`);
  const comment = h("textarea", { id: "comments", placeholder: "What to change in the plan: the order, a task to split, a task that is missing", oninput: () => { mine.comment = comment.value; gate(); }, onchange: () => { ch.comment = comment.value; save(); } });
  comment.value = ch.comment;
  gate();
  box.append(h("div", { id: "send" }, h("div", { id: "layout", role: "radiogroup", "aria-label": "The plan as" }, h("span", { class: "label", text: "The plan as" }), radio("waves", "Wave system"), radio("flat", "Flat list")),
    field("Comments for the agents", comment), state.steps.tasks.has_result ? resultLink("tasks", "Task breakdown result") : null));
  return lock(box);
}
// The map the plan was built from, as this screen needs it: each decision's title and zone (a decision is named by its title,
// as on the map; by its id only when the map does not have it), the decisions that count (not rejected), and what the map
// still leaves open: prototypes, forks without a choice, decisions he has not approved.
async function mapFacts() {
  for (const i of [...state.steps.map.rounds].reverse()) {
    const r = await call("GET", `${D}/steps/map/rounds/${i}`);
    if (r.failed) continue;
    const zone = Object.fromEntries((r.content.zones || []).map((z) => [z.id, z.title]));
    const ds = (r.content.decisions || []).filter((d) => d.status !== "rejected"), n = (is) => ds.filter(is).length;
    return { names: Object.fromEntries((r.content.decisions || []).map((d) => [d.id, { title: d.title || d.id, zone: zone[d.zone] || d.zone || "" }])), ids: ds.map((d) => d.id),
      holes: [[n((d) => d.kind === "prototype"), "open prototype", "open prototypes"], [n((d) => d.kind !== "prototype" && d.status === "fork"), "unsolved fork", "unsolved forks"],
        [n((d) => d.kind !== "prototype" && !["fork", "approved"].includes(d.status)), "decision you have not approved", "decisions you have not approved"]] };
  }
  return { names: {}, ids: [], holes: [] };
}
// Under the heading: the plan in one quiet line with the way to read it whole. `round` is the stored round: today's is the
// wave system's plan with its coverage; an earlier version's has `tasks`; it is shown as far as it goes, with no word about it.
function planLine(round) {
  const waves = round.plan?.waves || [], all = waves.flatMap((w) => (w.parts || []).flatMap((p) => p.tasks || []));
  const parts = waves.reduce((k, w) => k + (w.parts || []).length, 0), tests = all.filter((t) => t.test).length;
  const shape = round.mode === "flat" ? `Flat list: ${all.length} tasks` : `${waves.length} wave${waves.length === 1 ? "" : "s"}, ${parts} part${parts === 1 ? "" : "s"}, ${all.length} tasks`;
  return [
    h("p", { id: "v-plan" }, all.length ? h("span", { class: "fact", text: `${shape}${tests ? `, ${tests} of them tests` : ""}` }) : null,
      h("a", { id: "plan-link", href: `/result-pages/${enc(design)}/tasks.html?project=${enc(project)}&round=latest`, target: "_blank", text: "Read the whole plan" }))];
}
// How far the builder says each decision is covered, and why not: the round's `coverage`; for a round that has none, the same
// as the whole plan's page works it out from its tasks (store/results.py, `_upgrade`). null: the round does not say.
function coverageOf(round) {
  const whole = round.plan && typeof round.plan === "object";
  if (whole && Array.isArray(round.coverage)) return Object.fromEntries(round.coverage.map((c) => [c.decision, c]));
  if (!Array.isArray(round.tasks)) return null;
  const cov = Object.fromEntries((round.uncovered || []).map((u) => [u.decision, { extent: "none", why: u.why || "" }]));
  for (const t of round.tasks) if (!whole || t.place) for (const c of t.covers || []) cov[c.decision] = { ...cov[c.decision], extent: c.extent === "full" || cov[c.decision]?.extent === "full" ? "full" : "part" };
  return cov;
}
// The verdict: two or three numbers first (the share of the map's decisions covered in full, how many partially, how many not,
// and the reviewer's count of problems), one line of warning when the map itself has holes, then the reviewer's two sentences
// and a row for each thing that is not whole. Colour says state only. The counts are the whole plan's page's counts.
function verdict(round, map) {
  const v = round.review, names = map.names, cov = coverageOf(round);
  const WORD = { full: "in full", part: "partially", none: "not at all" }, FOUND = { full: "In full", part: "Partially", none: "Not covered" }, RANK = { none: 0, part: 1, full: 2 };
  const head = (text) => h("p", { class: "v-head", text });
  const table = (id, title, note, heads, rows) => rows.length ? h("section", {}, head(title), note ? h("p", { class: "label", text: note }) : null,
    h("table", { id, class: "v-table" }, h("tr", {}, heads.map((t) => h("th", { text: t }))), rows)) : null;
  const box = h("div", { id: "verdict" });
  // only what is not whole: found less than full, or less than the plan claims (an earlier version listed every decision)
  const open = (v?.decisions || []).filter((x) => x.found !== "full" || x.claimed !== x.found), faults = v?.plan_faults || [];
  const num = (k, n, label, st, sub) => h("div", { class: "num", "data-n": k, "data-state": st }, h("b", { text: n }), sub ? h("small", { text: sub }) : null, h("span", { class: "label", text: label }));
  const numbers = [];
  if (cov && map.ids.length) {
    const all = map.ids.length, n = (k) => map.ids.filter((id) => (cov[id]?.extent || "none") === k).length, full = n("full");
    const less = open.some((x) => RANK[x.found] < RANK[x.claimed]), gap = (k) => (k ? "gap" : "zero");
    numbers.push(num("full", `${full === all ? 100 : Math.min(99, Math.round(full / all * 100))}%`, "covered in full", less ? "bad" : full === all ? "ok" : "gap", `${full} of ${all}`),
      num("part", n("part"), "partially covered", gap(n("part"))), num("none", n("none"), "not covered", gap(n("none"))));
  }
  if (faults.length) numbers.push(num("faults", faults.length, faults.length === 1 ? "problem in the plan" : "problems in the plan", "bad"));
  const holes = map.holes.filter(([n]) => n).map(([n, one, many]) => `${n} ${n === 1 ? one : many}`);
  const decRow = (x) => {
    const d = names[x.decision];
    const short = RANK[x.found] < RANK[x.claimed], more = RANK[x.found] > RANK[x.claimed]; // found more than claimed: said plainly, never in red
    return h("tr", { "data-decision": x.decision, "data-found": x.found, ...(short ? { "data-short": "" } : {}) },
      h("td", { class: "v-name" }, d ? d.title : x.decision, d?.zone ? h("small", { text: d.zone }) : null),
      h("td", { class: "v-found" }, h("span", { class: `found ${x.found}`, text: FOUND[x.found] || x.found }),
        short || more ? h("small", { class: `v-claim${short ? " short" : ""}`, text: short ? `The plan says ${WORD[x.claimed] || x.claimed}` : `More than the plan says (${WORD[x.claimed] || x.claimed})` }) : null),
      h("td", { text: x.note || cov?.[x.decision]?.why || "" })); // the reviewer's note; with none, the builder's own reason
  };
  box.append(...[
    numbers.length ? h("div", { id: "v-numbers" }, numbers) : null,
    holes.length ? h("p", { id: "v-warning", text: `The map still has ${holes.length > 1 ? `${holes.slice(0, -1).join(", ")} and ` : ""}${holes.at(-1)}. A plan built on them will most probably be built wrong.` }) : null,
    wavesChart(round, head),
    v ? h("section", { id: "v-summary" }, head("Reviewer's verdict"), h("p", { text: v.summary || "" }))
      : h("section", { id: "no-review" }, head("Reviewer's verdict"), h("p", { text: "The reviewer's verdict could not be used. Send the plan back to get one." })),
    table("v-decisions", "Decisions the plan does not fully cover", "Fully covered decisions are not listed.", ["Decision", "Covered", "What is missing"], open.map(decRow)),
    table("v-faults", "Problems in the plan", "", ["Where in the plan", "Problem", "Fix"], faults.map((f) => h("tr", {}, h("td", { class: "v-name", text: f.where }), h("td", { text: f.fault }), h("td", { text: f.fix }))))].filter(Boolean));
  return box;
}
// The waves picture: the wave system's own chart (the "Waves" panel of its app's plan screen), copied as it is: one row per
// wave, one bar per part, as long as its tasks are many and coloured by the agent type that builds it; a part of tests only is
// hatched green; the wave's total at the right, and its tests. Nothing added. The colours of the agent types are the chart's
// own; the type is the screen's. A bar opens the whole plan at its part. A flat list has no waves, and no chart.
const WAVE_COLORS = ["#5aa2e8", "#e8a33d", "#7fe07f", "#d98cf0", "#f0a08a", "#6fd6d0", "#c9c26a", "#9ecbff"];
function wavesChart(round, head) {
  const list = (x) => (Array.isArray(x) ? x : []), waves = round.mode === "flat" ? [] : list(round.plan?.waves);
  if (!waves.length) return null;
  const seen = {}, color = (t) => (seen[t] ??= WAVE_COLORS[Object.keys(seen).length % WAVE_COLORS.length]); // a type's colour: by the order the types first appear
  const total = (w) => list(w.parts).reduce((n, p) => n + list(p.tasks).length, 0), max = Math.max(...waves.map(total), 1);
  const rows = waves.map((w) => {
    const tot = total(w), tests = list(w.parts).reduce((n, p) => n + list(p.tasks).filter((t) => t.test).length, 0);
    const bars = list(w.parts).map((p) => {
      const n = list(p.tasks).length, onlyTests = list(p.tasks).every((t) => t.test);
      return h("a", { class: `seg${onlyTests ? " tt" : ""}`, "data-part": p.id, href: `#result=plan&part=${enc(p.id)}`, style: `flex:${n} 0 0;${onlyTests ? "" : `background:${color(p.type)}`}`,
        title: `${p.id} · ${p.type} · ${p.name} · ${n} tasks`, text: p.id });
    });
    return h("div", { class: "wrow", "data-wave": w.id }, h("div", { class: `id${w.heaviest ? " heavy" : ""}`, text: w.id }),
      h("div", {}, h("div", { class: "bar", style: `width:${Math.round(tot / max * 100)}%` }, bars), h("div", { class: "nm label" }, w.name, w.heaviest ? h("span", { class: "heavy", text: " ⚑ heaviest" }) : null)),
      h("div", { class: "t label" }, h("span", { class: "n", text: tot }), tests ? h("span", { class: "tests", text: ` + ${tests} test${tests === 1 ? "" : "s"}` }) : null));
  });
  const types = [...new Set(waves.flatMap((w) => list(w.parts).map((p) => p.type)))];
  return h("section", { id: "v-waves" }, head("Waves"), h("div", { class: "bars" }, rows),
    h("div", { class: "legend label" }, types.map((t) => h("span", { "data-type": t }, h("i", { style: `background:${color(t)}` }), t)), h("span", { class: "right" }, h("i", { class: "tt" }), "test-only part"), h("span", { class: "heavy", text: "⚑ heaviest" })));
}
// The whole plan, opened from a bar of the waves picture, stands at that part: its heading is found in the page as it is.
function atPart(doc) {
  const part = new URLSearchParams(location.hash.slice(1)).get("part");
  if (part && PLAN_PAGE[asked()] === "tasks") [...doc.querySelectorAll("#v-plan h3")].find((x) => x.textContent.startsWith(`Part ${part}:`))?.scrollIntoView();
}
// ---------- done, and the results ----------
// A result opens inside the site: the bar stays, the result's own page shows under it. The address says which one
// (#result=map, #result=tasks, #result=progress; #result=plan and #result=plan-progress: the plan as it stands, before Accept),
// so the browser's Back leaves it and a bookmark opens it. The plan has two pages, as in the wave system: the task breakdown and the progress.
const RESULTS = { map: "Design map result", tasks: "Task breakdown result", progress: "Progress", plan: "Task breakdown: the whole plan", "plan-progress": "Task breakdown: the plan's progress" };
const PLAN_PAGE = { tasks: "tasks", progress: "progress", plan: "tasks", "plan-progress": "progress" }; // which of the plan's two pages a result is
const early = (k) => k.startsWith("plan"); // before Accept: drawn from the latest round
function asked() {
  const k = new URLSearchParams(location.hash.slice(1)).get("result");
  if (!state || !Object.hasOwn(RESULTS, k || "")) return null;
  return (early(k) ? state.steps.tasks.rounds.length : state.steps[k === "map" ? "map" : "tasks"].has_result) ? k : null;
}
// Leaving a result goes back to where he came from: one step back when it was opened from the page, so the browser's Back
// does not open it again; a result opened by its address (a bookmark, a reload) has no such step, and only the address is cleaned.
let cameIn = false, swapped = false;
const leave = () => { if (!location.hash) return; if (cameIn) { cameIn = false; history.back(); } else history.replaceState(null, "", location.pathname + location.search); };
window.addEventListener("hashchange", () => { if (swapped) swapped = false; else cameIn = !!new URLSearchParams(location.hash.slice(1)).get("result"); if (state) { strip(); render(); } });
// A result the server could not give (it answers a line of JSON, not a page) is said in one plain line, never shown raw.
function resultShown(e) {
  const f = e.target; let doc = null, why = "";
  try { doc = f.contentDocument; } catch {}
  if (!doc || f.getAttribute("src") === "about:blank") return;
  if (doc.contentType === "text/html") return void (atPart(doc), follow(doc));
  try { why = String(JSON.parse((doc.querySelector("pre") || doc.body).textContent).error || ""); } catch {}
  if (!/ [a-z]/.test(why)) why = ""; // a bare code of the server ("Not Found") says nothing to him
  f.replaceWith(h("p", { id: "result-none", role: "alert" }, h("b", { text: "This page could not be shown." }), why ? h("span", { class: "muted", text: ` ${why}` }) : null));
}
// The plan's two pages lead to each other. Inside the site the other page opens here, in place of this one: the head above
// names it, its address is the site's, and leaving is still one step back.
function follow(doc) {
  const k = asked();
  if (!k || k === "map") return;
  doc.querySelectorAll("a[data-page]").forEach((a) => a.addEventListener("click", (e) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    const to = a.dataset.page === "progress" ? (early(k) ? "plan-progress" : "progress") : early(k) ? "plan" : "tasks";
    swapped = true;
    location.replace(`#result=${to}${a.dataset.view ? `&view=${enc(a.dataset.view)}` : ""}`);
  }));
}
// "Read the whole plan" on the task breakdown screen opens here too; with Ctrl or Cmd it still opens in a tab of its own.
document.addEventListener("click", (e) => { if (e.target.closest?.("#plan-link") && !(e.metaKey || e.ctrlKey || e.shiftKey || e.button)) { e.preventDefault(); location.hash = "result=plan"; } });
async function resultView(k) {
  const view = PLAN_PAGE[k] === "tasks" && new URLSearchParams(location.hash.slice(1)).get("view") === "coverage" ? "#coverage" : ""; // the coverage is a view of the task breakdown
  const at = early(k) ? new URLSearchParams(location.hash.slice(1)).get("part") || "" : ""; // opened from a bar of the waves picture
  const old = $("result-view"), key = `${k}${view}@${at}:${look || state.step}:${state.steps.tasks.rounds.length}`; // a new round of the plan is another page
  if (old?.dataset.k === key) return old; // the polling draws the screen again: the page he reads is not loaded again
  const url = (k === "map" || k === "tasks" ? (await call("GET", `${D}/steps/${k}/result`)).url
    : `/result-pages/${enc(design)}/${PLAN_PAGE[k]}.html?project=${enc(project)}${early(k) ? "&round=latest" : ""}`) + view;
  return h("div", { id: "result-view", "data-k": key },
    h("header", {}, h("button", { id: "result-back", text: early(k) ? "‹  Back to the summary" : `‹  Back to ${label(look || state.step)}`, onclick: () => { leave(); strip(); render(); } }), h("h2", { text: RESULTS[k] }),
      h("a", { id: "result-alone", href: url, target: "_blank", title: "The same page, alone in a tab", text: "Open in its own tab" })),
    h("iframe", { id: "result", src: url, title: RESULTS[k], onload: resultShown }));
}
function resultLink(step, label) { return h("div", {}, h("a", { class: "result", "data-step": step, href: `#result=${step}`, text: label })); }
// How many tasks and waves a plan holds, whatever shape it came in: the tasks as one list, or inside the waves (a wave's own
// tasks, or its parts' tasks: the wave system). null: this plan does not say, and no number is shown. A flat plan has no waves.
function planCounts(plan) {
  const list = (x) => (Array.isArray(x) ? x.filter((y) => y && typeof y === "object") : null);
  const waves = list(plan?.plan?.waves) || list(plan?.waves), own = list(plan?.tasks);
  const inWaves = waves && waves.map((w) => [list(w.tasks), ...(list(w.parts) || []).map((p) => list(p.tasks))].filter(Boolean)).flat(2);
  return { tasks: own?.length || (inWaves ? inWaves.length : own ? 0 : null), waves: waves?.length || null };
}
async function latestOf(step) {
  for (const i of [...state.steps[step].rounds].reverse()) { const r = await call("GET", `${D}/steps/${step}/rounds/${i}`); if (!r.failed) return r.content; }
  return null;
}
// The end of the process. Every number is counted from the accepted map and plan, every time is the log's own line: nothing is made up.
async function done() {
  const m = mapRound || {}, plan = (await latestOf("tasks")) || {}, many = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const arr = (x) => (Array.isArray(x) ? x : []), zs = arr(m.zones), ds = arr(m.decisions), ok = ds.filter((d) => d?.status === "approved").length;
  const { tasks: nt, waves: nw } = planCounts(plan);
  const when = (k) => { const at = Date.parse(logLines.findLast((l) => l.step === k && / accepted$/.test(l.text))?.at); return isNaN(at) ? null : new Date(at).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); };
  const count = (id, n, word, under) => h("div", { id }, h("b", { text: n }), h("span", { text: word }), under ? h("small", { text: under }) : null);
  const card = (k, name, says, file, there = state.steps[k === "map" ? "map" : "tasks"].has_result) => h(there ? "a" : "div", { class: `result ${k}`, "data-step": k, href: there ? `#result=${k}` : null },
    h("i", { class: "pic", "aria-hidden": "true" }), h("b", { text: name }), h("span", { class: "says", text: there ? says : "This page was not written. Go back and accept the step again." }), h("code", { text: file }),
    there ? h("span", { class: "open", text: "Open" }) : null);
  return h("div", { class: "done" },
    h("div", { class: "hero" }, h("img", { class: "logo", src: "logo.svg", alt: "" }), h("p", { class: "cap", text: "The design is done" }), h("h1", { id: "done-title", text: state.title }),
      h("p", { class: "tag", text: "Every step is accepted. Below: what the design holds, and its three results." })),
    h("div", { id: "counts" }, count("n-zones", zs.length, zs.length === 1 ? "zone" : "zones"),
      count("n-decisions", ds.length, ds.length === 1 ? "decision" : "decisions", ds.length ? (ok === ds.length ? "all approved" : `${ok} approved`) : null),
      nt == null ? null : count("n-tasks", nt, nt === 1 ? "task" : "tasks"), nw ? count("n-waves", nw, nw === 1 ? "wave" : "waves") : null),
    h("ol", { id: "accepted", "aria-label": "The steps, as they were accepted" }, [["zones", "Zones"], ["map", "Design map"], ["tasks", "Task breakdown"]].map(([k, name]) =>
      h("li", { "data-step": k }, h("b", { text: name }), h("span", { text: when(k) ? `accepted ${when(k)}` : "accepted" })))),
    h("div", { id: "results" },
      card("map", "Design map", `The map as you accepted it: ${many(zs.length, "zone")}, ${many(ds.length, "decision")}.`, "design-map.html"),
      card("tasks", "Task breakdown", nt == null ? "The plan to build it." : `The plan to build it: ${many(nt, "task")}${nw ? ` in ${many(nw, "wave")}` : ""}.`, "task-breakdown.html"),
      card("progress", "Progress", nw ? "How far the build is, wave by wave." : "How far the build is, task by task.", "progress.html")),
    h("p", { id: "kept", class: "muted" }, "All three are files in ", h("code", { text: `${project}/.design-companion/${design}/` }), " and open without this site too. The plan's own files are in ", h("code", { text: "plan/" }), " there."));
}

// ---------- the loop ----------
async function render() {
  const main = $("main"), cur = look || state.step, res = asked(), on = () => `${asked()}:${look || state.step}`, mine = on();
  // The map as loaded on this step stays, hidden under an earlier step's screen: it is never reloaded under the human's hands.
  const kept = () => ($("map")?.dataset.at === state.step ? $("map") : null);
  let view;
  if (res) view = await resultView(res);
  else if (cur === "map" && !goodMap) view = h("div", { id: "no-map", class: "box stack" }, h("h2", { text: "Design map" }), h("p", { class: "muted", text: "No map yet. Press Run for the first round. It takes longer than the others: the agent reads the code first." }));
  else if (cur === "map") view = kept() || h("iframe", { id: "map", "data-at": state.step, src: `/map/?project=${enc(project)}&design=${enc(design)}` });
  else view = await { idea, mode, zones, tasks, done }[cur]();
  if (mine !== on()) return; // he may have gone to another step, or into a result, while this one loaded
  const map = kept();
  main.className = res || (cur === "map" && goodMap) ? "full" : "";
  [...main.children].forEach((c) => c === map || c === view || c.remove());
  if (map) map.style.display = map === view ? "" : "none";
  if (!view.parentNode) main.append(view);
}

async function refresh(force) {
  status = await call("GET", `${D}/status`);
  if (status.state === "running") typed = {};
  logLines = await fetch(`/api${D}/log?project=${enc(project)}`).then((r) => (r.ok ? r.json() : { lines: logLines })).then((j) => j.lines).catch(() => logLines);
  drawLog();
  const sig = JSON.stringify([status.step, status.latest_round, status.state, status.faults]);
  if (force || sig !== seen) {
    const same = sig === seen && $("main").firstChild; // a click that changed nothing (it failed): only the bar is drawn again, the screen stays under his hands
    seen = sig;
    try {
      state = await call("GET", `${D}/state`);
      [mapRound, zoneRounds] = await Promise.all([latestMap(), goodZones()]);
      if (!zoneRounds.slice(0, -1).some((r) => r.round === zAt)) zAt = null; // the older round he looked at is gone (the step started again), or is the latest now
      goodMap = state.step !== "map" || !!mapRound;
      if (look && ORDER.indexOf(look) >= ORDER.indexOf(state.step)) look = null; // the step looked at is no longer a passed one
      strip();
      if (!look && !same) await render(); // the screen he is looking at stays as it is
    } catch (e) { seen = ""; throw e; } // a call failed: the next look draws it again, or the page would stay on "Running"
  } else if (status.state === "running") {
    if (status.session_id !== shown) { state = await call("GET", `${D}/state`); strip(); } // the session names itself a moment after the round starts; Sessions shows it from `state`
    $("live").textContent = $("live").title = status.live_line || "";
  }
  drawNow();
  glimpse().catch(() => {});
}

if (!design) first();
else {
  refresh(true).then(() => project && remember(project)).catch(() => {}).then(function tick() { refresh(false).catch(() => {}).then(() => setTimeout(tick, 1000)); });
  // a tab in the background has its timers slowed down: on coming back, look at once
  document.addEventListener("visibilitychange", () => document.hidden || refresh(false).catch(() => {}));
}
