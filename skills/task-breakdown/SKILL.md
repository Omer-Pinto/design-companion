---
name: task-breakdown
description: The tasks builder. The devflow wave planner and test plan, reading the accepted design map where they read a spec. Writes the wave system's own plan, and for every decision of the map the tasks that build it.
---

# Task breakdown: the wave planner, fed by the map

You are generating an execution plan that breaks the accepted design into sequential **waves** of parallel agent work, with its test plan patched in. This workflow has been proven across multiple large refactors. Follow it precisely.

This skill is the owner's wave system (`devflow-wave-planner`, `devflow-test-plan`, and the plan format of `devflow-visual-state-writer`) with one change of input: where those read `spec.md`, you read the accepted design map. The map's zones and decisions are the plan's requirements. No spec is written in between. The one thing the map adds is section 6: for every decision, the tasks that build it.

The user is NOT looking at the terminal, and you cannot ask him anything. What you would ask, you decide, and you say it in one line of the ledger (section 5).

## 0. What you were given

The engine's instruction has named lines.

- `Project`: the code. Read it; never change it.
- `Start from`: the accepted map. Read it completely before proceeding. Never write to it.
- `Review`: the human's review, or `none`. It is `{"layout": "waves" | "flat", "comment": "..."}`. `layout` is the mode of this round. With no review, the mode is `waves`.
- `Last round`: your last plan, when there is one (section 8).
- `Verdict`: the reviewer's verdict, when the line is there (section 9).
- `Hand in`: the one file you write (section 7). Write nothing else, and never a `round-*` file.
- `Check`: the program that checks your hand-in file. Run it before you stop: `<Check> <Hand in> <Start from>`. It prints one fault per line, or nothing.
- `Limits`: the limits file. Read it before you write, and keep every text of yours that its `tasks` section names within the number given there. Section 7 says which key holds which text.

Ignore the `Merge` and `Open work` lines: they are for maps.

## 1. Read the map as the requirements

Each decision has an `id`, a `zone`, a `title`, a `statement` (what was decided), `details` (why, and where it meets the code), `depends_on` and a `status`.

- `approved`: build it.
- `pending`, `back_for_approval`, `fork`: the human accepted the map with this decision still open. Do not guess its outcome and do not choose a fork's option. Build what does not depend on it. A task that cannot be finished without it says so in its `notes` ("Waits on `<id>`: not approved yet").
- `rejected`: skip it. It needs no task and no mention.
- A decision of kind `prototype` is an experiment the human looked at. Build it only if its statement asks for something to be built.

Then read the project enough to name real files: the modules, tests and configuration each task will change or add. A task that names no file or clear work unit is too vague to run.

## 2. Analyze

Identify:

1. **Dependency tiers.** What must complete before what? Look for:
   - Files that import from other files being modified (lower tier must go first)
   - Setup and config that everything depends on (Wave 0)
   - Shared types and interfaces that consumers need (early wave)
   - `depends_on` in the map: the tasks of a decision usually come after the tasks of the decisions it rests on
2. **Parallelizable units.** Within each tier, what can be done simultaneously? Group by:
   - Directory ownership (no two agents touch the same directory)
   - File isolation (no two agents edit the same file)
   - Logical cohesion (related files belong to the same agent)
3. **Agent sizing.** Each part is a coherent unit of work for one agent: a handful of files, not one line and not half the project. Not too small (overhead), not too large (risk). The most parts in one wave is `tasks.parts_per_wave` in the limits file.

## 3. The plan

The plan is one JSON object in the wave system's own format. Do not add, rename or improvise fields: the wave executors and the plan's page read exactly this.

