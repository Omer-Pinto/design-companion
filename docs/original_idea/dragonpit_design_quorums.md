# Dragonpit — Design Graph and Multiple Quorums

## Purpose
Dragonpit runs the human–agent design process around the Dynamic Design Map JSON. The map is the design artifact; Dragonpit coordinates agents and human review around it.

## 1. Design quorum owns the map

### Inputs
- Human brief / idea.
- Selected design buckets (predefined plus permitted ad-hoc buckets).
- Slackness / autonomy level.

Buckets are cross-system design areas, not a mandate to fill every area. The first quorum selects relevant buckets and proposes the Level 1 zones.

Slackness is a small autonomy setting, initially 1–5:
- Low: ask the human more often; be conservative.
- High: make more decisions autonomously, including decisions that may later need correction.
- It does not guarantee correctness.

### Design generation
Create a useful map early, with enough depth to show the likely design—not one node at a time after a long interview. The map may contain settled decisions, agent-made ordinary decisions, pivotal decisions, and purple compound decisions for meaningful unresolved forks.

The initial map is a proposal, not a claim that every detail is correct.

### Human review loop
The human reviews the map through the UI: approve, correct, reject, resolve purple choices, request clarification, or hold back proposals. The UI creates structured feedback/fixes against the map. The loop can take many turns; the quorum applies the feedback, updates the map, and presents the result for review.

When a decision changes, the design quorum evaluates dependent decisions. Previously approved affected nodes become light green and require re-evaluation. The agent proposes concrete changes; the human reviews those changes rather than rereading every node.

## 2. Task breakdown quorum is separate and downstream

It consumes the approved design map and creates an implementation task breakdown organized into waves.

Inside this quorum:
- One agent proposes the task breakdown / waves.
- A second agent reviews whether the proposed plan actually implements the map.
- The reviewer checks coverage, omissions, contradictions, and tasks that do not follow from the design.

**The task breakdown quorum does not send its output back to the design quorum.** It does not own or revise the design map. Its output is the implementation plan, and its review checks that plan against the map.

If the plan reveals a genuine design gap, that is a finding for the human to decide how to handle; it is not an automatic feedback channel that rewrites the map.

## 3. Responsibility boundaries

| Responsibility | Owner |
|---|---|
| Select relevant buckets and propose zones | Design quorum |
| Create and update decision map | Design quorum |
| Evaluate dependencies after design change | Design quorum |
| Present forks and proposed design changes | Design quorum + map UI |
| Approve / correct / reject design | Human through map UI |
| Break approved map into tasks and waves | Task breakdown quorum |
| Check that waves match the map | Plan-review agent in task breakdown quorum |
| Implement tasks | Implementation agents / execution process |

## 4. Data passed to task breakdown
The design quorum produces the map JSON and approval state. The task breakdown quorum consumes a stable approved map representation:
- Zone and decision IDs.
- Decision statements and relevant structured details.
- Dependencies.
- Constraints and implementation notes.
- Approval state / snapshot identifier.

It should not need deliberation transcripts or infer requirements from hidden discussion history. Task breakdown output should reference map decision IDs so the reviewer can check traceability.

## 5. Open questions
- Exact schema for purple compound decisions and options.
- Exact shape of structured human fixes and multi-turn review responses.
- Whole-map approval versus partial approval for task breakdown.
- How the design quorum reports a required change to an approved decision.
- Snapshot naming and restore behavior.
- Exact slackness scale semantics and defaults.
- Which buckets are predefined and who can authorize an ad-hoc bucket.

These are open questions, not settled requirements.
