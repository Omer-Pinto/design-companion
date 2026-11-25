// A larger sample for the mocks: one feature, 10 zones, 70 decisions, 6 rounds.
// Sets window.MAP_LARGE (round 6) and window.ROUNDS_LARGE (rounds 1 to 6) in exactly the shapes of MAP and ROUNDS.
// Proposed field, used here natively: depends_why: { "<prerequisite id>": "short reason" } on the dependent decision,
// given for every dependency that crosses zones.
(function () {
  const LAST = 6;
  const zones = [
    ["plan", "Pricing", "What we charge for, and how plans are shaped."],
    ["sec", "Security", "Card data, access and the audit trail."],
    ["meter", "Metering", "How usage is counted."],
    ["db", "Database", "What is stored for usage and bills."],
    ["pay", "Payments", "The payment provider and how money moves."],
    ["inv", "Invoicing", "How a month of usage becomes a bill."],
    ["api", "API", "The routes the site and customers call."],
    ["site", "Billing pages", "What a customer sees and does."],
    ["mail", "Notices", "Emails and alerts about money."],
    ["mig", "Rollout", "Moving today's customers over."],
  ];

  // id, kind (P pivotal / O ordinary), round it appeared, round it first shows approved (0: not yet),
  // title, statement, details, depends on ("id" or "id|why" when the link crosses zones), extra
  const X = [
    ["plan-unit", "P", 1, 2, "Bill per API call", "Customers pay for each API call above what their plan includes.", "API calls are what customers already watch on their dashboard, and they follow our own cost.", []],
    ["plan-period", "P", 1, 2, "Bill by calendar month", "Every customer is billed by calendar month, in UTC.", "One closing day for everyone keeps support and accounting simple.", []],
    ["plan-tiers", "P", 1, 2, "Three plans", "There are three plans: Free, Team and Scale. Each includes a monthly number of calls.", "Three is enough to tell small from large customers without a price table nobody reads.", ["plan-unit"]],
    ["plan-overage", "O", 2, 3, "Overage per 1,000 calls", "Calls above the included number cost a fixed price per 1,000, lower on Scale.", "A flat price per 1,000 is easy to check by hand.", ["plan-tiers"]],
    ["plan-free-cap", "O", 2, 3, "Free plan stops at its limit", "The Free plan has a hard limit: calls above it are refused, not billed.", "Nobody on a free plan should ever get a bill.", ["plan-tiers"]],
    ["plan-proration", "O", 3, 4, "Prorate by day", "A plan change in mid-month is prorated by day.", "By day is exact enough and easy to explain on a bill.", ["plan-tiers", "plan-period"],
      { options: [{ id: "day", text: "Prorate by day." }, { id: "none", text: "No proration: the new plan starts next month." }], recommended: "day", wasFork: true }],

    ["sec-no-cards", "P", 1, 2, "No card data on our side", "Card numbers never reach our servers; the payment provider's form collects them.", "This keeps us out of the heaviest card-security rules.", []],
    ["sec-roles", "P", 1, 2, "Billing admin role", "Only a workspace's billing admins can see bills or change the plan.", "Bills show spending and addresses; not every member should see them.", []],
    ["sec-pii", "O", 3, 4, "Bills kept 7 years", "Bills and their tax details are kept 7 years; raw usage events 13 months.", "7 years is the longest tax rule we fall under. 13 months allows a year-on-year comparison.", []],
    ["sec-audit", "O", 2, 3, "Audit every money change", "Every plan change, refund and credit is written to an audit log with who and when.", "Money disputes are settled by showing who did what.", ["sec-roles"]],
    ["sec-webhook-sign", "O", 2, 3, "Signed, fresh provider messages", "Messages from the payment provider are accepted only with a valid signature that is less than 5 minutes old.", "Otherwise anyone could tell us a bill was paid. The age limit stops an old, copied message from being played again.", ["sec-no-cards"],
      { turn: 5, turnNote: "An age limit was added: a signed message older than 5 minutes is refused. Found while designing refunds.",
        turnPrev: { statement: "Messages from the payment provider are accepted only with a valid signature.", title: "Signed provider messages" } }],
    ["sec-key-scope", "O", 5, 6, "Usage keys are write-only", "The key a customer's server uses to report usage cannot read bills.", "That key sits in many servers; a leak must not expose money data.", ["sec-roles"]],
    ["sec-step-up", "O", 5, 6, "Password again for money changes", "Changing the plan or the card asks for the password again.", "A session left open on a shared computer must not change what a team pays.", ["sec-roles"]],

    ["meter-event", "P", 1, 2, "One event per call", "Each API call writes one usage event: workspace, time and call type.", "The smallest fact we can count; everything else is a sum of these.", ["plan-unit|The event records exactly the thing we charge for."]],
    ["meter-idem", "P", 2, 3, "Each event has a unique key", "Every event carries a unique key; the same key twice counts once.", "Networks repeat messages. Counting twice means charging twice.", ["meter-event"]],
    ["meter-pipeline", "P", 2, 3, "Events go through a queue", "Events are written to a queue first and counted from there, so an API call never waits for billing.", "Billing being slow must never slow the product.", ["meter-event"]],
    ["meter-hourly", "O", 3, 4, "Hourly totals", "Events are summed per workspace per hour; bills read the totals, not the events.", "A month of raw events is too slow to add up on demand.", ["meter-pipeline", "meter-idem"]],
    ["meter-limit", "O", 4, 5, "Live counter", "A live counter per workspace is at most one minute behind.", "The hourly totals are too slow to stop a free workspace at its limit.", ["meter-pipeline", "plan-free-cap|The live counter enforces the Free plan's hard limit."]],
    ["meter-late", "O", 4, 0, "Late events: 72 hours", "Events that arrive late are accepted for 72 hours after the call.", "Customer servers that were offline send their events when they come back.", ["meter-hourly", "plan-period|Late events decide which month a call belongs to."],
      { change: "changed", note: "The window went from 48 to 72 hours. This moves the day a bill is finished and charged.", reply: "You wrote that 48 hours loses the events of a weekend outage. 72 hours covers a full weekend.",
        prev: { statement: "Events that arrive late are accepted for 48 hours after the call.", title: "Late events: 48 hours" } }],
    ["meter-replay", "O", 6, 0, "Recount from raw events", "Hourly totals can be rebuilt from raw events for any past day.", "When late events arrive, the affected hours are simply counted again.", ["meter-hourly"],
      { note: "New, because a longer late window means totals are corrected more often." }],

    ["db-usage-table", "P", 1, 2, "Usage totals table", "Hourly usage totals live in their own table: one row per workspace, hour and call type.", "Small rows, written once per hour, read by bills and by the usage page.", ["plan-unit|The table stores the unit we bill."]],
    ["db-sub-table", "P", 1, 2, "One subscription row", "Each workspace has one subscription row: plan, start date and the provider's customer id.", "One row answers \"what does this workspace pay for\" without a join.", ["plan-tiers|The row says which of the three plans applies."]],
    ["db-money", "O", 2, 3, "Money in whole cents", "Amounts are stored as whole cents with a currency code, never as fractions.", "Fractions drift; cents add up.", []],
    ["db-audit-table", "O", 3, 4, "Audit log is append-only", "The audit log table accepts inserts only.", "A log that can be edited proves nothing.", ["sec-audit|This is where the audit entries live."]],
    ["db-invoice-table", "P", 2, 3, "Bills are stored, never recomputed", "A finished bill is stored with all its lines and is never changed afterwards.", "A bill is a legal document. Prices change; old bills must not.", ["db-sub-table"]],
    ["db-raw-events", "O", 3, 4, "Raw events in cheap storage", "Raw usage events are kept 13 months in cheap storage, then deleted.", "They are needed only for disputes and recounts.", ["db-usage-table", "sec-pii|The retention rule sets the 13 months."]],
    ["db-plan-history", "O", 4, 5, "Plan changes keep their dates", "Every plan change is stored with its start and end time.", "Without the dates a mid-month change cannot be billed correctly.", ["db-sub-table", "plan-proration|Proration by day needs the exact dates of each plan."]],

    ["pay-provider", "P", 1, 2, "One payment provider", "All charges go through one payment provider; we hold no balances ourselves.", "One integration to keep correct. Holding balances would make us a money business.", ["sec-no-cards|The provider is what keeps card numbers off our servers."]],
    ["pay-method", "O", 2, 3, "Cards only at first", "The first version accepts cards only; bank transfer waits.", "Cards cover almost all Team customers. Scale contracts are handled by hand for now.", ["pay-provider"]],
    ["pay-charge", "P", 2, 3, "One charge per month", "The card is charged once per month, for the month just ended.", "Paying after use is what usage pricing means.", ["pay-provider", "plan-period|One charge per calendar month."]],
    ["pay-webhooks", "O", 3, 4, "Provider events update us", "Payment results arrive as provider events, and each is handled exactly once.", "The provider is the source of truth for whether money moved.", ["pay-provider", "sec-webhook-sign|Only signed provider events are trusted."],
      { dip: 5, dipNote: "The sentence did not change. The signature rule it needs in Security changed: messages now also have an age limit, so a late provider event is refused and must be asked for again." }],
    ["pay-retry", "O", 3, 4, "Three retries over 10 days", "A failed charge is retried 3 times over 10 days.", "Most failures are expired cards; ten days gives time to fix one.", ["pay-charge"]],
    ["pay-refund", "O", 5, 6, "Refunds by staff only", "Refunds are made by support staff, to the same card.", "No self-service refunds in the first version.", ["pay-charge", "sec-audit|Each refund must leave an audit entry."]],
    ["pay-suspend", "O", 5, 6, "Unpaid: read-only", "When all retries fail, the workspace becomes read-only until it pays.", "Read-only keeps data reachable while stopping new cost.", ["pay-retry"]],

    ["inv-monthly", "P", 1, 3, "One bill per month", "Each workspace gets one bill per calendar month: plan fee plus overage.", "One document a finance person can file.", ["db-invoice-table|A finished bill is stored here."]],
    ["inv-lines", "P", 2, 3, "Lines from hourly totals", "Overage lines are computed from the hourly totals, one line per call type.", "A customer can check each line against the usage page.", ["inv-monthly", "meter-hourly|Bills read the hourly totals, not raw events."]],
    ["inv-number", "O", 3, 4, "Bill numbers never repeat", "Bills are numbered in one unbroken sequence.", "Tax offices ask for exactly this.", ["inv-monthly"]],
    ["inv-close", "P", 3, 4, "Bill waits for late events", "A month's bill is finished once the late-event window has passed.", "Finishing earlier would leave late calls unbilled or force a correction.", ["inv-lines", "meter-late|The bill waits for late events to stop."],
      { status: "back_for_approval", change: "back_for_approval", note: "The sentence did not change. The window above it did, from 48 to 72 hours, so bills are now finished on the 4th instead of the 3rd. We believe the decision still holds." }],
    ["inv-tax", "P", 4, 5, "Tax from a tax service", "Sales tax and VAT are worked out by an outside tax service from the customer's address.", "Tax rules change monthly in some places; we do not want to follow them ourselves.", ["inv-lines", "db-money|Tax is rounded to whole cents."]],
    ["inv-rounding", "O", 5, 0, "Where do fractions go?", "Where do fractions of a cent go?", "Overage per 1,000 calls rarely comes out in whole cents.", ["inv-lines", "db-money|Whole cents force a rounding rule."],
      { status: "fork", options: [{ id: "line", text: "Round each line." }, { id: "total", text: "Round the total only; lines show fractions." }, { id: "carry", text: "Carry fractions to the next month." }], recommended: "total" }],
    ["inv-credit-note", "O", 5, 6, "Fix a bill with a credit note", "A wrong bill is never edited: a credit note cancels it and a new bill follows.", "The paper trail stays whole.", ["inv-number", "db-invoice-table|Stored bills cannot be changed, so a fix is a new record."]],
    ["inv-charge", "O", 3, 4, "Charge when the bill is finished", "A finished bill is charged the same day.", "No gap between bill and charge means no second reminder.", ["inv-close", "pay-charge|Finishing a bill triggers the monthly charge."],
      { status: "back_for_approval", change: "back_for_approval", note: "The sentence did not change. Because bills are finished a day later, the charge also moves from the 3rd to the 4th." }],

    ["api-usage-post", "P", 1, 2, "Report-usage route", "POST /usage accepts up to 1,000 events per request.", "Batches keep customer servers from calling us once per call.", ["meter-event|The route takes events in the metering shape.", "sec-key-scope|It accepts the write-only usage key."]],
    ["api-usage-get", "O", 2, 3, "Usage-so-far route", "GET /billing/usage returns this month's totals per call type.", "The usage page and customers' own dashboards both read it.", ["db-usage-table|It reads the hourly totals."]],
    ["api-sub", "P", 2, 3, "Plan-change route", "PUT /billing/subscription changes the plan; the change applies at once.", "Waiting for the next month would make upgrades useless in a crunch.", ["db-sub-table|It writes the subscription row.", "sec-roles|Only billing admins may call it."]],
    ["api-invoices", "O", 3, 4, "Bills route", "GET /billing/invoices lists bills, newest first, each with a PDF link.", "Finance tools pull bills from here.", ["db-invoice-table|It reads stored bills.", "sec-roles|Only billing admins may read bills."]],
    ["api-idem", "O", 3, 4, "Retries are safe", "A repeated POST /usage with the same keys answers 200 and counts nothing twice.", "A customer's retry loop must never cost them money.", ["api-usage-post", "meter-idem|The event key is what makes a retry harmless."]],
    ["api-errors", "O", 5, 6, "402 when unpaid", "A read-only workspace gets 402 on calls that would cost money.", "A clear code lets customer software show the right message.", ["api-sub", "pay-suspend|The unpaid state comes from failed payments."]],
    ["api-estimate", "O", 6, 0, "Cost-so-far route", "GET /billing/estimate returns the cost of this month so far, tax not included.", "Customers asked \"what will I pay\" far more often than \"what did I use\".", ["api-usage-get", "plan-overage|The estimate applies the overage price."],
      { note: "New. Three design partners asked for the cost, not only the call count." }],

    ["site-overview", "P", 2, 3, "Billing page", "Workspace settings gets a Billing page: plan, usage so far and the next bill date.", "One place for everything about money.", ["api-usage-get|The page shows this route's totals."]],
    ["site-plan-picker", "P", 2, 4, "Plan picker", "The plan picker shows the three plans side by side, with the price change before confirming.", "Nobody should be surprised by the next bill.", ["site-overview", "api-sub|Confirm calls the plan-change route."]],
    ["site-usage-chart", "O", 3, 4, "Daily usage chart", "A bar chart shows calls per day for the month, split by call type.", "Spikes are what people look for.", ["site-overview"]],
    ["site-invoices", "O", 3, 5, "Bills list", "A list of past bills, each opening as a PDF.", "The most asked-for thing in billing support.", ["site-overview", "api-invoices|The list comes from the bills route."]],
    ["site-card", "O", 5, 6, "Card form from the provider", "The card form is the payment provider's embedded form.", "We never touch the card number.", ["site-overview", "pay-provider|The provider's form keeps card numbers away from us."]],
    ["site-estimate", "O", 6, 0, "Cost so far: with tax?", "Does the Billing page show the cost so far with tax or without?", "Tax is known exactly only when the bill is finished; before that it is a guess.", ["site-overview", "api-estimate|The number comes from the estimate route."],
      { status: "fork", options: [{ id: "net", text: "Without tax, marked as an estimate." }, { id: "gross", text: "With estimated tax." }, { id: "both", text: "Both numbers." }], recommended: "net",
        note: "New, follows the cost-so-far route. We could not settle it at agent runway 3: it is what customers will quote back to support." }],
    ["site-budget", "O", 6, 0, "Spending alert", "A billing admin can set a monthly amount on the Billing page; reaching it sends an alert.", "The 80% alert is about calls. This one is about money.", ["site-overview", "api-estimate|The alert compares the estimate with the amount."],
      { note: "New, made possible by the cost-so-far route." }],
    ["site-unpaid", "O", 5, 0, "Unpaid banner", "A read-only workspace shows every admin a banner with a Pay now button.", "The person who can fix it must see it at once.", ["site-card", "inv-charge|The banner appears when a bill's charge has failed for good."],
      { change: "changed", note: "The banner is now shown to every admin, not only to billing admins.", reply: "You wrote that the billing admin may be on holiday while the whole team is stuck. Every admin now sees the banner.",
        prev: { statement: "A read-only workspace shows its billing admins a banner with a Pay now button.", title: "Unpaid banner" } }],

    ["mail-invoice", "P", 3, 4, "Bill by email", "Each finished bill is emailed to the billing admins with the PDF attached.", "Finance people live in email.", ["inv-close|The email goes out when the bill is finished."]],
    ["mail-failed", "O", 3, 4, "Failed-payment email", "A failed charge emails the billing admins at once, and again before the last retry.", "Most people fix a card the day they hear about it.", ["pay-retry|The emails follow the retry schedule."]],
    ["mail-threshold", "P", 4, 5, "Alerts at 80% and 100%", "Admins get an email when usage reaches 80% and 100% of the included calls.", "A warning before the overage starts builds trust.", ["meter-limit|The alerts read the live counter."]],
    ["mail-sender", "O", 4, 5, "From billing@", "Money emails come from one address, billing@, and replies reach support.", "One sender is easy to allow-list.", []],
    ["mail-receipt", "O", 5, 6, "Receipt after payment", "A paid bill sends a short receipt.", "Some finance teams need the proof of payment as its own email.", ["mail-invoice", "pay-webhooks|The provider's \"paid\" event triggers it."]],
    ["mail-suspend", "O", 5, 6, "Warning before read-only", "Three days before a workspace turns read-only, all admins are warned.", "Not only billing admins: everyone's work is about to stop.", ["mail-failed", "pay-suspend|The warning counts down to the read-only date."]],

    ["mig-shadow", "P", 4, 5, "One shadow month first", "For one month bills are computed but not charged, and compared with today's flat fees.", "We see every surprise before a customer does.", ["inv-lines|Shadow bills use the real line computation."]],
    ["mig-notice", "P", 4, 5, "30 days' notice", "Every paying customer is told 30 days before their first usage bill.", "Our terms promise 30 days for any price change.", ["mail-sender|The notice comes from the billing address."]],
    ["mig-cohorts", "O", 5, 6, "Move in three groups", "Customers move in three groups, smallest spenders first.", "A mistake then costs little and is found early.", ["mig-shadow"]],
    ["mig-grandfather", "P", 6, 0, "Old customers' price?", "What happens to customers on today's flat price?", "About 400 workspaces pay the old flat price. Some would pay more under usage pricing.", ["mig-notice", "plan-tiers|Old prices must map onto one of the three plans."],
      { status: "fork", options: [{ id: "keep", text: "They keep the flat price for 12 months." }, { id: "renewal", text: "They move at their next renewal." }, { id: "all", text: "Everyone moves on day one." }], recommended: "keep",
        note: "New. This is a promise to customers; we will not make it for you." }],
    ["mig-preview", "O", 6, 0, "Show the would-be bill", "During the shadow month the Billing page shows what the bill would have been.", "Customers can check our numbers before any money moves.", ["mig-shadow", "site-overview|The preview appears on the Billing page."],
      { note: "New, to make the shadow month useful to customers too." }],
    ["mig-flag", "O", 5, 6, "A flag per workspace", "Usage billing is switched on per workspace by a flag.", "Lets us move one customer, or move one back.", ["mig-cohorts"]],
    ["mig-rollback", "O", 5, 0, "Roll back within the first month", "A workspace can be moved back to its flat price until its first usage bill is charged.", "After the first charge, moving back needs refunds; before it, only a flag.", ["mig-flag", "inv-credit-note|Rolling back cancels the open bill by credit note."],
      { change: "changed", note: "The limit is now \"until the first charge\" instead of \"within 7 days\".", reply: "You asked why 7 days. There was no good reason; the real line is the first charge.",
        prev: { statement: "A workspace can be moved back to its flat price within 7 days.", title: "Roll back within 7 days" } }],
  ];

  // decisions that were proposed and later removed: [.., removed in round, why]
  const GONE = [
    ["plan-credits", "O", 3, "Prepaid call packs", "Customers can buy packs of prepaid calls that never expire.", "Asked for by two customers who dislike variable bills.", ["plan-unit"], 4, "You rejected it in round 3."],
    ["inv-daily-charge", "P", 5, "Charge every day", "The card is charged every day for the usage so far.", "Lowers the risk of unpaid usage.", ["inv-lines", "pay-charge|Daily charges replace the monthly one."], 6, "You rejected it in round 5."],
    ["mail-daily-receipt", "O", 5, "Daily receipt", "A short receipt is emailed after each daily charge.", "Follows from charging daily.", ["mail-receipt", "inv-daily-charge|Each daily charge needs its receipt."], 6, "Trimmed: it sat under the daily charge, which you rejected."],
  ];

  // a few of the human's past comments, by round. A comment lives one round: it travels with that round's reply.
  const PAST = {
    2: { "site-plan-picker": { mark: "needs_details", comment: "Does the picker show the price before I confirm?" } },
    3: { "plan-credits": { comment: "Packs that never expire are a debt on our books." }, "site-invoices": { mark: "needs_details", comment: "PDF only, or also CSV for finance tools?" } },
    4: { "meter-late": { comment: "48 hours loses the events of a weekend outage." } },
    5: { "inv-daily-charge": { comment: "Nobody accepts a card charge every day." }, "mig-rollback": { mark: "needs_details", comment: "Why 7 days?" },
         "site-unpaid": { comment: "The billing admin may be on holiday while the whole team is stuck." }, "pay-webhooks": { mark: "approve", comment: "Fine with the age limit." } },
  };
  const ZPAST = { 4: { mig: "I see nothing here about telling the sales team." } };
  const zoneOf = id => id.split("-")[0];
  const base = ([id, kind, born, ok, title, statement, details, deps, x = {}]) => {
    const depends_on = deps.map(s => s.split("|")[0]), depends_why = {};
    deps.forEach(s => { const [p, why] = s.split("|"); if (why) depends_why[p] = why; });
    return { id, zone: zoneOf(id), kind: kind === "P" ? "pivotal" : "ordinary", title, statement, details, depends_on, depends_why, born, ok, x };
  };
  const ALL = X.map(base).concat(GONE.map(r => ({ ...base([r[0], r[1], r[2], 0, r[3], r[4], r[5], r[6]]), until: r[7], why: r[8] })));

  round.peek = (d, n) => (d.x.turn === n ? "pending" : d.x.dip === n ? "back_for_approval" : d.ok && d.ok <= n ? (n === LAST && d.x.status ? d.x.status : "approved") : "open");
  function round(n) {
    const here = ALL.filter(d => d.born <= n && !(d.until <= n)), ids = new Set(here.map(d => d.id));
    const decisions = here.map(d => {
      const x = d.x, last = n === LAST, fork = x.status === "fork" || (x.wasFork && !(d.ok && d.ok <= n)), old = !last && x.prev ? x.prev : {};
      const dip = x.dip === n, turn = x.turn === n, past = PAST[n] || {};
      if (x.turn > n) Object.assign(old, x.turnPrev);
      const status = turn ? "pending" : dip ? "back_for_approval" : d.ok && d.ok <= n ? (last && x.status ? x.status : "approved") : fork ? "fork" : last && x.status ? x.status : "pending";
      const change = d.born === n ? "new" : turn ? "changed" : dip ? "back_for_approval" : last ? x.change || null : null;
      const depends_on = d.depends_on.filter(p => ids.has(p)), depends_why = {};
      depends_on.forEach(p => { if (d.depends_why[p]) depends_why[p] = d.depends_why[p]; });
      const out = { id: d.id, zone: d.zone, kind: d.kind, title: old.title || d.title, statement: old.statement || d.statement, details: d.details, depends_on, depends_why, status,
        options: fork ? x.options : [], recommended: fork ? x.recommended : null,
        from_agents: { change, change_note: turn ? x.turnNote : dip ? x.dipNote : last ? x.note || "" : "", reply: last ? x.reply || "" : "" }, from_human: { mark: null, choice: null, comment: "" } };
      // what the human answered in an old round: it went back with that round's reply, and is shown only when looking back
      if (!last) {
        const next = d.until === n + 1 ? null : round.peek(d, n + 1);
        if (d.until === n + 1 && /^You rejected/.test(d.why)) out.from_human.mark = "reject";
        else if (next === "approved" && status !== "approved") { if (fork) out.from_human.choice = x.recommended; else out.from_human.mark = "approve"; }
        if (past[d.id]) Object.assign(out.from_human, past[d.id]);
      }
      if (last && x.prev) out._prev = x.prev;
      if (turn) out._prev = x.turnPrev;
      return out;
    });
    const removed = ALL.filter(d => d.until === n).map(d => ({ id: d.id, statement: d.statement, why: d.why }));
    const pick = (z, c) => decisions.filter(d => d.zone === z && d.from_agents.change === c).map(d => d.id);
    return {
      map_id: "usage-billing", title: "Usage-based billing", phase: "design", round: n, sent_by: "agents", settings: { agent_runway: 3 }, restored_from: null,
      report: { summary: SUMMARY[n - 1], zones: zones.map(([id]) => {
        const added = pick(id, "new"), changed = pick(id, "changed"), back = pick(id, "back_for_approval"), rem = removed.filter(r => zoneOf(r.id) === id);
        const bits = [added.length && added.length + " new", changed.length && changed.length + " changed", back.length && back.length + " back for approval", rem.length && rem.length + " removed"].filter(Boolean);
        return { zone: id, summary: bits.length ? bits.join(", ") + "." : "No change.", added, changed, back_for_approval: back, removed: rem };
      }) },
      zones: zones.map(([id, title, summary]) => ({ id, title, summary, state: DONE[id] && n >= DONE[id][0] && !(n >= DONE[id][1]) ? "complete" : "in_process", from_human: { mark: null, comment: (ZPAST[n] || {})[id] || "" } })),
      decisions, removed,
    };
  }
  // a zone is done ("complete") when the agents say they have nothing to add and all of it is approved: [from round, until round)
  // Payments was done in round 4 and lost it in round 5; in round 6 all of it is approved again, but the agents have not called it done.
  const DONE = { plan: [4], sec: [6], db: [5], mail: [6], pay: [4, 5] };
  const SUMMARY = [
    "First sketch: the eleven decisions everything else hangs on.",
    "You approved the foundations. Fifteen decisions were added under them; the billing pages appear.",
    "The middle of the design is filled in. Prepaid call packs are proposed, and proration is a choice for you.",
    "You rejected prepaid packs. Most of round 3 is approved; notices and the rollout appear.",
    "Sixteen decisions were added, most about failed payments and the rollout. Charging every day is proposed. The signature rule in Security changed; a Payments decision that needs it is back for your approval, so Payments is no longer done.",
    "You rejected daily charging and asked for a longer late window and a banner for every admin. Both are applied. Two approved decisions are back for your approval because bills now finish a day later. Six decisions are new; two of them are choices for you. Security and Notices are done.",
  ];

  window.ROUNDS_LARGE = [1, 2, 3, 4, 5, 6].map(round);
  window.MAP_LARGE = window.ROUNDS_LARGE[LAST - 1];
})();
