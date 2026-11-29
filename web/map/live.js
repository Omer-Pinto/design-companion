// The data layer of the live map page: where the rounds and the human's changes come from, and where they go.
// Used only when the address names a design: /map/?project=<absolute folder>&design=<id>. Without `design`
// the page stays the demo on its sample files. The addresses are the ones of src/design_companion/server/contract.py.
window.LIVE = (() => {
  const q = new URLSearchParams(location.search), design = q.get("design"), project = q.get("project") || "";
  const STEP = "/steps/map";
  async function call(method, path, body) {
    const r = await fetch(`/api/designs/${encodeURIComponent(design)}${path}?project=${encodeURIComponent(project)}`,
      body === undefined ? { method } : { method, headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || `the server answered ${r.status}`);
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
  async function load() {
    const [state, status] = await Promise.all([call("GET", "/state"), call("GET", "/status")]);
    const got = await Promise.all(state.steps.map.rounds.map(n => call("GET", `${STEP}/rounds/${n}`)));
    const rounds = got.filter(r => !r.failed).map(r => r.content);   // a failed round has no map to draw
    const closed = state.steps.map.status === "accepted" || state.step !== "map" ? "the map was accepted" : null;
    return { rounds: prep(rounds), status, off: closed, changes: rounds.length ? await call("GET", `${STEP}/changes`) : null };
  }
  // saves go one after the other, so the last one made is the last one stored
  let chain = Promise.resolve();
  const save = body => (chain = chain.catch(() => {}).then(() => call("PUT", `${STEP}/changes`, body)));
  return { on: !!design, load, save, status: () => call("GET", "/status"), run: () => call("POST", `${STEP}/run`),
    restore: (n, note) => call("POST", `${STEP}/rounds/${n}/restore`, { note }), settled: () => chain.catch(() => {}) };
})();
