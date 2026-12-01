# How a worker is called

This page is the agreement between the round engine (`src/design_companion/rounds/`) and the six skills. Both sides are written against it. Change it and both change.

## The skills

Each skill is one folder here with a `SKILL.md`: `map-structure`, `zones-planner`, `map-start`, `map-round`, `task-breakdown`, `task-review`. They stay in this repository. Nothing is installed in the picked project or in the personal skills folder.

The application's folder (the repository root) is a Claude Code plugin folder, named `design-companion` (`.claude-plugin/plugin.json`). Every call is started with it (`--plugin-dir`), so the six skills are real skills of the session, named `design-companion:<name>`. The instruction names the skill to invoke and tells the worker to load it with the Skill tool before anything else. A continued session can invoke any skill, so a map worker that started with `map-start` is given `map-round` the same way.

Every call also skips all permission checks (`--dangerously-skip-permissions`), because a session with no terminal cannot ask. The worker is told so, in the opening lines below.

| Step | Round | Skill named in the instruction |
|---|---|---|
| zones | every round | `zones-planner` |
| map | the first | `map-start` |
| map | every later one | `map-round` |
| tasks | every round | `task-breakdown` (the builder) |
| tasks | after the builder, every pass | `task-review` (the reviewer) |

The three map and zones skills tell the worker to load `design-companion:map-structure` too. It is the technical one: the map's elements, the rules, the two programs.

## What the engine tells the worker, every round

One instruction text. It opens with the lines that say the worker runs with all permissions, that it uses them only to help the owner reach a sound design with real engineering depth and care for the small details, and that it writes only inside the design folder. Then one line telling the worker to load the skill of the `Skill` line with the Skill tool first and follow it. Then these lines, always in this order, each on its own line as `Name: value`:

- `Skill`: the skill to invoke, as `design-companion:<name>`.
- `Project`: the picked project folder. It is also the folder the call runs in.
- `Design folder`: `<project>/.design-companion/<design>/`. The worker writes only inside it.
- `Feature`: full path of the idea text.
- `Round to write`: the number of the round being made.
- `Last round`: full path of the latest round file of this step, or `none`.
- `Review`: full path of the human's review of that round (the reply JSON), or `none`. Before the first zones round it may be the human's first notes: zones he added and a general comment.
- `Start from`: full path of the accepted result of the step before (the accepted zones for the map step, the accepted map for the tasks step), or `none`.
- `Hand in`: full path of the one file the worker must write: `<design folder>/<step>/incoming.json`.
- `Open work`: full path where the merge program's list goes: `<design folder>/<step>/open-work.json`.
- `Check`: the command that checks a map file. The worker adds the file, and after it the last round's file when there is one. The zones worker also adds the review file when there is one: it tells the check which zone names and descriptions are the human's.
- `Merge`: the command of the merge program. The worker adds: last round, review, hand-in file, open-work file.
- `Limits`: full path of the limits file, `skills/limits.json` of this repository. It holds every limit on what a worker writes (`skills/LIMITS.md` says what each key is). The worker reads it before it writes; the engine and the check program read it again at every check, so a changed number holds from the next check on.

After these lines the engine may add free text: the fault lines of a round that was sent back, or the note that the worker was cut off and must do the round again.

## What the worker leaves behind

- The hand-in file, complete, and nothing else that counts. The engine takes it, checks it, gives it its round number and stores it. The worker never writes a `round-*` file.
- For zones and map the hand-in file is a map as `docs/design-brief.md` describes it, with `round` equal to `Round to write`.
- For tasks the hand-in file is the task breakdown; its shape is the task-breakdown skill's to define.
- The code analysis of map start goes in `<design folder>/analysis/`, as plain files.
- The worker's last message is short: what it did in the round, in a few lines. The human does not read it; the map's report is where he reads, and on the site that is the list of changes (`report.points`).

## What the engine does with the hand-in file

