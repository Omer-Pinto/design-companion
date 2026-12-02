// The data layer of the live map page: where the rounds and the human's changes come from, and where they go.
// Used only when the address names a design: /map/?project=<absolute folder>&design=<id>. Without `design`
// the page stays the demo on its sample files. The addresses are the ones of src/design_companion/server/contract.py.
window.LIVE = (() => {
  const q = new URLSearchParams(location.search), design = q.get("design"), project = q.get("project") || "";
  const STEP = "/steps/map";
  // The frame's zones screen shows one zones round here (?step=zones&round=N): planets only, looked at, nothing marked or sent.
  const zones = q.get("step") === "zones" ? +q.get("round") : 0;
  if (zones) document.documentElement.classList.add("zones-only");
  // The saved result page carries the accepted map in <script id="map-json">: every call is answered from it, nothing is sent anywhere.
  const frozenEl = document.getElementById("map-json"), frozen = !!frozenEl;
  const answer = path => {
    const m = JSON.parse(frozenEl.textContent);
    if (path === "/state") return { step: "done", steps: { map: { status: "accepted", rounds: [m.round] } } };
    if (path === "/status") return { state: "idle", step: "done", latest_round: { map: m.round }, faults: [] };
    if (path.endsWith("/changes")) return { map_id: m.map_id, round: m.round, sent_by: "human", settings: {}, restored_from: null, zones: [], decisions: [] };
    return { failed: false, content: m };
  };
  async function call(method, path, body) {
    if (frozen) return answer(path);
    const r = await fetch(`/api/designs/${encodeURIComponent(design)}${path}?project=${encodeURIComponent(project)}`,
      body === undefined ? { method } : { method, headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || "The server failed.");
    return j;
  }
  // The server's rounds carry no mock-only fields. What the page leaned on is derived: `removed` from the report, and the
  // earlier wording of a decision from the round before.
  function prep(rounds) {
    rounds.forEach((m, i) => {
      m.removed = m.report.zones.flatMap(z => z.removed.map(x => ({ ...x, zone: z.zone })));
      const before = i ? Object.fromEntries(rounds[i - 1].decisions.map(d => [d.id, d])) : {};
      m.decisions.forEach(d => { const p = before[d.id]; if (d.from_agents.change === "changed" && p && p.statement !== d.statement) d._prev = { statement: p.statement }; });
    });
    return rounds;
  }
  // A round running or failed on a later step is not the map's: the accepted map only says it was accepted.
  const own = st => (st.step === "map" ? st : { ...st, state: "idle", faults: [] });
  async function load() {
    if (zones) return { rounds: prep([(await call("GET", `/steps/zones/rounds/${zones}`)).content]), status: { state: "idle", latest_round: {}, faults: [] }, off: "the zones are only shown here", changes: null };
    const [state, status] = await Promise.all([call("GET", "/state"), call("GET", "/status").then(own)]);
    const got = await Promise.all(state.steps.map.rounds.map(n => call("GET", `${STEP}/rounds/${n}`)));
    const rounds = got.filter(r => !r.failed).map(r => Object.assign(r.content, { _answers: !!r.answers_comment }));   // a failed round has no map to draw; `_answers`: the round answers a comment on the whole design
    const closed = state.steps.map.status === "accepted" || state.step !== "map" ? "the map was accepted" : null;
    return { rounds: prep(rounds), status, off: closed, changes: rounds.length ? await call("GET", `${STEP}/changes`) : null };
  }
  // saves go one after the other, so the last one made is the last one stored
  let chain = Promise.resolve();
  const save = body => (chain = chain.catch(() => {}).then(() => call("PUT", `${STEP}/changes`, body)));
  const never = () => Promise.reject(new Error("the zones are only shown here"));
  return { on: !!design || frozen, frozen: frozen || !!zones, load, save: zones ? never : save, status: () => call("GET", "/status").then(own), run: zones ? never : () => call("POST", `${STEP}/run`),
    restore: zones ? never : (n, note) => call("POST", `${STEP}/rounds/${n}/restore`, { note }), settled: () => chain.catch(() => {}) };
})();
