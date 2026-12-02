# Dynamic Design Map

A website that shows the design of a feature as a map of zones and decisions, so a human and a team of agents can design it together, round by round. The map is one JSON file; the page only draws it.

**Status:** the map is designed, mocked and built. The application that runs a design around it, the Design Companion website, is built in Basic mode and runs: `src/design_companion/` (the server and the rounds engine), `web/` (the site, the map page, the result pages), `skills/` (the agents' instructions and `limits.json`), `tests/`. `README.md` says how to start it, run a design and run the tests. Advanced mode (quorums) is not built.

## Read first

- `docs/design-brief.md`: the decision document. Every decision is one numbered line, tagged ruled, proposed or open. It is the truth for what cannot be seen: process, JSON, rules across rounds. Its part "Not part of the map" lists what belongs to the application.
- `docs/application-brief.md`: the decision document of the application around the map (the steps, the two running modes, the workers, checking a round, task breakdown). Same tags. It never repeats the map's decisions.
- `README.md`: how to start the site, run a design, where a design's files are, the tests.
- `docs/mocks/visual_design_map_mock.html`: the lead mock (solar system). The site's own map page is `web/map/index.html`; a change to one is made in the other the same day. It is the truth for what is seen and clicked. The owner judges by looking at it, not by reading. Parts D and E of the document are a checklist of what the mock must show. Its sample data is beside it (`data.js`, `rounds.js`, `why-small.js`, `data-large.js`, `sky.js`).
- `docs/mocks/card-explained.html`: "The map, explained". It explains every thing seen and done on the map, with drawings. It is the site's help page (the Help button serves it), and it also explains the top bar. Keep it in step with the site and the mock.
- `docs/dragonpit.md`: one page of facts about Dragonpit quorums, the planned debate engine behind the agents' side.
- `docs/quorum_structured_outputs.md`: how a quorum's checked output works, and the feature request that lets a quorum return the map as one predefined Pydantic class.
- `docs/original_idea/`: the first notes, written with ChatGPT. About 85% right. Where they differ from the decision document, the document wins.

## Keeping it in one place

- There are two decision documents, one per subject: `docs/design-brief.md` for the map, `docs/application-brief.md` for the application. Do not write a third, a spec beside them, or a summary file. A new or changed decision edits its line in the one it belongs to. The two Dragonpit files are reference notes about another project, not decisions of this one.
- When a mock shows something that is not in the document, add the line as proposed and tell the owner.
- After any change to the lead mock, check it against parts D and E line by line and fix whichever is wrong the same day.

## Rules of the design

- The map file is the full state of the design, every round. Never a log.
- No history in the map. A rejected decision is removed in the next round; what depends on it may be removed (the agents decide, the human can keep it). Agents never read old rounds.
- A round is a map as it arrived: numbered and frozen. The human's work is "current changes", a scratchpad on the latest round, not a round. When sent, the next round comes back.
- Two files per round: the agents write the map (full state); the human sends only his changes.
- Nothing about drawing is stored. The page lays everything out from `depends_on`.
- Gradual exposure: little at first, more as the human comes closer or clicks. No side panel full of text. Few marks, each with one meaning.

## How to work here

- Short replies, point by point. Plain English, an example instead of an abstraction.
- Do not start a planning pipeline or a grill unless the owner asks. A mock is its own step, not part of a grill.
- Visual mocks are built by agents and checked from screenshots before they are shown.
- A change to a skill under `skills/` counts as working only after real agent sessions prove it; everything else is proven by the tests in `README.md`.
- Dragonpit lives at `~/code/dragonpit`. Do not read its code into the session; send an agent to summarize what is needed. Layer 2 (quorum) is built; layer 3 (graph) is still in design. What is already known is in `docs/dragonpit.md`.
