// Load after rounds.js.
// Proposed field: depends_why: { "<prerequisite id>": "short reason" } on the dependent decision.
// Here it is added to the small sample (every round) for each dependency that crosses zones.
// Also: a few answers the human gave in rounds 2 and 3, so that looking back shows them.
(function () {
  const WHY = {
    "db-token-hash": { "sec-token": "The stored hash is made from this token." },
    "db-expiry": { "sec-lifetime": "The lifetime sets the stored expiry time." },
    "api-create": { "db-invites-table": "The route writes its rows to this table." },
    "api-accept": { "sec-token": "The route checks the one-time token." },
    "api-resend": { "db-expiry": "Resend restarts the stored expiry time.", "mail-template": "Resend sends the same template again." },
    "site-invite-form": { "api-create": "The form calls this route." },
    "site-accept-page": { "api-accept": "The page sends the token to this route." },
    "site-expired": { "sec-lifetime": "The lifetime decides when a link is expired." },
    "site-auto-login": { "sec-magic-login": "Skipping sign-in only works with passwordless sign-in." },
  };
  const PAST = {
    2: { "mail-template": { mark: "approve" }, "db-token-hash": { mark: "approve" }, "api-create": { mark: "approve" }, "site-invite-form": { mark: "approve" } },
    3: { "sec-magic-login": { mark: "reject", comment: "A link in an email must not be enough to sign in." },
         "sec-lifetime": { comment: "7 days is too long for a link that lets someone into a team." },
         "api-accept": { mark: "needs_details", comment: "Why is the token in the address?" } },
  };
  window.ROUNDS.forEach(m => m.decisions.forEach(d => {
    d.depends_why = Object.fromEntries(Object.entries(WHY[d.id] || {}).filter(e => d.depends_on.includes(e[0])));
    const p = (PAST[m.round] || {})[d.id]; if (p && m !== window.MAP) Object.assign(d.from_human, p);
  }));
  window.MAP._removed.forEach(d => (d.depends_why = WHY[d.id] || {}));
})();