- Zones and map: the map class checks it (types and the eleven rules), then it is compared with the last round, and held to the two limits in the settings of the review it answers (the most new decisions, the zones open for new decisions). A map-step hand-in must also carry its list of changes (`report.points`, at least one point, and short: the three numbers of the limits file's `points` section); what the list says is the worker's to get right, the engine does not check it. Every text of a map-step hand-in that the human reads and that was written in this round is held to its length (the table in the map-structure skill). A zones-step hand-in carries the same list, held the same way, in every round after the first (the first has no last round to answer). Its texts are short: `report.summary` as the map's, and the worker's own zone names and zone descriptions within the two numbers of the limits file's `zones` section. No limit's number is written in the code or in a skill's text. A limits file that cannot be used (missing, not JSON, a missing key, a value that is not a positive whole number) is never "no limit": no round starts, and a check that meets it prints the one line `the limits file <path> cannot be read: <what is wrong>`. A name or a description that the human wrote (it is in the review, or in his notes before the first round) is never held to that, and neither is one that did not change since the last good round. Faults go back to the same worker, up to two times, then the round is published as failed with its faults.
- Tasks: it must be a JSON object. The skill's own check, if it has one, is the worker's to run.
- No hand-in file when the call ends: the round is stopped, the review stays, the next Run Round runs it again on the same session.

## The task breakdown: two agents

The tasks step is the work of two agents, each a session of its own (`docs/application-brief.md`, D5 and D6).

| Agent | Skill | Reads | Writes |
|---|---|---|---|
| builder | `task-breakdown` | the accepted map, the human's review, the reviewer's verdict when there is one | the plan: `<design folder>/tasks/incoming.json` |
| reviewer | `task-review` | the accepted map and the builder's plan | the verdict: `<design folder>/tasks/verdict.json` |

One run of the step, in order: the builder writes the plan; the reviewer writes its verdict; if the verdict asks for fixes, the builder is called again on its own session with one more line, `Verdict: <path>`, and the reviewer then reviews again. Fixes go back at most two times. Then the engine stores the plan and the last verdict together as the round, whatever the verdict says.

The reviewer's instruction has the same opening lines and these named lines: `Skill`, `Project`, `Design folder`, `Start from` (the accepted map), `Plan` (the builder's hand-in file), `Last verdict` (its own verdict of the pass before, or `none`), `Review` (the human's review the builder was given for this run: the same file as the builder's `Review` line, or `none`), `Plan before` (the last good tasks round, the plan the human's comment is about, or `none`), `Hand in` (the verdict file), `Limits` (the limits file, as the builder's). The reviewer writes nothing else and never edits the plan. When the human sent a comment, the reviewer also checks that every ask of it was carried out; an ask that was not is a plan fault, so the builder gets it back by itself.

The verdict file is one JSON object:

```json
{
  "verdict": "good",
  "summary": "Two plain sentences for the human: is every decision covered, is the plan right.",
  "decisions": [
    { "decision": "import-empty-title", "claimed": "full", "found": "part", "note": "No task counts the skipped rows, which the decision asks for." }
  ],
  "plan_faults": [
    { "where": "T4", "fault": "It runs before T2, whose table it needs.", "fix": "Move T4 after T2." }
  ],
  "fixed": [ "T7 now covers import-report in full." ]
}
```

- `verdict`: `"good"` or `"fix"`. `"fix"` when at least one decision or plan fault needs the builder.
- `decisions`: one entry for every decision of the map that is not rejected. `claimed` is what the plan says (`"full"`, `"part"`, or `"none"` when no task names it), `found` is what the reviewer finds. `note` is empty when they agree and nothing is to say.
- `plan_faults`: what is wrong with the plan itself. Empty when nothing is.
- `fixed`: on a second or third pass, what the builder fixed since the last verdict. Empty on the first.

The engine checks the verdict file with the `Verdict` class (`src/design_companion/model/verdict.py`), as it checks a map with the map's class. A verdict file that fails the check is asked for once more, on the reviewer's own session, with one added line saying why. If the second one cannot be used either, the plan is stored with `review: null`.

The round the engine stores for the tasks step is the builder's plan object with one more field, `review`: the verdict object plus `passes` (how many times fixes went back: 0, 1 or 2).

## The design's log

The engine writes one line per event to `<design folder>/log.jsonl`, each a JSON object `{"at": "<ISO time>", "step": "zones" | "map" | "tasks" | null, "text": "..."}`. The text is one plain sentence for the human, for example `Map round 4 started`, `Map round 4 arrived`, `Map round 5 failed its checks and went back by itself (1 of 2)`, `Map round 5 is shown as failed`, `Map round 5 was stopped`, `Map round 5 run again`, `The server picked map round 5 up after a restart`, `Zones accepted`, `Task breakdown reopened`, `The reviewer started`, `The reviewer asks for fixes: 2 decisions, 1 plan fault`. The server serves it at `GET /api/designs/{design}/log` as `{"lines": [...]}`, oldest first.
