# How a worker is called

This page is the agreement between the round engine (`src/design_companion/rounds/`) and the five skills. Both sides are written against it. Change it and both change.

## The skills

Each skill is one folder here with a `SKILL.md`: `map-structure`, `zones-planner`, `map-start`, `map-round`, `task-breakdown`. They stay in this repository. Nothing is installed in the picked project or in the personal skills folder.

The application's folder (the repository root) is a Claude Code plugin folder, named `design-companion` (`.claude-plugin/plugin.json`). Every call is started with it (`--plugin-dir`), so the five skills are real skills of the session, named `design-companion:<name>`. The instruction names the skill to invoke and tells the worker to load it with the Skill tool before anything else. A continued session can invoke any skill, so a map worker that started with `map-start` is given `map-round` the same way.

Every call also skips all permission checks (`--dangerously-skip-permissions`), because a session with no terminal cannot ask. The worker is told so, in the opening lines below.

| Step | Round | Skill named in the instruction |
|---|---|---|
| zones | every round | `zones-planner` |
| map | the first | `map-start` |
| map | every later one | `map-round` |
| tasks | every round | `task-breakdown` |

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
- `Check`: the command that checks a map file. The worker adds the file, and after it the last round's file when there is one.
- `Merge`: the command of the merge program. The worker adds: last round, review, hand-in file, open-work file.

After these lines the engine may add free text: the fault lines of a round that was sent back, or the note that the worker was cut off and must do the round again.

## What the worker leaves behind

- The hand-in file, complete, and nothing else that counts. The engine takes it, checks it, gives it its round number and stores it. The worker never writes a `round-*` file.
- For zones and map the hand-in file is a map as `docs/design-brief.md` describes it, with `round` equal to `Round to write`.
- For tasks the hand-in file is the task breakdown; its shape is the task-breakdown skill's to define.
- The code analysis of map start goes in `<design folder>/analysis/`, as plain files.
- The worker's last message is short: what it did in the round, in a few lines. The human does not read it; the map's report is where he reads.

## What the engine does with the hand-in file

- Zones and map: the map class checks it (types and the eleven rules), then it is compared with the last round. Faults go back to the same worker, up to two times, then the round is published as failed with its faults.
- Tasks: it must be a JSON object. The skill's own check, if it has one, is the worker's to run.
- No hand-in file when the call ends: the round is stopped, the review stays, the next Run Round runs it again on the same session.
