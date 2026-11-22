# Dynamic Design Map: what we agreed before the grill

Written 2026-11-22. This is the current understanding between the owner and the agent. It replaces `docs/original_idea/` wherever the two differ. Nothing here is built yet.

## What it is

A website that shows the design of a feature as a map, so that a human and a team of agents can design it together, turn by turn.

The map always shows the full design as it stands now. Most of it is approved and stays put; the last part is in question. The human sees what is going on at a glance and can trim any part of the tree.

It is for a feature or a large feature. It is not a diagram of a whole application, not UML, not a ticket list, and not a log of the design talk.

## Why

Grilling works for small work. For large work the owner tried wayfinder and, after about 50 hours, could not tell what was done and what was not: many files, a hand-made drawing that drifted from them, every closed question opening new ones, and no view of the whole. This tool gives that view and that control.

## Words

- **Map**: the whole design of one feature, as one JSON file.
- **Zone**: one area of the design (database, API, site, and so on). The agents pick the zones; the list is not fixed.
- **Decision**: one short, exact sentence saying what was decided. It belongs to one zone.
- **Pivotal / ordinary**: how wide a decision reaches. It does not say who decides.
- **Fork**: a decision the agents hand to the human with options and a recommendation.
- **Round**: one full map sent by the agents. A **turn** is a round plus the human's reply to it.
- **Slackness**: 1 to 5. The higher it is, the more the agents decide alone, and the fewer forks appear.
- **Snapshot**: the saved file of one turn.

## The map

- Two levels. Level 1 shows the zones and the arrows between them. Level 2 is the decision graph inside one zone.
- A decision depends on other decisions (`depends_on`). This is the only kind of link.
- The page draws each zone's graph in topological order: a decision sits below everything it depends on, and independent decisions sit side by side. No position is stored; the page works the layout out from the links.
- A link may cross zones. It is stored decision to decision. Level 1 shows one arrow between the two zones. Inside a zone, the decision carries a small tag, for example "depends on API: run shape". When something changes, the agents re-check only the decisions that are really linked, not the whole other zone.

### Status, and its colour

| Status | Colour | Meaning |
|---|---|---|
| `approved` | green | Settled. |
| `pending` | white | New, or waiting for the human. |
| `affected` | light green | Was approved; a change elsewhere sends it back for approval. |
| `fork` | purple | The agents ask the human to choose. |
| `rejected` | red | The human rejected it. It stays red until the agents' next round removes it. |

## How a turn works

1. The agents send map N. Their fields say what they did between map N-1 and map N. The human's fields are empty.
2. The human reviews map N on the page. Only the human's fields fill.
3. The page sends the full file back.
4. The agents read the human's fields and send map N+1. The human's fields are empty again. `reply` answers what the human wrote in step 2.

The two sides never write the same field, with one exception: the agents set `status`, and the page sets it to `rejected` when the human rejects.

What the human can do on a decision: approve, approve with a comment, reject with a reason, ask for more details, or choose an option on a fork.

**Rejection trims.** When the human rejects a decision, the next map comes back without it and without everything under it.

**No history.** A thrown-away idea is gone. The map is not a log. The only trace is the `removed` list in the next round's report, for that one round.

## Phases

The top-level field `phase` says which one the map is in.

1. `zones`: the agents propose the zones; the human reviews them. There are no decisions yet. Comments about a zone being there or missing belong here.
2. `design`: the zones are set; the work is on decisions.

After the design is approved, a separate step breaks it into tasks and waves. It reads the approved map and never writes back to it. That step is outside this project for now.

## The JSON

The same shape goes in both directions.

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
      "state": "in_process",
      "from_human": { "mark": null, "comment": "" }
    }
  ],

  "decisions": [
    {
      "id": "db-tables", "zone": "db", "kind": "pivotal",
      "statement": "Store graph runs and node runs in separate tables.",
      "details": "The full story: reasoning, what it rules out, examples.",
      "depends_on": ["db-choice", "api-run-shape"],
      "status": "approved",
      "options": [], "recommended": null,

      "from_agents": { "change": "changed", "change_note": "...", "reply": "..." },
      "from_human":  { "mark": null, "choice": null, "comment": "" }
    }
  ]
}
```

Field rules:

- The file is the full state. Every decision is in it every round, approved ones included.
- `report` is written fresh each round and covers only the last transition. In the `zones` phase it is the summary alone.
- `from_agents.change`: `new`, `changed`, `back_for_approval`, or null. `change_note` and `details` are free text, as long as the story needs.
- `from_agents.reply`: the agents' answer to the human's last comment on this decision.
- `from_human.mark`: `approve`, `reject`, `needs_details`, or null. `comment` is allowed with any mark. `choice` picks an option on a fork.
- `options` and `recommended` are filled only on a fork.
- A zone's `state` is `in_process` or `complete`. A zone that is not designed yet is simply `in_process`. A zone's `from_human` is used only in the `zones` phase.
- IDs never change.

## Snapshots

Every turn's file is kept. The page lets the human scroll back through them. The human can reinstate an old one: it becomes the new turn and is sent back, with one note saying why, in `restored_from: { "round": 3, "note": "..." }`.

The agents never read old snapshots. This is on purpose: old, rejected ideas coming back as context is the problem this tool is meant to end.

## Showing what changed

Colour shows what a decision is now, not what just happened to it. Two ideas are accepted as seeds:

- A **last round** switch: flip between map N-1 and map N in place.
- **Dim the untouched**: one button fades everything this round did not touch.

Three more ideas were raised and not accepted, because they pile marks on the page. They are kept here so the grill can weigh them:

- A badge or outline on a decision saying "new", "changed" or "back for approval", with the fill still showing the status.
- A small dot showing the old status beside the new one (a green dot on a white decision: was approved, now open again).
- Removed decisions shown faded in their old place for one round.

The rule for the page: few marks, each with one meaning that is easy to remember. No layers of badges and outlines.

## Who drives it

Dragonpit quorums are the debate engine: a forum of expert agents that brings a design home for the human to judge. The website, the JSON and the app are built first, without depending on Dragonpit.

Still to decide, after the app exists: whether a devflow-like skill drives it as a live design app, or whether it lives inside a Dragonpit graph (a script node that runs the app after a quorum updates the map, or a new node kind).

## Open, for the grill

- How the page shows change, beyond the two seeds above.
- How the cross-zone tag looks, and how level 1 arrows read.
- The `zones` phase in detail: what the human can do to a zone, and what makes a zone `complete`.
- Whether `affected` (status) and `back_for_approval` (change) are one thing said twice.
- What a comment with no mark means.
- What each slackness level means in practice.
- Whole-map or part-map approval before the task breakdown.
- A very large feature: when the full file is too big to send, who merges state and changes.
- Where snapshots are kept and how they are named.
- The technology of the website.
- The driver (see above).

## Not part of the grill

The ChatGPT mock (`docs/original_idea/dynamic_design_map_graph_mock.html`) is set aside. The page will be designed anew. A mock is its own step, separate from the grill.
