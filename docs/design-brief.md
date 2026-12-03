# Dynamic Design Map: decisions

Last updated 2026-11-30. This is the one decision document of the project. Nothing here is built yet.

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
- **Zone**: one engineering area of the system that the feature touches (database, server, API, site, a script, a file format), never a step of the feature's flow or a part the user sees. The list is not fixed: the agents pick the zones, and the human can add any zone he wants.
- **Decision**: one exact sentence saying what was decided. It belongs to one zone. It has a short **title** and a full **statement**.
- **Pivotal / ordinary**: how wide a decision reaches. It does not say who decides.
- **Prototype**: a third kind of decision, next to pivotal and ordinary. It says: this cannot be decided on paper; something must be built and looked at first.
- **Fork**: a decision the agents hand to the human, with options and a recommendation.
- **Round**: a map as it arrived from the agents. It is numbered and frozen; it never holds the human's marks.
- **Current changes**: the human's scratchpad on the latest round: his marks and comments, live. It is not a round and has no number. When he sends it, what comes back is the next round.
- **Agent runway**: 1 to 5. A continuum of how much freedom the agents have to create the map of decisions: the higher, the more they decide alone. The levels have no fixed meaning each. In the JSON: `agent_runway`.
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
| A7 | The human can bring an old round back: his current changes then start from that round, with one note saying why. The old map is taken as it is, the marks made before are dropped, and locally it gets a new round number. (The mock keeps the latest round's number.) | ruled |
| A8 | Two phases. `zones`: the agents propose zones and the human reviews them; no decisions yet. `design`: the work is on decisions. The `zones` phase is flat (names and reasons) and is not part of the map page: it belongs to the operating application around the map. So the mock shows only the `design` phase, and that is not a gap. | ruled |
| A10 | Agent runway is shown on the page and the human can change it every round; the change goes back with the reply. | ruled |
| A11 | Settings for the agents, changeable every round and sent with the reply: the 1 to 5 scale, the most new decisions per round, and which zones the agents may work on next (all of them, or some; never none). There is no "ask me about every pivotal decision" setting: the agents choose pivotal or ordinary themselves, so it could be dodged. | ruled |
| A12 | The website, the JSON and the app are built first and do not depend on Dragonpit. Dragonpit quorums are the intended debate engine behind the agents' side. | ruled |
| A14 | The human's marks and comments are kept on his side, in current changes, while he works. Nothing reaches the agents until he sends them, as one clear, separate step that asks once. After sending, nothing can be marked until the next round arrives. | ruled |

## B. The map

| # | Decision | Tag |
|---|---|---|
| B1 | Two levels: zones, and the decisions inside each zone. | ruled |
| B2 | One kind of link: a decision depends on other decisions (`depends_on`, stored on the dependent decision). | ruled |
| B3 | The page works the layout out from the links, in topological order. Nothing about drawing is stored. | ruled |
| B4 | A link may cross zones. It is stored decision to decision. Far away the page shows one link between the two zones; on a decision it shows which zone it leans on. | ruled |
| B5 | A link may carry a short reason: `depends_why: { "<id>": "reason" }` on the dependent decision. The mock shows it when a link between zones is clicked. | ruled |
| B6 | Five statuses: `approved` green, `pending` white, `back_for_approval` light green, `fork` purple, `rejected` red. | ruled |
| B7 | White means new: the human never approved it. Light green means the human approved it before, something it depends on changed, and it comes back for a second look. | ruled |
| B8 | When a decision changes, the agents re-check only the decisions really linked to it, in any zone. Those that need a second look become light green. | ruled |
| B9 | Rejection crosses zones: everything that depends on a rejected decision, in any zone, becomes a candidate for removal. The page shows this at once ("may be removed"), before the reply is sent. | ruled |
| B10 | The human's marks on a decision: approve, needs details, reject; on a fork, choosing an option; on a candidate for removal, keep it. Clicking an active mark again clears it. | ruled |
| B11 | A free-text comment is always possible on a decision, with or without a mark. A comment with no mark is talk on top of the map: it changes no state. | ruled |
| B12 | A free-text comment is possible on a zone, for anything that is not about one decision. | ruled |
| B25 | A free-text comment is possible on the whole design, for anything that is not about one zone or one decision ("we need to start wrapping this up", "this round was good, go on"): it is typed on the sun, like a zone's on its planet, and goes to the agents as the reply's general comment. (owner, 2026-12-02) | ruled |
| B13 | Every comment lives for one round: it goes back with the changes and does not carry on. It is not shown when looking back: a round is only what the agents made, and the human's comments were changes on top of it, not part of it. | ruled |
| B14 | A zone is done when the agents say they have nothing to add and every decision in it is approved. All-approved alone is not done. | ruled |
| B15 | A comment on a done zone sends it back as open. A comment on one decision of a done zone does not reopen the zone; the agents decide. | ruled |
| B16 | A done zone stops being done when one of its decisions goes back for approval or is removed, also when the cause is in another zone. | ruled |
| B17 | The map's agents declare a zone done, when they find no more decisions are needed in it. The human can overrule that with a comment on the zone (B15). There is no button that declares the whole map done. | ruled |
| B20 | The human can rename a zone. The new name goes back in the reply and the agents apply it. Zone titles first come from the `zones` phase. | ruled |
| B21 | Keeping a candidate for removal also keeps what hangs only under it. Of little weight: a long chain under a rejected decision is a sign of a bad process. | ruled |
| B22 | A third kind of decision: `prototype`. The agents add it when decisions are unknown or vague until something is built (a UI mock, a trial), or the human asks for one in a zone comment. The prototype itself is made outside the map, by another agent; the map only holds the node. | ruled |
| B23 | Nothing may depend on a prototype. When it ends, the agents replace the node with the decisions that came out of it, or with nothing. | ruled |
| B24 | The human's marks on a prototype: **worked**, **failed**, **don't prototype**, plus the regular comment. No approve and no needs details. Worked and failed say where the prototype is and what it showed; don't prototype is the ordinary reject, before any work, and says why. | ruled |
| B18 | Two zones can depend on each other through their decisions. This is allowed: decisions never form a circle, zones may. The page puts such zones on the same orbit (not shown in the mock). | ruled |
| B19 | One name only: "back for approval", in the mock, in this document and in the JSON (`back_for_approval`). It is the status of a decision the human approved that comes back because something it needs was changed; it is also the name of that change in the round it happens. The word "affected" is not used. A rejection makes what hangs under it red; a change makes what hangs under it light green. | ruled |

## C. Progress

| # | Decision | Tag |
|---|---|---|
| C1 | Whether the design is converging is a main number of the page. | ruled |
| C2 | It is not measured by the share of open decisions: the map grows every round, so a later round has more open decisions and is still further along. | ruled |
| C4 | How the design is progressing is said by the agents, not worked out by the page: one short line each round, with its reason (`report.progress`). Example: "Settling: Security and Email are closed, the open work is all in API." The mock still shows the page's own word (First sketch, Converging, Growing, Holding, Reopened, Diverging) and is not changed for now. | ruled |
| C8 | Every round of the map the agents also send a list of all the changes they made, in plain words, for the human to read in one place when the round arrives (`report.points`): a list of points, each of which may hold its own list of sub-points. The points are short lines he scans, not prose (the most points, the most sub-points under one point and the most characters in a point or a sub-point are configurable: the three numbers of the `points` section of `skills/limits.json`; a longer list is refused like any other fault): the detail lives on the map and the list only points at it. It names what was added, changed, removed and sent back for approval, what changed because of his comments and marks, and gives in a few words the cause of a change he did not ask for directly (a decision in one zone changed because a decision in another changed). It stands beside the report's sentences and does not replace them. The map's class guards its shape; a round of the map without it is refused; that it names every change truthfully is the agents' responsibility and is not verified. The zones phase has the same list, under the same limits, from its second round on; its first round has none, because its zones are the whole news. There every comment and every edit of the human gets one point that says what was done or not done and, when not done, why in a few words: a round whose zones look as he left them must still answer him. Not in the mock. Owner, issue #2, 2026-11-30; the zones phase, 2026-12-01. | ruled |
| C9 | Every text the human reads on the map is short, because a card is glanced at and a text he must scroll is not read. Each has a most, in characters: the map's own title and a decision's title (proposed: they had none; a title is a label of a few words, read beside a small moon and on every list that names the decision); the statement, also the statement written on a removed decision; the Why (`details`, its code line included); an option of a choice; a link's reason; what changed (`change_note`); the agents' answer (`reply`); the round's summary; the progress line; a zone's sentence in the report; why a decision was removed. The numbers are configurable: each is one key of the `map` section of `skills/limits.json`, and is written nowhere else (F31 in `docs/application-brief.md`). A round of the map with a longer text is refused like any other fault, but only for texts written in that round: a text that stands as the last round had it, an approved decision's included, is never refused. The map's class does not hold the lengths, so every stored round still loads. Not in the mock; the mock's sample is not changed. The numbers the file starts with are a first proposal, judged on the card at its real width. Owner, 2026-12-01: "They need to keep it short!!!" | ruled |
| C10 | Every text the agents write for the human is in simple, straight English: it says the thing itself and not a remark about it, one sentence says one thing, everyday words, only technical words the human already knows (common software words such as mock, prototype, tech stack, and the project's own words, such as "quorum" in Dragonpit; never a term he would have to look up, such as "byte-order mark" or "seam"), the user's words and the code's names, said as decided, no lead-in. The rule is written once, with its examples, in the map-structure skill ("Plain words"), and the other skills point at it. The Why (`details`) is no longer a paragraph: it is a few lines, one short sentence each, and the card draws each line as a bullet; the line that says where it is in the code comes last, set apart, and is not counted. The most lines and the most characters of one line are two more keys of the `map` section of `skills/limits.json` (`why_lines`, `why_line`), and a round with more is refused as in C9, only for a Why written in that round. A Why of one line is drawn as a plain sentence, so every stored round still reads well. In the mock: the sample's "Accept takes the token in the body". Owner, 2026-12-03: "cut off the jargon and prose, and come with clear cut short decisions". | ruled |
| C7 | The picture per round is kept simple: one bar per round, its height the number of decisions, its filled part the approved ones, and dots for zones done. In current changes a last bar, "current", is live. No stacked slices, no sentences. | ruled |
| C5 | Zones done, out of all zones, is part of progress. A done zone that stops being done is lost ground. | ruled |

## D. The page, whatever it looks like

| # | Decision | Tag |
|---|---|---|
| D1 | Gradual exposure: little at first, more as the human comes closer or clicks. Nothing is deleted; it is one step deeper. | ruled |
| D2 | No side panel full of text. Few marks, each with one meaning that is easy to remember. | ruled |
| D3 | A zone, by distance: far, its title and how many wait for the human; in focus, plus its summary and counts per status (the summary takes two lines at the most; a longer one is cut with "…"); opened, its summary whole, its numbers, what waits (with a walk), the zones it needs and that need it, and the zone comment. In a frozen round the opened zone has no waiting list and no comment field. In a round as it arrived, the opened zone shows the agents' own sentence on that zone from the round's report (where they also answer a zone comment), in place of the page's word for the round, when they wrote one (proposed: the sentence had no place on the page). | ruled |
| D4 | A decision, by distance: far, colour and shape only; nearer, its title; near, its statement; clicked, the card. | ruled |
| D5 | The card: one line of zone, status and kind; the statement; Approve, Needs details, Reject; the comment field; three tabs, closed at first: Why (`details`, a few bullets of one sentence each, C10), What changed (what changed, the agents' answer to the last comment, the earlier wording), Links. Its structure is settled. | ruled |
| D6 | Links in the card are two short columns of chips, Depends on and Needed by; a chip is status, zone and title, and clicking it goes there. Never a paragraph. | ruled |
| D7 | The feature as a whole has a place for its numbers: counts per status, zones done, bars per round; more when opened. The verdict shows in a frozen round only. Opened in current changes, the sun ends with the comment on the whole design (B25): the same field, in the same place, as the zone comment of an opened planet. A frozen round has no such field. When the reply a round was made from carried such a comment, the opened sun shows the round's summary under the label "The agents' answer": in current changes on that round, directly above the field for the next comment, and in that round as it arrived (owner, 2026-12-02). | ruled |
| D8 | All rounds are on one strip; any can be opened, shown exactly as it arrived, and brought back (A7). Current changes is not on the strip: it sits beside it, marked with a pencil. While the human is on it, it is a mark of the place, not a button: a gold disc with the pencil, like the number of the round in view, and the count of his marks. From an old round it is a button, with a dashed gold line, that returns to it. Gold fill is for Send changes alone. | ruled |
| D9 | "New in round N": one switch. It opens the frozen round N; decisions that did not change lose their colour and go dark; the changed ones say new, changed, or back for approval; the human can step through them one by one; removed ones are listed on demand. | ruled |
| D10 | Undo steps back through the human's own marks and comments of the round. | ruled |
| D11 | A search line: it searches zones and decisions of the round on screen, shows a short clickable list, goes straight there when one result is left, and returns to the earlier view when the text is cleared. The up and down arrows move through the list and Enter picks the lit one. Picking a result empties the search line for next time and stays where the pick went. | ruled |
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
| D22 | Count chips are links: a "came with" chip starts the walk for that kind; a "your marks" chip goes to the first decision with that mark. The "general comment" chip of the opened sun puts the cursor in its field. | ruled |
| D23 | Close on a planet, links that leave it end at the edge of the screen as small labels naming the other end; clicking one goes there. | ruled |

## E. The look

| # | Decision | Tag |
|---|---|---|
| E1 | The look is the solar system: `docs/mocks/visual_design_map_mock.html`. | ruled |
| E2 | The earlier mocks, the night plant among them, are deleted. They exist in the git history only. | ruled |
| E4 | Solar system: the sun is the feature, a planet is a zone, a moon is a decision. | ruled |
| E5 | A zone that needs nothing is on the first orbit; a zone sits one orbit beyond the furthest zone it needs. Orbits are numbered and readable; an orbit can be focused. | ruled |
| E6 | Around a planet, a decision sits one ring beyond the furthest decision of its zone that it depends on. Rings and dependency links must look different. | ruled |
| E7 | Planets revolve around the sun. Motion stops while the human points at something, has a card open, or searches. | ruled |
| E8 | A fork is a twin moon. | ruled |
| E10 | A prototype is a satellite, not a moon. It turns blue when it worked and red when it failed, with no words beside it; "don't prototype" makes it a black hole like any rejected decision. Blue and red are used on the satellite only. | ruled |
| E9 | A rejected decision is a black hole that pulls what it takes with it. A decision or zone with the human's comment sends out pulse rings; so does the sun, when the whole design has one (B25). A done planet has a green glow. A pivotal decision is a ringed moon. A decision new this round has a comet tail, shown in the This-round view. | ruled |

## See it in the mock

Each link opens the lead mock on the screen that shows the line. An address never sets a mark; where a mark is needed, the row says what to press. Checked by looking, not by reading.

| Line | What to look at | Open |
|---|---|---|
| D3 | A zone from far away | [open](mocks/visual_design_map_mock.html#key=0) |
| D3 | A zone in focus | [open](mocks/visual_design_map_mock.html#focus=api&key=0) |
| D3 | A zone opened | [open](mocks/visual_design_map_mock.html#focus=api&core=1&key=0) |
| D4 | A decision: its title | [open](mocks/visual_design_map_mock.html#focus=api&key=0) |
| D4 | A decision: its sentence | [open](mocks/visual_design_map_mock.html#focus=api&hover=dec:api-accept&key=0) |
| D5 | The card | [open](mocks/visual_design_map_mock.html#sel=api-accept&key=0) |
| D5 | Card tab: Why | [open](mocks/visual_design_map_mock.html#sel=api-accept&tab=why&key=0) |
| D5 | Card tab: What changed | [open](mocks/visual_design_map_mock.html#sel=api-accept&tab=round&key=0) |
| D6 | Card tab: Links, as chips | [open](mocks/visual_design_map_mock.html#sel=api-accept&tab=links&key=0) |
| D7, D18, B25, E9 | The opened sun in current changes: the agents' answer to the last comment on the whole design; type the next one, then go back to the whole system for the sun's rings | [open](mocks/visual_design_map_mock.html#focus=sun&key=0) |
| C4, C7, D18 | The opened sun in frozen round 4: came with, verdict, bars, the agents' answer | [open](mocks/visual_design_map_mock.html#round=4&focus=sun&key=0) |
| D8 | An old round, read-only | [open](mocks/visual_design_map_mock.html#round=2&key=0) |
| D9 | New in round 4 on | [open](mocks/visual_design_map_mock.html#tr=1&key=0) |
| D9 | One step of the walk through the changes | [open](mocks/visual_design_map_mock.html#walk=2&key=0) |
| D16 | Walking what waits in a zone | [open](mocks/visual_design_map_mock.html#focus=api&zwalk=2&key=0) |
| D10 | Undo: press Approve on the card, then Undo | [open](mocks/visual_design_map_mock.html#sel=api-accept&key=0) |
| D11 | Search with results | [open](mocks/visual_design_map_mock.html#q=route&key=0) |
| D12 | A link between zones, opened | [open](mocks/visual_design_map_mock.html#link=db%3Eapi&key=0) |
| D12 | Links between zones off (E) | [open](mocks/visual_design_map_mock.html#edges=0&key=0) |
| D13, E9 | Pivotal next to ordinary, with the key | [open](mocks/visual_design_map_mock.html#focus=db&key=1) |
| D14 | The large sample from far away | [open](mocks/visual_design_map_mock.html#data=large&key=0) |
| D17 | Share approved shown (P) | [open](mocks/visual_design_map_mock.html#pct=1&key=0) |
| E5 | An orbit in focus | [open](mocks/visual_design_map_mock.html#orbit=2&key=0) |
| E6 | Rings around a planet | [open](mocks/visual_design_map_mock.html#data=large&focus=inv&key=0) |
| E8 | A fork | [open](mocks/visual_design_map_mock.html#sel=api-bulk&key=0) |
| B9, E9 | A rejection reaching another zone: press Reject on the card | [open](mocks/visual_design_map_mock.html#sel=sec-lifetime&key=0) |
| B11, E9 | A decision carrying a comment: type one in the card | [open](mocks/visual_design_map_mock.html#sel=api-accept&key=0) |
| B22, E10 | A prototype (the satellite) next to moons, with the key | [open](mocks/visual_design_map_mock.html#focus=site&key=1) |
| B24, E10 | A prototype's card: press Worked, Failed or Don't prototype | [open](mocks/visual_design_map_mock.html#sel=site-proto&key=0) |
| B14, E9 | A done zone (Email) next to zones in process | [open](mocks/visual_design_map_mock.html#key=0) |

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
  "settings": { "agent_runway": 3, "max_new_per_round": 8, "expand_zones": ["db", "api"] },
  "restored_from": null,

  "report": {
    "summary": "The round in one or two short sentences.",
    "progress": "Settling: Security and Email are closed, the open work is all in API.",
    "points": [
      { "text": "The lifetime is now 72 hours (your change)" },
      { "text": "2 decisions back for approval: they lean on the lifetime you changed",
        "sub": ["Expiry on the row", "Accept page"] }
    ],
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
      "details": "The Why: two or three short sentences, then the code line.",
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
- `report` is written fresh each round and covers only the last round. `progress` is the agents' one line on how the design is progressing, with the reason (C4). In the `zones` phase the report is a summary of a sentence or two and, from the second round on, the points.
- `report.points` is the agents' list of every change of the round, in plain words (C8). A point is `{ "text": "...", "sub": ["...", "..."] }`; `text` is one short line; `sub` names the items of that point, a few words each, and may be left out. Empty in the first round of the `zones` phase only.
- `from_agents.change`: `new`, `changed`, `back_for_approval`, or null. `reply` is the agents' answer to the human's last comment on this decision.
- Every text the human reads has a most, in characters (C9); the numbers are in `skills/limits.json`.
- A zone's `state`: `in_process` or `complete` (done).
- `options` and `recommended` are filled only on a fork. An option is `{ "id": "fifty", "text": "Up to 50 addresses per request." }`; `recommended` is an option id.
- `kind`: `pivotal`, `ordinary` or `prototype`. No decision's `depends_on` may name a prototype (B23).
- `title` is the short name shown on the map; `statement` is the decision.
- `restored_from` is `{ "round": 3, "note": "..." }` when the round was brought back from an old one (A7).
- IDs never change.

Rules that compare two places in the map. A check of the schema alone (each field by itself) passes a map that breaks them, so they need a check of their own:

1. Every id named in `depends_on` is a decision in the map.
2. No `depends_on` names a prototype (B23).
3. Decisions never depend on each other in a circle (B18).
4. `recommended` is one of the decision's own options.
5. Only a fork has options.
6. Every decision's `zone` is a zone in the map.
7. No two decisions share an id.
8. Every key of `depends_why` is also in that decision's `depends_on`.
9. A zone whose `state` is `complete` holds only approved decisions (B14).
10. Every id the `report` lists as added, changed or back for approval is in the map; every id it lists as removed is not.
11. In the `zones` phase the map holds no decisions (A8).

### The reply (human)

```json
{
  "map_id": "feature-x",
  "round": 4,
  "sent_by": "human",
  "settings": { "agent_runway": 3 },
  "restored_from": null,
  "comment": "We need to start wrapping this up.",
  "zones": [
    { "id": "mail", "mark": "reopen", "comment": "The queue is not thought through.", "rename": null },
    { "id": "old", "delete": true },
    { "id": "db", "summary": "What is stored, and for how long." }
  ],
  "new_zones": [
    { "id": "audit", "title": "Audit", "summary": "Who did what." }
  ],
  "decisions": [
    { "id": "api-accept", "mark": "approve", "choice": null, "comment": "" },
    { "id": "api-bulk", "mark": null, "choice": "fifty", "comment": "" }
  ]
}
```

Rules for the reply:

- Only the zones and decisions the human touched are listed.
- `settings` carries the agent settings (A11).
- The mock names the file `rounds/round-4-reply.json`; where it really goes belongs to the operating application.
- A decision's `mark`: `approve`, `reject`, `needs_details`, `keep` (on a candidate for removal), or null. On a prototype: `prototype_worked`, `prototype_failed`, `reject` (don't prototype), `keep`, or null. `choice` picks an option on a fork and needs no mark. `comment` is allowed with any mark or with none.
- A zone's `comment` is the zone comment; on a done zone the page also sets `mark` to `reopen`. `rename` is a new title for the zone, or null. In the `zones` phase the same entry carries the review of the zone itself: `delete: true` deletes the zone, and `summary` is a new description for it (F8). A zone the human adds is listed in `new_zones` with its id, title and description (`summary`); the agents keep it.
- The agents read only the latest round's map and the changes sent on it.
- The reply may carry one general `comment` for the agents, beside the comments on zones and decisions. In zone selection it is the comments box; on the map it is the comment typed on the sun (B25). Each step keeps its own, so one never overwrites the other. The map page leaves the field out of the reply when nothing was typed. The agents answer it in the round's summary (`report.summary`). Like every comment it lives for one round (B13).

## For the next session

1. The mock still shows the page's own verdict word; C4 replaces it with the agents' line.

## Not part of the map

The application that runs a design from start to end is decided in `docs/application-brief.md`. Where the rows below differ from it, that document wins. These belong to it:

| Was | What |
|---|---|
| A9 | Breaking the approved map into tasks and waves is a separate, later step. It reads the map and never writes back to it. |
| A13 | What drives the app: a devflow-like skill, or a Dragonpit graph (a script node, or a new node kind). |
| A15 | Where the sent reply is put and how the agents are told to read it (a simple folder or database). |
| | The `zones` phase in detail (A8); the owner will give the details. |
| | Anything after the map is done. The task breakdown is out of scope altogether. |

The technology is not decided and not for now. The mock runs as one HTML page with plain JavaScript. What the real page needs depends on how the JSON moves back and forth; it may need more (for example React, if Claude talks to the website directly).

## The mock

In `docs/mocks/`: `visual_design_map_mock.html`, with its sample data (`data.js`, `rounds.js`, `why-small.js` for the small feature; `data-large.js` for the large one) and `sky.js` for the background. `card-explained.html` ("The map, explained") explains every thing seen and done on the map, and is meant to become its help page.
