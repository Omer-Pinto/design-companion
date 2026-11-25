# Dynamic Design Map

A website that shows the design of a feature as a map of zones and decisions, so a human and a team of agents can design it together, round by round. The map is one JSON file; the page only draws it.

**Status:** design and mocks only. No application code yet.

## Read first

- `docs/design-brief.md`: the decision document. Every decision is one numbered line, tagged ruled, proposed or open. It is the truth for what cannot be seen: process, JSON, rules across rounds.
- The lead mock is the truth for what is seen and clicked. The owner judges by looking at it, not by reading. Parts D and E of the document are a checklist of what the mock must show.
- `docs/mocks/`: the mock, `mock-12-solar-system.html` (solar system), its sample data, and `card-explained.html`. Earlier mocks are not kept in git.
- `docs/original_idea/`: the first notes, written with ChatGPT. About 85% right. Do not design from its mock.

## Keeping it in one place

- There is one decision document. Do not write a second one, a spec beside it, or a summary file. A new or changed decision edits its line in `docs/design-brief.md`.
- When a mock shows something that is not in the document, add the line as proposed and tell the owner.
- After any change to the lead mock, check it against parts D and E line by line and fix whichever is wrong the same day.

## Rules of the design

- The map file is the full state of the design, every round. Never a log.
- No history in the map. A rejected decision and everything that depends on it is removed. Agents never read old rounds.
- A round is a map as it arrived: numbered and frozen. The human's work is "current changes", a scratchpad on the latest round, not a round. When sent, the next round comes back.
- Two files per round: the agents write the map (full state); the human sends only his changes.
- Nothing about drawing is stored. The page lays everything out from `depends_on`.
- Gradual exposure: little at first, more as the human comes closer or clicks. No side panel full of text. Few marks, each with one meaning.

## How to work here

- Short replies, point by point. Plain English, an example instead of an abstraction.
- Do not start a planning pipeline or a grill unless the owner asks. A mock is its own step, not part of a grill.
- Visual mocks are built by agents and checked from screenshots before they are shown.
- Dragonpit lives at `~/code/dragonpit`. Do not read its code into the session; send an agent to summarize what is needed. Layer 2 (quorum) is built; layer 3 (graph) is still in design.
