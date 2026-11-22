# Dynamic Design Map

A website that shows the design of a feature as a map of zones and decisions, so a human and a team of agents can design it together, turn by turn. The map is one JSON file; the page only draws it.

**Status:** design only. No code yet.

## Read first

- `docs/design-brief.md`: what is agreed, the JSON shape, and what is still open. This is the truth.
- `docs/original_idea/`: the first notes, written with ChatGPT. About 85% right. Where they differ from the brief, the brief wins. The mock HTML there is set aside; do not design from it.

## Rules of the design

- The JSON file is the full state of the design, every round. Never a diff, never a log.
- No history. A rejected decision and everything under it is removed. Agents never read old snapshots.
- The human writes only `from_human`. Agents write everything else.
- Nothing about drawing is stored. The page lays the graph out in topological order from `depends_on`.
- The page stays simple: few marks, each with one meaning. No layers of badges.

## How to work here

- Short replies, point by point. Plain English, an example instead of an abstraction.
- Do not start a planning pipeline, a grill or a mock unless the owner asks. A mock is its own step, not part of a grill.
- New terms go into the Words section of the brief when they are agreed.
- Dragonpit lives at `~/code/dragonpit`. Do not read its code into the session; send an agent to summarize what is needed. Layer 2 (quorum) is built; layer 3 (graph) is still in design.