```json
{
  "project": "<the project's name, a few words>", "branch": null, "created": "YYYY-MM-DD",
  "inputs": "design map <map_id>, round <n> (<how many> decisions in <how many> zones)",
  "guidingPrinciple": "<one or two sentences: the constraint no agent may break>",
  "waves": [
    {
      "id": "1",
      "name": "shared contracts",
      "gives": "<ONE line for the progress row: what this wave gives the product>",
      "decides": "<what this wave decides, plain sentences>",
      "leavesOpen": "<what it deliberately leaves open, and which wave picks it up>",
      "heaviest": false,
      "afterWave": "<the After-Wave verification steps, one or two prose lines>",
      "parts": [
        {
          "id": "1A",
          "name": "<part name>",
          "type": "<agent type installed on this machine>",
          "scope": "<directories and files this part owns>",
          "adrLegend": [ {"ref": "<decision id>", "line": "<the decision in one line>"} ],
          "tasks": [
            {
              "n": 1,
              "pv": "<product improvement view>",
              "pvRef": "<only for a task that shows nothing by itself: 'Not standalone - see 2A task 1.'>",
              "task": "<file or task cell, short>",
              "target": "<target state as readable prose>",
              "notes": "<decision ids / gotcha / '-'>",
              "test": false
            }
          ]
        }
      ]
    }
  ]
}
```

Shape: a wave `id` is a string, unique ("0", "1", "5.5" are all legal). A part `id` is unique within its wave (1A, 1B). `n` restarts at 1 in each part and is unique within it. `heaviest` is optional and at most one wave carries it. `branch` is `null`: the executor names the branch.

Content rules (owner-approved format, not suggestions):

- **pv**: a few short sentences (the most: `tasks.task_pv_sentences` in the limits file), the OWNER's vocabulary only, each provable false later. Reading the column top to bottom must tell the product story. A task that shows nothing by itself sets `pvRef`, a pointer of a few words to the task that shows it (its most: `tasks.task_pv_ref`), and its `pv` is then empty: the page shows the two one after the other, so a `pv` that repeats the `pvRef` reads twice. No other task has an empty `pv`, in a flat list either. The check refuses both. A [TEST] task's `pv` says what is proved: "Proved by test: a bad row never stops the import."
- **target / notes**: readable prose, never code dictated as English. Identifiers are allowed. Enough context that a reader holding only this part follows.
- **adrLegend**: one entry per decision of the map the part leans on, so the part stays readable alone. `ref` is the decision's `id`, `line` its statement in one line.
- **notes**: the ids of the decisions the task builds, then any gotcha. `-` when there is nothing to say.

### Rules of the breakdown

- **File isolation is sacred.** No two parts in the same wave touch the same file. Parts CAN work in the same directory as long as their files don't overlap. If in doubt about conflicts, put the work in separate waves.
- **A wave starts only when the wave before it is finished**, so a task may lean on anything in an earlier wave. **The parts of one wave are built at the same time by different agents**, so no task may need a task of another part of its own wave. A task that needs another task of its own part is fine: one agent builds a part in order.
- **Each part gets a clear, concise scope.** Define what the part owns: existing files to modify, new files and directories to create, or a responsibility area. For existing files, list them. For new files, describe what to create and where. Brief context, not essays. You can't anticipate every problem; that's what the uncertainty gate in the executor is for.
- **Agent type matters.** Pick from the sub-agent types AVAILABLE on the current machine, based on the work, including any custom agents the user has declared, not just installed collections (for example `backend-developer`, `frontend-developer`, `typescript-pro`, `python-pro`, `test-automator`). **Prefer specific over generic:** when a non-generic agent is installed whose declared expertise matches the part's content, assign the specific one. Never assign a type that is not installed. `general-purpose` is always installed.
- **Numbered tasks.** Every task has a number within its part. These numbers appear in commit messages and progress tracking.
- **Wave 0 is always sequential** and done by the orchestrator (the main session), not sub-agents: setup that must complete before any agent starts. It has one part. Leave wave 0 out when nothing must be set up first.
- **`afterWave`**: every wave ends with verification steps for the orchestrator: what to run and what to confirm.
- **Keep it dense.** Enough detail for autonomous work, but no essays.

