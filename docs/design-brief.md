# Dynamic Design Map: decisions

Last updated 2026-11-25. This is the one decision document of the project. Nothing here is built yet.

There are two things to keep in step, and each has its own job:

- **The mock is the truth for what is seen and clicked**: the look, what shows at each distance, how a control behaves. The owner judges by looking at the mock. Parts D and E below are a checklist of what the mock must show; each line will link to the mock opened in that state, so it is checked by looking, not by reading.
- **This document is the truth for what cannot be seen**: the process, the JSON, and the rules across rounds (parts A, B, C and the JSON).
- A difference between the two is a fault to fix on the day it is found, in whichever one is wrong.
- Where this document and `docs/original_idea/` differ, this document wins.
- Each decision is tagged: **ruled** (the owner said it), **proposed** (the agent's, waiting for the owner), **open** (not decided).
- A change of mind edits the line in place. This is not a log.

## What it is

A website that shows the design of a feature as a map, so that a human and a team of agents can design it together, round by round. The map always shows the full design as it stands now. Most of it is approved; the last part is in question. The human sees what is going on at a glance and can trim any part of the tree.

It is for a feature or a large feature. It is not a diagram of a whole application, not UML, not a ticket list, and not a log of the design talk.

**Why:** grilling works for small work. For large work the owner tried wayfinder and, after about 50 hours, could not tell what was done and what was not: many files, a hand-made drawing that drifted from them, every closed question opening new ones, no view of the whole.

## Words

- **Map**: the whole design of one feature, as one JSON file.
- **Zone**: one area of the design (database, API, site). The agents pick the zones.
- **Decision**: one exact sentence saying what was decided. It belongs to one zone. It has a short **title** and a full **statement**.
- **Pivotal / ordinary**: how wide a decision reaches. It does not say who decides.
- **Prototype**: a third kind of decision, next to pivotal and ordinary. It says: this cannot be decided on paper; something must be built and looked at first.
- **Fork**: a decision the agents hand to the human, with options and a recommendation.
- **Round**: a map as it arrived from the agents. It is numbered and frozen; it never holds the human's marks.
- **Current changes**: the human's scratchpad on the latest round: his marks and comments, live. It is not a round and has no number. When he sends it, what comes back is the next round.
- **Slackness**: 1 to 5. The higher, the more the agents decide alone and the fewer forks appear.
- **Done** (of a zone): the agents say they have nothing more to add to it, and every decision in it is approved.

## A. The process

| # | Decision | Tag |
|---|---|---|
| A1 | Each round the agents send the full map. Approved parts that did not change stay as they are. | ruled |
| A2 | The human replies on the page: marks and comments. The reply is a small file of its own, holding only what the human did. | ruled |
| A3 | The agents' map is the full state; the human's reply is changes only (the full map is too large to send back). Nobody merges them on the way: the agents read the round's map and the round's reply together. | ruled |
| A4 | The two sides never write the same thing. The agents write the map; the human writes only the reply. The page shows a rejected decision in red at once, but the map file itself is not changed by the human. | ruled |
| A5 | No history in the map. A rejected decision is removed in the next round. What depends on it is not removed automatically: it becomes a candidate for removal, the agents decide, and the human can tell them to keep it. | ruled |
| A6 | Every round's file is kept. The human can look at any round. The agents never read old rounds. | ruled |
| A7 | The human can bring an old round back: his current changes then start from that round, with one note saying why. | ruled |
| A8 | Two phases. `zones`: the agents propose zones and the human reviews them; no decisions yet. `design`: the work is on decisions. The mock shows only the `design` phase. | ruled |
| A9 | Breaking the approved map into tasks and waves is a separate, later step. It reads the map and never writes back to it. | ruled |
| A10 | Slackness is shown on the page and the human can change it every round; the change goes back with the reply. | ruled |
| A11 | More settings for the agents, next to slackness. Candidates are listed under "Still open". | open |
| A12 | The website, the JSON and the app are built first and do not depend on Dragonpit. Dragonpit quorums are the intended debate engine behind the agents' side. | ruled |
| A13 | What drives the app: a devflow-like skill, or a Dragonpit graph (a script node, or a new node kind). | open |
| A14 | The human's marks and comments are kept on his side, in current changes, while he works. Nothing reaches the agents until he sends them, as one clear, separate step that asks once. After sending, nothing can be marked until the next round arrives. | ruled |
| A15 | Where the sent reply is put and how the agents are told to read it (a simple folder or database). | open |

## B. The map

| # | Decision | Tag |
|---|---|---|
| B1 | Two levels: zones, and the decisions inside each zone. | ruled |
| B2 | One kind of link: a decision depends on other decisions (`depends_on`, stored on the dependent decision). | ruled |
| B3 | The page works the layout out from the links, in topological order. Nothing about drawing is stored. | ruled |
| B4 | A link may cross zones. It is stored decision to decision. Far away the page shows one link between the two zones; on a decision it shows which zone it leans on. | ruled |
| B5 | A link may carry a short reason: `depends_why: { "<id>": "reason" }` on the dependent decision. | proposed |
| B6 | Five statuses: `approved` green, `pending` white, `affected` light green, `fork` purple, `rejected` red. | ruled |
| B7 | White means new: the human never approved it. Light green means the human approved it before, something it depends on changed, and it comes back for a second look. | ruled |
| B8 | When a decision changes, the agents re-check only the decisions really linked to it, in any zone. Those that need a second look become light green. | ruled |
| B9 | Rejection crosses zones: everything that depends on a rejected decision, in any zone, becomes a candidate for removal. The page shows this at once ("may be removed"), before the reply is sent. | ruled |
| B10 | The human's marks on a decision: approve, needs details, reject; on a fork, choosing an option; on a candidate for removal, keep it. Clicking an active mark again clears it. | ruled |
| B11 | A free-text comment is always possible on a decision, with or without a mark. | ruled |
| B12 | A free-text comment is possible on a zone, for anything that is not about one decision. | ruled |
| B13 | Every comment lives for one round: it goes back with the changes and does not carry on. It is not shown when looking back: a round is only what the agents made, and the human's comments were changes on top of it, not part of it. | ruled |
| B14 | A zone is done when the agents say they have nothing to add and every decision in it is approved. All-approved alone is not done. | ruled |
| B15 | A comment on a done zone sends it back as open. A comment on one decision of a done zone does not reopen the zone; the agents decide. | ruled |
| B16 | A done zone stops being done when one of its decisions goes back for approval or is removed, also when the cause is in another zone. | ruled |
| B17 | Who may declare a zone done: the agents; the human can only reopen. | proposed |
| B20 | The human can rename a zone. The new name goes back in the reply and the agents apply it. Zone titles first come from the `zones` phase. | proposed |
| B21 | Keeping a candidate for removal also keeps what hangs only under it. | proposed |
| B22 | A third kind of decision: `prototype`. The agents add it when decisions are unknown or vague until something is built (a UI mock, a trial), or the human asks for one in a zone comment. The prototype itself is made outside the map, by another agent; the map only holds the node. | ruled |
| B23 | Nothing may depend on a prototype. When it ends, the agents replace the node with the decisions that came out of it, or with nothing. | ruled |
| B24 | The human's marks on a prototype: **worked**, **failed**, **don't prototype**, plus the regular comment. No approve and no needs details. Worked and failed say where the prototype is and what it showed; don't prototype is the ordinary reject, before any work, and says why. | ruled |
| B18 | Two zones can depend on each other through their decisions (A needs something of B, B needs something of A). Then the zones have no order. What the page and the agents do then. | open |
| B19 | Whether `affected` (status) and `back_for_approval` (change) are one thing said twice. | open |

## C. Progress

| # | Decision | Tag |
|---|---|---|
| C1 | Whether the design is converging is a main number of the page. | ruled |
| C2 | It is not measured by the share of open decisions: the map grows every round, so a later round has more open decisions and is still further along. | ruled |
| C3 | It should be measured in settled ground, round against round, in counts: **kept**, **lost**, **gained**, **new** (growth, never counted against the design). The mock does not show these four; it shows what a round came with: new, changed, back for approval, removed. | proposed |
| C4 | The verdict is one word, judged on a round as it arrived, with its shortest reason beside it as counts ("Reopened · 2 back for approval"). Words in the mock: First sketch, Converging, Growing, Holding, Reopened, Diverging. | proposed |
| C7 | The picture per round is kept simple: one bar per round, its height the number of decisions, its filled part the approved ones, and dots for zones done. In current changes a last bar, "current", is live. No stacked slices, no sentences. | ruled |
| C5 | Zones done, out of all zones, is part of progress. A done zone that stops being done is lost ground. | ruled |
| C6 | Whether a reworded approved decision counts as lost. | open |

## D. The page, whatever it looks like

| # | Decision | Tag |
|---|---|---|
| D1 | Gradual exposure: little at first, more as the human comes closer or clicks. Nothing is deleted; it is one step deeper. | ruled |
| D2 | No side panel full of text. Few marks, each with one meaning that is easy to remember. | ruled |
| D3 | A zone, by distance: far, its title and how many wait for the human; in focus, plus its one-line summary and counts per status; opened, its numbers, what waits (with a walk), the zones it needs and that need it, and the zone comment. In a frozen round the opened zone has no waiting list and no comment field. | proposed |
| D4 | A decision, by distance: far, colour and shape only; nearer, its title; near, its statement; clicked, the card. | proposed |
| D5 | The card: one line of zone, status and kind; the statement; Approve, Needs details, Reject; the comment field; three tabs, closed at first: Why (`details`), What changed (what changed, the agents' answer to the last comment, the earlier wording), Links. Its structure is settled. | ruled |
| D6 | Links in the card are two short columns of chips, Depends on and Needed by; a chip is status, zone and title, and clicking it goes there. Never a paragraph. | ruled |
| D7 | The feature as a whole has a place for its numbers: counts per status, zones done, bars per round; more when opened. The verdict shows in a frozen round only. | ruled |
| D8 | All rounds are on one strip; any can be opened, shown exactly as it arrived, and brought back (A7). Current changes is not on the strip: it sits beside it, marked with a pencil. | ruled |
| D9 | "New in round N": one switch. It opens the frozen round N; decisions that did not change lose their colour and go dark; the changed ones say new, changed, or back for approval; the human can step through them one by one; removed ones are listed on demand. | ruled |
| D10 | Undo steps back through the human's own marks and comments of the round. | ruled |
| D11 | A search line: it searches zones and decisions of the round on screen, shows a short clickable list, goes straight there when one result is left, and returns to the earlier view when the text is cleared. | ruled |
| D12 | A link between zones shows a short text and, when clicked, exactly which decision needs which and why. Links between zones can be switched off and on (key E). | ruled |
| D13 | Pivotal and ordinary must be told apart at any distance, by shape, not by size alone. | ruled |
| D14 | The page must stay readable with about 10 zones and 70 decisions. | ruled |
| D15 | Typing is finished with Enter: it saves the text and closes the box and the card or panel it belongs to. Shift+Enter is a new line; Esc leaves without saving. A card also has a Done button. Nothing needs a click outside to close. | ruled |
| D16 | Walking what waits: the decisions waiting for the human are visited one by one, a decision before those that depend on it. Finishing one moves to the next. A decision removed by a rejection drops out. | ruled |
| D17 | Key P shows the share of approved decisions inside each zone and for the whole feature. Off at first. | ruled |
| D18 | Two things are never blended. A frozen round shows "Round N came with" (new, changed, back for approval, removed), the verdict, and the walk through those changes; its links are stable because nothing in it moves. Current changes shows "Right now" (counts equal to the colours on the map), "Your marks so far", and "Round by round", with one link to what the round came with. Counts only; no prose sentences. | ruled |
| D19 | A decision that depends on a rejected one is shown as "may be removed", with a look of its own, different from the rejected decision itself. Its card says what it depends on and offers "Keep it". | ruled |
| D20 | A card in a frozen round has no marking buttons; it offers "Mark it in current changes", which opens the same decision in the scratchpad. | ruled |
| D21 | Marking never replaces a text on the map. A decision keeps its title whatever is done to it; words such as "rejected · 4 may go with it", "may be removed", "kept by you" are added as a small line beside it. | ruled |
| D22 | Count chips are links: a "came with" chip starts the walk for that kind; a "your marks" chip goes to the first decision with that mark. | ruled |
| D23 | Close on a planet, links that leave it end at the edge of the screen as small labels naming the other end; clicking one goes there. | ruled |

## E. The look

| # | Decision | Tag |
|---|---|---|
| E1 | The look is the solar system: `docs/mocks/mock-12-solar-system.html`. | ruled |
| E2 | The night plant was the second candidate and is set aside. It and the other earlier mocks are not kept in git. | ruled |
| E4 | Solar system: the sun is the feature, a planet is a zone, a moon is a decision. | ruled |
| E5 | A zone that needs nothing is on the first orbit; a zone sits one orbit beyond the furthest zone it needs. Orbits are numbered and readable; an orbit can be focused. | ruled |
| E6 | Around a planet, a decision sits one ring beyond the furthest decision of its zone that it depends on. Rings and dependency links must look different. | ruled |
| E7 | Planets revolve around the sun. Motion stops while the human points at something, has a card open, or searches. | ruled |
| E8 | A fork is a twin moon. | ruled |
| E10 | A prototype is a satellite, not a moon. It turns blue when it worked and red when it failed, with no words beside it; "don't prototype" makes it a black hole like any rejected decision. Blue and red are used on the satellite only. | ruled |
| E9 | A rejected decision is a black hole that pulls what it takes with it. A decision or zone with the human's comment sends out pulse rings. A done planet has a green glow. A pivotal decision is a ringed moon. A decision new this round has a comet tail, shown in the This-round view. | ruled |

## See it in the mock

Each link opens the lead mock on the screen that shows the line. An address never sets a mark; where a mark is needed, the row says what to press. Checked by looking, not by reading.

| Line | What to look at | Open |
|---|---|---|
| D3 | A zone from far away | [open](mocks/mock-12-solar-system.html#key=0) |
| D3 | A zone in focus | [open](mocks/mock-12-solar-system.html#focus=api&key=0) |
| D3 | A zone opened | [open](mocks/mock-12-solar-system.html#focus=api&core=1&key=0) |
| D4 | A decision: its title | [open](mocks/mock-12-solar-system.html#focus=api&key=0) |
| D4 | A decision: its sentence | [open](mocks/mock-12-solar-system.html#focus=api&hover=dec:api-accept&key=0) |
| D5 | The card | [open](mocks/mock-12-solar-system.html#sel=api-accept&key=0) |
| D5 | Card tab: Why | [open](mocks/mock-12-solar-system.html#sel=api-accept&tab=why&key=0) |
| D5 | Card tab: What changed | [open](mocks/mock-12-solar-system.html#sel=api-accept&tab=round&key=0) |
| D6 | Card tab: Links, as chips | [open](mocks/mock-12-solar-system.html#sel=api-accept&tab=links&key=0) |
| D7, D18 | The opened sun in current changes | [open](mocks/mock-12-solar-system.html#focus=sun&key=0) |
| C4, C7, D18 | The opened sun in frozen round 4: came with, verdict, bars | [open](mocks/mock-12-solar-system.html#round=4&focus=sun&key=0) |
| D8 | An old round, read-only | [open](mocks/mock-12-solar-system.html#round=2&key=0) |
| D9 | New in round 4 on | [open](mocks/mock-12-solar-system.html#tr=1&key=0) |
| D9 | One step of the walk through the changes | [open](mocks/mock-12-solar-system.html#walk=2&key=0) |
| D16 | Walking what waits in a zone | [open](mocks/mock-12-solar-system.html#focus=api&zwalk=2&key=0) |
| D10 | Undo: press Approve on the card, then Undo | [open](mocks/mock-12-solar-system.html#sel=api-accept&key=0) |
| D11 | Search with results | [open](mocks/mock-12-solar-system.html#q=route&key=0) |
| D12 | A link between zones, opened | [open](mocks/mock-12-solar-system.html#link=db%3Eapi&key=0) |
| D12 | Links between zones off (E) | [open](mocks/mock-12-solar-system.html#edges=0&key=0) |
| D13, E9 | Pivotal next to ordinary, with the key | [open](mocks/mock-12-solar-system.html#focus=db&key=1) |
| D14 | The large sample from far away | [open](mocks/mock-12-solar-system.html#data=large&key=0) |
| D17 | Share approved shown (P) | [open](mocks/mock-12-solar-system.html#pct=1&key=0) |
| E5 | An orbit in focus | [open](mocks/mock-12-solar-system.html#orbit=2&key=0) |
| E6 | Rings around a planet | [open](mocks/mock-12-solar-system.html#data=large&focus=inv&key=0) |
| E8 | A fork | [open](mocks/mock-12-solar-system.html#sel=api-bulk&key=0) |
| B9, E9 | A rejection reaching another zone: press Reject on the card | [open](mocks/mock-12-solar-system.html#sel=sec-lifetime&key=0) |
| B11, E9 | A decision carrying a comment: type one in the card | [open](mocks/mock-12-solar-system.html#sel=api-accept&key=0) |
| B22, E10 | A prototype (the satellite) next to moons, with the key | [open](mocks/mock-12-solar-system.html#focus=site&key=1) |
| B24, E10 | A prototype's card: press Worked, Failed or Don't prototype | [open](mocks/mock-12-solar-system.html#sel=site-proto&key=0) |
| B14, E9 | A done zone (Email) next to zones in process | [open](mocks/mock-12-solar-system.html#key=0) |

## The JSON

Two files per round: the map, written by the agents, and the reply, written by the page for the human.

### The map (agents)

```json
{
  "map_id": "feature-x",
  "title": "Feature X",
  "phase": "design",
  "round": 4,
  "sent_by": "agents",
  "settings": { "slackness": 3 },
  "restored_from": null,

  "report": {
    "summary": "The round in a few sentences.",
    "zones": [
      {
        "zone": "db",
        "summary": "What happened in this zone.",
        "added": ["db-index"],
        "changed": ["db-tables"],
        "back_for_approval": ["db-batch"],
        "removed": [
          { "id": "db-cache", "statement": "Cache runs in Redis.",
            "why": "Trimmed: it sat under a decision you rejected." }
        ]
      }
    ]
  },

  "zones": [
    {
      "id": "db", "title": "Database", "summary": "One line.",
      "state": "in_process"
    }
  ],

  "decisions": [
    {
      "id": "db-tables", "zone": "db", "kind": "pivotal",
      "title": "Separate tables",
      "statement": "Store graph runs and node runs in separate tables.",
      "details": "The full story: reasoning, what it rules out, examples.",
      "depends_on": ["db-choice", "api-run-shape"],
      "depends_why": { "api-run-shape": "The tables follow the shape the API returns." },
      "status": "approved",
      "options": [], "recommended": null,

      "from_agents": { "change": "changed", "change_note": "...", "reply": "..." }
    }
  ]
}
```

Rules for the map:

- It is the full state. Every decision is in it every round, approved ones included.
- `report` is written fresh each round and covers only the last round. In the `zones` phase it is the summary alone.
- `from_agents.change`: `new`, `changed`, `back_for_approval`, or null. `reply` is the agents' answer to the human's last comment on this decision.
- A zone's `state`: `in_process` or `complete` (done).
- `options` and `recommended` are filled only on a fork. An option is `{ "id": "fifty", "text": "Up to 50 addresses per request." }`; `recommended` is an option id.
- `kind`: `pivotal`, `ordinary` or `prototype`. No decision's `depends_on` may name a prototype (B23).
- `title` is the short name shown on the map; `statement` is the decision.
- `restored_from` is `{ "round": 3, "note": "..." }` when the round was brought back from an old one (A7).
- IDs never change.

### The reply (human)

```json
{
  "map_id": "feature-x",
  "round": 4,
  "sent_by": "human",
  "settings": { "slackness": 3 },
  "restored_from": null,
  "zones": [
    { "id": "mail", "mark": "reopen", "comment": "The queue is not thought through.", "rename": null }
  ],
  "decisions": [
    { "id": "api-accept", "mark": "approve", "choice": null, "comment": "" },
    { "id": "api-bulk", "mark": null, "choice": "fifty", "comment": "" }
  ]
}
```

Rules for the reply:

- Only the zones and decisions the human touched are listed.
- `settings` carries slackness and any other agent settings that are adopted (A11).
- The mock names the file `rounds/round-4-reply.json`; where it really goes is open (A15).
- A decision's `mark`: `approve`, `reject`, `needs_details`, `keep` (on a candidate for removal), or null. On a prototype: `prototype_worked`, `prototype_failed`, `reject` (don't prototype), `keep`, or null. `choice` picks an option on a fork and needs no mark. `comment` is allowed with any mark or with none.
- A zone's `comment` is the zone comment; on a done zone the page also sets `mark` to `reopen`. `rename` is a new title for the zone, or null. In the `zones` phase the same entry carries the review of the zone itself.
- The agents read only the latest round's map and the changes sent on it.

## For the next session

1. **Gaps between the mock and this document**, found by a line-by-line check on 2026-11-25:
   - The mock has no `zones` phase (A8).
   - Kept / lost / gained are not shown anywhere (C3).
   - `card-explained.html` does not know the prototype kind yet.
2. **The open and proposed lines** above, and the list below.

## Still open, for the grill

Besides the lines tagged **open** above:

- The `zones` phase in detail: what the human can do to a zone, and how a zone's presence or absence is argued.
- What a comment with no mark asks of the agents.
- What each slackness level means in practice.
- Candidate settings next to slackness (A11): most new decisions per round; which zones to work on next, and which to leave alone; how many orbits ahead the agents may design; ask the human about every pivotal decision; how finely decisions are split; how much debate a fork gets before it reaches the human; whether the agents may reword an approved decision without sending it back.
- Approving the whole map, or a part of it, before the task breakdown.
- The technology of the website.
- Where rounds are kept and how they are named.

## The mock

In `docs/mocks/`: `mock-12-solar-system.html`, with its sample data (`data.js`, `rounds.js`, `why-small.js` for the small feature; `data-large.js` for the large one) and `sky.js` for the background. `card-explained.html` explains the card and what shows at each distance. The ChatGPT mock in `docs/original_idea/` is set aside.
