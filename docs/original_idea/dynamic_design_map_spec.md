# Dynamic Design Map — UI Product Specification

## Purpose
A visual workspace for designing a **local feature or product change** together with coding agents. It is not UML, a complete system architecture diagram, a ticket list, or an orchestration graph.

The graph coordinates the design process; the map represents the system being designed.

The human must be able to understand the current design, see meaningful relationships, let agents continue autonomously where appropriate, and approve, correct, reject, hold back, or revisit design decisions without reading hundreds of lines of prose.

## 1. Map structure

### Level 1 — Zones
A spatial overview of the design areas relevant to this feature. Possible zones include:
- Database
- API
- Server / backend
- Website / UI/UX
- LLM gates / agent skills
- Tech stack decisions
- Deployment
- System architecture
- Other key decisions

This is not a fixed taxonomy. The agent selects relevant areas; zones can be added, renamed, merged, or omitted. Arrange zones spatially, similar in spirit to the hand-drawn map, not as a long vertical list. Show compact status summaries and meaningful cross-zone relationships.

Clicking a zone opens its Level 2 sub-map.

### Level 2 — Decision sub-map
A local decision graph for that zone, not a full-system diagram.
- Prerequisite decisions appear above decisions that depend on them.
- Independent decisions can sit side by side.
- Arrows point from prerequisite to dependent decision.
- Cross-zone dependencies are identified.
- The graph should remain readable as it grows.

The dependency is stored on the dependent node as `depends_on: [prerequisite_ids]`. Visually, the arrow points from the prerequisite (upper) to the dependent (lower).

## 2. Decision nodes

A node must have a short, unambiguous decision statement. It must be precise enough that an implementation agent cannot reasonably interpret it in several incompatible ways. If it cannot be made precise, split the decision or add structured fields; do not hide ambiguity in a long paragraph.

Minimum visible content: decision statement, status, pivotal/ordinary kind. Details are available on selection.

### Pivotal and ordinary
- Pivotal means broad design significance; it does **not** mean a human must decide.
- Ordinary means a narrower decision.
- Either can be decided by an agent or human.
- A pivotal decision can be unresolved and require human input, but pivotal status alone does not automatically create a question.
- Ordinary decisions may also need review depending on process and slackness.

The dependency structure determines graph order. Pivotal decisions will often be high in the graph because they establish constraints, but do not impose an artificial hierarchy unrelated to dependencies.

## 3. States and visual language
- **Green:** approved / settled.
- **White:** new or pending human review.
- **Light green:** previously approved, but affected by a change and requiring re-evaluation.
- **Purple:** an unresolved design fork represented as a temporary compound decision, usually with alternatives and a recommendation.
- **Red:** rejected by the human.

Purple is not a generic marker for an unexpanded area. It represents a meaningful unresolved choice. Once resolved, it can be replaced by the chosen decision and its follow-on design.

Do not turn every node into a human question. The human interacts with meaningful forks, not the entire decision inventory.

## 4. Dependencies and change impact
There is one dependency meaning initially: a decision depends on its prerequisites. This creates a transitive dependency relation. Do not add multiple edge types casually.

When a decision changes:
1. The agent evaluates dependent decisions.
2. It decides which can remain unchanged and which need adjustment.
3. Previously approved affected nodes become light green.
4. The agent proposes concrete changes and explains why.
5. The human reviews the resulting design changes, not a giant checklist of every theoretically affected node.

The map communicates the scope of impact. It must not force the human to reread 58 unchanged nodes because 7 decisions changed.

Invalidation is not deletion. Affected nodes remain in the graph until explicitly changed, replaced, or removed as part of an approved design update. The agent must not silently rewrite approved decisions; it proposes changes for human review.

## 5. Human interaction
The human can:
- Open a zone and inspect its decision sub-map.
- Select a node and inspect its details, dependencies, and structured information.
- Approve as-is; approve with correction/comment; reject with reason.
- Resolve a purple compound decision by selecting or editing an option.
- Review proposed changes caused by an upstream change.
- Hold back a proposal or ask the agent to revise it.
- Take and restore snapshots.

The UI produces structured feedback/fixes against the map. The review loop can take multiple turns. Preserve the map and clearly show proposed changes throughout.

## 6. Snapshots
Snapshots restore a previous overall map state when a design direction has gone badly. This is not fine-grained Git history. Do not preserve every rejected subtree or every intermediate deliberation as permanent prose. A snapshot captures the map data and its state at a meaningful point.

## 7. Starting JSON shape
The JSON is the source of truth; the HTML is a view/editor.

```json
{
  "map_id": "feature-design-001",
  "title": "Feature design",
  "zones": [
    {"id": "database", "title": "Database", "position": {"x": 0, "y": 0},
     "decision_ids": ["db-choice", "db-schema"]}
  ],
  "decisions": [
    {"id": "db-choice", "zone_id": "database", "kind": "pivotal",
     "status": "approved",
     "statement": "Use PostgreSQL as the primary relational database.",
     "depends_on": [], "details": {}},
    {"id": "db-schema", "zone_id": "database", "kind": "ordinary",
     "status": "pending",
     "statement": "Store graph runs and node runs in separate tables.",
     "depends_on": ["db-choice"], "details": {}}
  ],
  "snapshots": []
}
```

This is a starting shape, not a finalized contract. Purple compound decision fields, proposed changes, human review payloads, and snapshot mechanics still need validation.

Data rules:
- IDs are stable.
- `depends_on` belongs to the dependent node.
- Visual arrows run prerequisite → dependent.
- Status is explicit data, not inferred from color.
- Zone placement is presentation data; dependencies are design data.
- Do not store long deliberation transcripts in nodes.
- Do not duplicate a decision in multiple zones; use references if needed.

## 8. UI requirements
**Level 1:** spatial zone map; clear boundaries and titles; compact status; meaningful cross-zone links; click to open Level 2.

**Level 2:** central decision graph; prerequisites above dependents; independent nodes side by side; readable labels and states; cross-zone dependency indicators; selected-node details/review panel; route back to whole map.

**General:** generic rendering driven by JSON, not hardcoded examples; keep JSON and view synchronized; provide JSON inspection/editing for debugging; avoid forcing the human to read all node details to understand a change.

## Non-goals
- UML or a complete system architecture poster.
- A diagram of every class, service, endpoint, or table.
- A ticket tracker or transcript viewer.
- Fine-grained version control for every node.
- The Dragonpit orchestration graph.