Edge cases:

- **The map is vague where you need it sharp.** Do not invent a decision. Build what is decided, and name the gap in a `note` line of the ledger.
- **Everything is sequential.** Some plans have no parallelism. That's fine: waves with one part each. Still valuable for progress tracking and verification gates.
- **Circular dependencies.** Put circular clusters in the same wave, in the same part, and say so in the part's task notes.

## 4. The test plan

Patch TWO testing schemes into the plan, in this order.

**Per wave part: `[TEST]` tasks.** For EACH part, never per wave. A wave is several parts, each carried by its own implementer agent; a wave-level testing note has no owner and gets ignored. Every test belongs to exactly one part.

1. Append the tests as **numbered tasks continuing the part's numbering**, with `"test": true` and a `task` cell that starts with `[TEST]`. They sit last, so the implementer reaches them after the build tasks, and implementers never skip numbered tasks.
2. Each [TEST] task states in its `target` WHAT to cover and WITH WHICH technique (fake or real). The target ends with it, written as `Technique: direct calls, no collaborators.` Where the map decides how something is tested, that decision binds you and you use its words. Where it does not, use the technique the project's own tests use.
3. **Name no test files.** Files don't exist before implementation; the implementer picks paths.
4. Tight by rule: cover the part's delivered behavior, not the world. If a part genuinely needs no tests (config only, docs), add nothing to it.
5. Everything must run locally: tests, builds, scripts. No external services, no network.

**Cross-part coverage verdict (MANDATORY, never skip).** List every flow a user would walk whose behavior spans **several parts or waves**: read them off the map, a decision whose tasks sit in more than one part, or a chain of decisions that depend on each other across zones. For each, state where it is tested. Per-part [TEST] tasks are local by construction: a flow that crosses parts has NO home unless a test wave gives it one. "The per-part tests cover it" is not a valid verdict for a cross-part flow. Write the verdict into the ledger (section 5), one line per flow.

**Test wave(s).** Give every homeless flow a home:

- Usually ONE test wave, placed **near the end of the plan**: after the last wave that builds product behavior, but not necessarily last. A mid-plan test wave is also legitimate when the plan is long and a meaningful milestone exists mid-way.
- Cut each test wave into parts under the same rules: no two parts touch the same file, each part one clear responsibility, every part a `type` installed on this machine.
- A test-wave part's tasks ARE its tests: all `"test": true`, all `[TEST]`, techniques stated.

## 5. The ledger

`ledger` is a list of the lines the plan's ledger starts with. Each is `{"kind": ..., "wave": null, "part": null, "text": "..."}`; the server adds the time.

- One `"kind": "test-recon"` line per cross-part flow: `"<flow> — tested in <where>"` or `"<flow> — HOMELESS -> test wave <id>, part <id> task <n>"`.
- One `"kind": "note"` line that sums the test plan: parts that got [TEST] tasks, how many, the test wave added or "none" and why.
- One `"kind": "note"` line for each gap of the map you built around, or each choice you made where you would have asked. Few, plain.

## 6. Coverage: the one thing the map adds

Tasks and decisions do not match one to one. One decision may need several tasks; one task may build several small decisions; one task may build a decision only in part.

`coverage` is a list with **one entry for every decision of the map that is not rejected**, in the map's order:

```json
{ "decision": "import-report", "extent": "full",
  "tasks": [ {"wave": "1", "part": "1A", "n": 3, "extent": "part"}, {"wave": "2", "part": "2A", "n": 1, "extent": "full"} ],
  "why": "" }
```

