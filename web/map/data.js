// Sample map for the mocks, in the shape of docs/design-brief.md.
// Fields starting with "_" are mock-only: they let the page rebuild round 3 for the "Last round" switch.
// In the real app round 3 is simply the previous snapshot file.
const none = () => ({ change: null, change_note: "", reply: "" });
const human = () => ({ mark: null, choice: null, comment: "" });
const D = (id, zone, kind, status, statement, details, depends_on, extra = {}) => ({
  id, zone, kind, statement, details, depends_on, status,
  options: [], recommended: null, from_agents: none(), from_human: human(), ...extra,
});

window.MAP = {
  map_id: "team-invitations",
  title: "Team invitations by email",
  phase: "design",
  round: 4,
  sent_by: "agents",
  settings: { agent_runway: 3 },
  restored_from: null,

  report: {
    summary: "You rejected passwordless sign-in and asked for a shorter lifetime and a safer accept route. All three are applied. Two approved decisions are back for your approval because of the shorter lifetime and the new accept route. Five new decisions follow from the changes, one of them is a choice for you.",
    zones: [
      { zone: "sec", summary: "Lifetime is now 72 hours. Passwordless sign-in is gone.",
        added: [], changed: ["sec-lifetime"], back_for_approval: [],
        removed: [{ id: "sec-magic-login", statement: "Accepting an invitation signs the person in without a password.", why: "You rejected it in round 3." }] },
      { zone: "mail", summary: "No change.", added: [], changed: [], back_for_approval: [], removed: [] },
      { zone: "db", summary: "The expiry time now follows the 72 hour lifetime, so it needs your eye again. A cleanup job is new.",
        added: ["db-cleanup"], changed: [], back_for_approval: ["db-expiry"], removed: [] },
      { zone: "api", summary: "The accept route moved the token out of the address. Resend is new. How many addresses one request may carry is a choice for you.",
        added: ["api-resend", "api-bulk"], changed: ["api-accept"], back_for_approval: [], removed: [] },
      { zone: "site", summary: "The accept page follows the new accept route. A page for expired links is new. The skip-sign-in step was trimmed.",
        added: ["site-expired", "site-proto"], changed: [], back_for_approval: ["site-accept-page"],
        removed: [{ id: "site-auto-login", statement: "The accept page skips the sign-in step.", why: "Trimmed: it sat under passwordless sign-in, which you rejected." }] },
    ],
  },

  zones: [
    { id: "sec", title: "Security", summary: "Tokens, lifetime and limits.", state: "in_process", from_human: { mark: null, comment: "" } },
    { id: "mail", title: "Email", summary: "How the invitation reaches a person.", state: "complete", from_human: { mark: null, comment: "" } },
    { id: "db", title: "Database", summary: "What is stored for an invitation.", state: "in_process", from_human: { mark: null, comment: "" } },
    { id: "api", title: "API", summary: "The routes the site calls.", state: "in_process", from_human: { mark: null, comment: "" } },
    { id: "site", title: "Site", summary: "What the inviter and the invited person see.", state: "in_process", from_human: { mark: null, comment: "" } },
  ],

  decisions: [
    D("sec-token", "sec", "pivotal", "approved",
      "An invitation token is 32 random bytes and can be used once.",
      "Long enough that guessing is not possible. Used once means a forwarded email cannot add a second person.", []),
    D("sec-lifetime", "sec", "pivotal", "pending",
      "An invitation is valid for 72 hours.",
      "Short enough that an old email in a shared inbox is not a way into a team, long enough to cover a weekend.", [],
      { from_agents: { change: "changed", change_note: "The lifetime went from 7 days to 72 hours. This touches the stored expiry time and the page for expired links.", reply: "You wrote that 7 days is too long for a link that lets someone into a team. 72 hours covers a weekend; 24 hours would lose people invited on a Friday." },
        _prev: { statement: "An invitation is valid for 7 days.", status: "pending" } }),

    D("mail-provider", "mail", "pivotal", "approved",
      "Invitations are sent through the existing transactional email service.",
      "No new service, no new credentials, and delivery reports are already in place.", []),
    D("mail-template", "mail", "ordinary", "approved",
      "One template, showing the team's name and the inviter's name.",
      "People accept invitations from names they know. No per-team wording in the first version.", ["mail-provider"]),
    D("mail-queue", "mail", "ordinary", "approved",
      "Emails are sent from a queue, so creating an invitation never waits for the email service.",
      "If the email service is slow or down, the inviter still gets an answer at once and the email goes out when it can.", ["mail-provider"]),

    D("db-invites-table", "db", "pivotal", "approved",
      "Invitations live in their own table, one row per invitation.",
      "Not a column on the members table: an invitation exists before the person does.", []),
    D("db-token-hash", "db", "ordinary", "approved",
      "Only a hash of the token is stored, never the token.",
      "A leaked database copy must not hand out working invitations.", ["db-invites-table", "sec-token"]),
    D("db-expiry", "db", "ordinary", "back_for_approval",
      "Each row carries its expiry time, set when the invitation is created.",
      "Stored as a time, not worked out on read, so changing the lifetime later does not change invitations already sent.", ["db-invites-table", "sec-lifetime"],
      { from_agents: { change: "back_for_approval", change_note: "The sentence did not change. The lifetime above it did, from 7 days to 72 hours, so the stored value is different. We believe the decision still holds as written.", reply: "" },
        _prev: { status: "approved" } }),
    D("db-cleanup", "db", "ordinary", "pending",
      "A nightly job deletes invitations that expired more than 30 days ago.",
      "With a 72 hour lifetime, dead rows pile up faster. 30 days keeps enough to answer \"I never got it\" questions.", ["db-expiry"],
      { from_agents: { change: "new", change_note: "New, because the shorter lifetime makes expired rows common.", reply: "" } }),

    D("api-create", "api", "pivotal", "approved",
      "POST /teams/{id}/invitations creates the invitations.",
      "Only a team admin may call it. It answers as soon as the rows are written.", ["db-invites-table"]),
    D("api-accept", "api", "pivotal", "pending",
      "POST /invitations/accept takes the token in the body, not in the address.",
      "The link in the email opens a page of the site; the page then sends the token in the body. The token never appears in server logs or browser history of our API.", ["api-create", "sec-token"],
      { from_agents: { change: "changed", change_note: "The route changed from a GET with the token in the address to a POST with the token in the body.", reply: "You asked why the token was in the address. It should not have been: addresses are written to logs. It is now in the body." },
        _prev: { statement: "GET /invitations/{token} accepts the invitation.", status: "pending" } }),
    D("api-bulk", "api", "ordinary", "fork",
      "How many addresses may one request invite?",
      "The site's form takes one address per line, so the route must say what happens with many.", ["api-create"],
      { options: [
          { id: "one", text: "One address per request. The site sends many requests." },
          { id: "fifty", text: "Up to 50 addresses per request." },
          { id: "any", text: "No limit; a large request is processed in the background." },
        ],
        recommended: "fifty",
        from_agents: { change: "new", change_note: "New. We could not settle it at agent runway 3: it changes what the form may promise.", reply: "" } }),
    D("api-rate", "api", "ordinary", "approved",
      "A team may create at most 100 invitations per hour.",
      "Stops a taken-over admin account from using us to send spam.", ["api-create"]),
    D("api-resend", "api", "ordinary", "pending",
      "POST /invitations/{id}/resend sends the same invitation again and restarts its lifetime.",
      "With 72 hours, people will miss the window. Resend makes a new token and a new expiry time; the old link stops working.", ["api-create", "db-expiry", "mail-template"],
      { from_agents: { change: "new", change_note: "New, because a shorter lifetime needs an easy way to send again.", reply: "" } }),

    D("site-invite-form", "site", "pivotal", "approved",
      "Team settings gets an \"Invite members\" form: email addresses, one per line.",
      "No roles in the first version: everyone joins as a member.", ["api-create"]),
    D("site-accept-page", "site", "pivotal", "back_for_approval",
      "The link in the email opens an accept page; the person signs in or signs up there, then joins the team.",
      "The page holds the token while the person signs in or up, then calls the accept route.", ["api-accept"],
      { from_agents: { change: "back_for_approval", change_note: "The sentence did not change. The page now sends the token in the body of a POST instead of following a GET link. We believe the decision still holds.", reply: "" },
        _prev: { status: "approved" } }),
    D("site-pending-list", "site", "ordinary", "approved",
      "Team settings lists pending invitations, each with Cancel.",
      "The inviter sees who has not answered yet.", ["site-invite-form"]),
    D("site-expired", "site", "ordinary", "pending",
      "An expired link shows who sent the invitation and a button to ask them for a new one.",
      "A dead end here would lose the person. The button emails the inviter; it does not make a new invitation by itself.", ["site-accept-page", "sec-lifetime"],
      { from_agents: { change: "new", change_note: "New, because with 72 hours an expired link will be an everyday case.", reply: "" } }),
    D("site-proto", "site", "prototype", "pending",
      "Prototype the accept page on a phone: open the link from the email app, sign in or sign up, join the team.",
      "We cannot decide this on paper. Unknown: whether the token survives the jump from the email app's built-in browser to the sign-up flow, and whether sign-up fits on one small screen. The prototype should answer: does a person reach \"you joined\" on a phone without opening the email a second time?", ["site-accept-page"],
      { from_agents: { change: "new", change_note: "New. Most invitations are opened on a phone, and we could not settle the accept page without seeing it there.", reply: "" } }),
  ],

  _removed: [
    D("sec-magic-login", "sec", "pivotal", "pending",
      "Accepting an invitation signs the person in without a password.",
      "The token would count as proof of who the person is.", ["sec-token"]),
    D("site-auto-login", "site", "ordinary", "pending",
      "The accept page skips the sign-in step.",
      "Follows from passwordless sign-in.", ["site-accept-page", "sec-magic-login"]),
  ],
};

// short names, shown on the map; the full sentence is the statement
const TITLES = {
  "sec-token": "One-time token", "sec-lifetime": "Valid 72 hours",
  "mail-provider": "Existing mail service", "mail-template": "One template", "mail-queue": "Send from a queue",
  "db-invites-table": "Own table", "db-token-hash": "Store hash only", "db-expiry": "Expiry on the row", "db-cleanup": "Nightly cleanup",
  "api-create": "Create route", "api-accept": "Accept route", "api-bulk": "How many per call?", "api-rate": "100 per hour", "api-resend": "Resend route",
  "site-invite-form": "Invite form", "site-accept-page": "Accept page", "site-pending-list": "Pending list", "site-expired": "Expired-link page", "site-proto": "Accept page on a phone",
  "sec-magic-login": "Passwordless sign-in", "site-auto-login": "Skip sign-in",
};
[...MAP.decisions, ...MAP._removed].forEach(d => (d.title = TITLES[d.id]));
MAP.decisions.find(d => d.id === "sec-lifetime")._prev.title = "Valid 7 days";
