// Sample history for the mocks. Load after data.js.
// window.ROUNDS[0..3] are the full maps of rounds 1 to 4, each as the agents sent it. ROUNDS[3] is window.MAP itself.
// In the real app these are the saved snapshot files, one per round.
// `_answers` (mock only): the reply this round was made from carried a comment on the whole design; the round's summary answers it.
(function () {
  const M = window.MAP, clone = o => JSON.parse(JSON.stringify(o));
  const fresh = (d, change, status) => Object.assign(clone(d), { status: status || d.status, from_agents: { change: change || null, change_note: "", reply: "" }, from_human: { mark: null, choice: null, comment: "" } });
  const keep = (ds, ids) => ds.filter(d => ids.has(d.id)).map(d => ({ ...d, depends_on: d.depends_on.filter(p => ids.has(p)) }));
  const round = (n, decisions, summary, removed = []) => ({ ...clone({ ...M, decisions: [], _removed: [] }), round: n, decisions, report: { summary, zones: [] }, removed });

  // round 3: round 4 without what is new, with the old wording, plus what was removed since
  const NEW3 = new Set(["mail-queue", "api-rate", "site-pending-list", "sec-magic-login", "site-auto-login"]);
  const r3 = M.decisions.filter(d => d.from_agents.change !== "new").map(d => fresh({ ...d, ...(d._prev || {}) }, NEW3.has(d.id) ? "new" : d.id === "db-token-hash" ? "changed" : null))
    .concat(M._removed.map(d => fresh(d, "new")));

  // round 2: fewer decisions, most still waiting
  const OK2 = new Set(["sec-token", "mail-provider", "db-invites-table"]);
  const ids2 = new Set(r3.filter(d => !NEW3.has(d.id)).map(d => d.id));
  const IN1 = new Set(["sec-token", "sec-lifetime", "mail-provider", "db-invites-table", "api-create", "api-accept", "site-invite-form", "site-accept-page"]);
  const r2 = keep(r3, ids2).map(d => fresh(d, IN1.has(d.id) ? null : "new", OK2.has(d.id) ? "approved" : "pending"));

  // round 1: the first sketch, only the big decisions, nothing approved yet
  const r1 = keep(r2, IN1).map(d => fresh(d, "new", "pending"));

  window.ROUNDS = [
    round(1, r1, "First sketch: the eight decisions everything else hangs on."),
    round(2, r2, "You approved three foundations. Five decisions were added under them."),
    { ...round(3, r3, "As you asked, the design stays small: most of it is approved, and only passwordless sign-in is proposed."), _answers: true },
    Object.assign(M, { removed: M.report.zones.flatMap(z => z.removed) }),
  ];
})();