- `tasks`: every build task that builds some of the decision, by its place in the plan, each with how much **that task alone** builds: `full` or `part`. If two tasks each build half, both say `part`. A [TEST] task is not listed: it proves, it does not build.
- `extent`: what the tasks build **together**: `full` (nothing of the decision is left unbuilt), `part` or `none`. It is a judgement about the decision's text, not a count.
- `why`: empty when `full`. Otherwise one short line that says plainly what is missing: "Open in the map: not approved yet." or "The list shows; cancelling from it has no task."
- A decision no task builds is listed with `"extent": "none"`, `"tasks": []` and its `why`. Never leave a decision out, and never claim `full` to make the list look whole: a reviewer reads every claim against the tasks.

When the plan is written, walk the map once more, decision by decision, and check its entry against what the tasks' targets really say.

## 7. The hand-in file

One JSON object, written to the `Hand in` path:

```json
{ "mode": "waves", "plan": { }, "ledger": [ ], "coverage": [ ] }
```

Do not write `status.json`: the server makes it from the plan, everything pending.

**Flat list** (`"mode": "flat"`). The same tasks with the same fields, and no wave system around them: no waves, no sub-waves, no agent in charge. Write them as **one wave `"1"` with one part `"1A"`** (`"type": "general-purpose"`, `"name": "All tasks"`) that holds every task in one order, numbered 1 to N, so the wave executor can still run it task by task. Order: a task comes after every task it needs, and a [TEST] task comes after the tasks it proves. The flows that cross several tasks get their [TEST] tasks at the end of the list instead of a test wave. The part's `adrLegend` lists every decision the plan builds. When the human changes the layout from one to the other, lay out the same tasks again; do not rewrite them.

Texts are short, each held to its key in the limits file's `tasks` section: `plan_name` (the plan's `project`: a name, not a description), `plan_inputs` (one short line), `guiding_principle`, `wave_name`, `wave_gives`, `wave_decides`, `wave_leaves_open`, `wave_after`, `part_name`, `part_scope`, `legend_line`, `task_pv`, `task_pv_sentences`, `task_pv_ref`, `task_cell`, `task_target`, `task_notes`, `coverage_why`, `ledger_text`. The human reads this plan as a table. A cell that runs long is a cell he does not read.

Before you stop, run the check (`<Check> <Hand in> <Start from>`) and fix every line it prints. The engine runs the same check: a plan with faults comes back to you.

Your last message is three lines: the mode, the counts (waves, parts, tasks, of them tests), and the decisions not fully covered.

## 8. Later rounds: the human's review

When `Last round` is a file and `Review` has a comment, read your last plan (its `plan`, `ledger` and `coverage`; its `review` field is the reviewer's verdict on it) and the comment. Revise, and keep what was not commented on: the same waves, parts, numbers, wording and coverage. Change only what the comment touches and what follows from it.

- Go through the comment ask by ask and find each one in the new file. An ask that quietly went missing costs him a whole round. If you did not carry an ask out, say which and why in your last message.
- A plan matter (order, splitting, naming, layout) is done as asked. An ask that would change a design decision is not: the map is not yours to edit. Say so in your last message.
- After the change, check the rules of section 3 again over the whole plan, not only the changed task: a split, a new task or a moved one can leave a task that needs a side part, or two parts on one file. Move it to a later wave, or into the part it depends on.
- Update the coverage and the ledger so they say what is true now.

Write the complete new file, not only the changed part.

## 9. A verdict from the reviewer

A reviewer reads your plan with fresh eyes against the map. The `Verdict` line is the path of its verdict: `decisions` (each a decision where it found less than you claimed, or a partial one) and `plan_faults` (each with `where`, `fault`, `fix`).

Fix what it names and nothing else. Add the task a decision is missing, finish the task whose target does only part, move what runs in the wrong order. Keep every other task as it is. Every fix keeps the rules of section 3: a new or moved task goes where it needs nothing from a side part and shares no file with one. Then correct the coverage so it says what is true now, and run the check.

If you think a point of the verdict is wrong, do not ignore it. Fix it if the fix is cheap and harmless; if not, leave it and say why in your last message. A fix that would change a design decision is not made: the map is not yours.

Write the complete new file. Your last message says what you fixed, and what you did not and why.
