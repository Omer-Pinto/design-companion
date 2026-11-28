# Design Companion: the application

Last updated 2026-11-27. This is the decision document of the application that runs a design from the idea to the task breakdown. The map is its major part, but not all of it. Nothing here is built yet.

- The map itself (its JSON, its rules across rounds, its look) is decided in `docs/design-brief.md` and shown in the lead mock. That document holds for the map. This one never repeats it.
- Facts about Dragonpit are in `docs/dragonpit.md` and `docs/quorum_structured_outputs.md`.
- The owner's drawing of the screens ("Design Companion", seven boxes) is the backbone. The real screens will look much better; they are settled in the application mock.
- Each decision is tagged: **ruled** (the owner said it), **proposed** (the agent's, waiting for the owner), **open** (not decided). A change of mind edits the line in place. This is not a log.

## The steps

| # | Step | What the human does there |
|---|---|---|
| 1 | Idea | Writes the feature to design and picks the folder the workers work in. |
| 2 | Running mode | Picks Basic (Claude Code agents) or Advanced (Dragonpit quorums). |
| 3 | Zone selection | Sees the zones as a table (name, description), starting empty. Deletes, edits and adds zones, writes comments, presses Run Round, and at the end Accept Zones. |
| 4 | Design map | Works on the map, round by round, as `docs/design-brief.md` says. At the end, Accept map. |
| 5 | Task breakdown | Picks wave system or flat task list, writes comments, presses Run Round, and at the end Accept task breakdown. |
| 6 | Design done | Gets the results: the task breakdown page and the design map page. |
| 7 | Out of scope | A live map of the implementation on top of the final design map. |

## A. The application

| # | Decision | Tag |
|---|---|---|
| A1 | It is a website of its own, with its own server and database, not a Claude Code app. It is more predictable and does not suffer from a Claude Code update or a misbehaving session. A design is found again through the database. If this proves wrong we circle back. | ruled |
| A2 | Two running modes, picked once per design: Basic (Claude Code agents) or Advanced (Dragonpit quorums). No mix. | ruled |
| A3 | Basic is built first. Advanced waits for one Dragonpit change (C4). | ruled |
| A4 | Three workers: one for zones, one for the map, one for the task breakdown. A worker is one agent (Basic) or one quorum (Advanced). | ruled |
| A5 | A worker is kept through all the rounds of its step. It delivers a round, waits for the human's review, then continues from where its own thinking stood. Why: one round is only a part of a design the worker has in mind; a new worker would have the map and the review, but not where the design was going. A fresh worker each round is the easier option, mostly with quorums, and stays the fallback. | ruled |
| A6 | Every round is started by the human (Run Round) and every step is closed by the human (Accept). The work inside a round is done fully by the workers. | ruled |
| A7 | Accept is the human's at any time. He may accept a map with open decisions or with a prototype still open, and a task breakdown as it is. | ruled |
| A8 | In zone selection the human's delete, edit and add take effect at once. They go back to the worker with his comments, and the worker is told to respect them. | ruled |
| A9 | The application does not build prototypes. A prototype is closed by the human on the map. A step for prototyping, with its own agent or quorum, may be added later. Why: a prototype is mostly a UI mock of a hundred elements or more; they must not become a hundred nodes on the map. | ruled |
| A10 | If a worker stops before it delivers a round, the human's review is kept and is run in a new round. | ruled |
| A11 | A notes file kept by the worker, to hold where the design is going, is not built. It can be added later. | ruled |
| A12 | Whether the first round of zones starts by itself or waits for a click. Of little weight. | open |
| A13 | How step 4 is framed: the map as in the mock plus an Accept button, or the map inside a hosting page with a thin strip for the steps, Run Round and Accept. The owner likes the mock as it is; even a strip may hurt it. Settled in the application mock, together with the other screens. | open |

## B. Checking a round

| # | Decision | Tag |
|---|---|---|
| B1 | A round is checked by AI, not by a script that tries to check everything: a map changes a lot between rounds, and the change depends on the human's notes. | ruled |
| B2 | Basic mode: a verifier agent checks each round before the human sees it. It is a one-off agent with no memory and a skill of its own. It runs the Pydantic check of the map's class, checks the rules a schema cannot say (for example, nothing depends on a prototype), and checks that the human's review was carried out. It returns approve, or reject with comments. | ruled |
| B3 | Advanced mode: the seats of the quorum check each other, and Dragonpit's code checks the output against the class. | ruled |
| B4 | The rules that compare two places in the map (the numbered list in `docs/design-brief.md`, "Rules for the map") are written as code inside the map's Pydantic class, so one check covers the field types and the rules. Checked with a Python expert agent: accepted practice in Pydantic. Each fault must name its place in the map. | ruled |
| B5 | In Advanced mode Dragonpit itself enforces the rules of B4. With the fix of C4, Dragonpit checks the output of a predefined class by calling Pydantic on the class at the closing output check, so the rule code inside the class runs with the type check, and Dragonpit knows nothing about the rules. A broken map goes back to the proposer by the mechanism Dragonpit already has. No checker seat and no change of protocol. | ruled |
## C. Advanced mode (Dragonpit)

| # | Decision | Tag |
|---|---|---|
| C1 | A round ends with a closing-candidate: the map is the filled output, so Dragonpit checks it against the class every round. The brief and the manager say "done for this round", not "done". Dragonpit's protocol is not changed for this. | ruled |
| C2 | When the human presses Run Round, the website posts one short message in the quorum's Zulip topic, in his name, pointing to his review. | ruled |
| C3 | The page shows the status of the run, as Dragonpit's site states it, and a link to the run's page there. It does not copy that page. | ruled |
| C4 | The one change Dragonpit needs: a quorum's output can be a predefined Pydantic class, shown on its site by name only. Dragonpit issue [#59](https://github.com/Omer-Pinto/dragonpit/issues/59). | ruled |

## D. Task breakdown

| # | Decision | Tag |
|---|---|---|
| D1 | The task breakdown reads the accepted map and never writes back to it. | ruled |
| D2 | Tasks and decisions do not match one to one: several tasks may carry out one decision, and one task may cover a decision only in part. | ruled |
| D3 | Each task names the decisions it covers, and for each whether fully or in part. This is a helper made by the worker, not a rule of the application. A fellow agent may review whether the tasks together cover each decision. This is a judgement, not arithmetic. | ruled |
| D4 | Two modes: wave system or flat task list. | ruled |

## E. Results

| # | Decision | Tag |
|---|---|---|
| E1 | The results are two pages: the task breakdown and the design map. | ruled |
| E2 | The design map page holds the full JSON of the map. | ruled |

## Left for the implementation

- The skills and the briefs of the three workers and of the verifier. One thing already said: the first round of a map should feel the water, not spread fifty decisions at once.
- How the website starts and keeps a Claude Code agent in Basic mode.

## How this gets built

1. This document, with `docs/design-brief.md` and the lead mock (`docs/mocks/visual_design_map_mock.html`), is the basis of a devflow-visual-planning session: a grill to close the gaps, then a task breakdown in waves.
2. The application mock is a wave of its own. The owner approves it before the work moves on, so that wave does not close by itself.
