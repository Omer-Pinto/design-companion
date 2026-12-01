# The limits file

`limits.json`, beside this file, holds every limit on what an agent writes. A number lives there and nowhere else: not in the code, not in a skill's text.

- **Who reads it.** The agent, before it writes (the instruction's `Limits` line gives the full path). The check program and the engine, at every check of a hand-in.
- **When a change takes effect.** At the next check. No restart. A text the last good round already held is never judged again, so a lower number does not fault old text.
- **What a number is.** A positive whole number. A section may be empty and may gain keys. A key that starts with `_` is a note and is not read.
- **A broken file.** No round starts, and the site says why. If it breaks while a round runs, the check prints one line, `the limits file ... cannot be read: ...`, naming the file and the key. A broken file never means "no limit".

| Section | Key | What it is the most of |
|---|---|---|
| `points` | `most_points` | points in the list of changes (`report.points`) |
| `points` | `most_sub_points` | sub-points under one point |
| `points` | `most_characters` | characters in a point or a sub-point |
| `map` | `map_title` | characters in the map's own `title`, in the zones step too |
| `map` | `title` | characters in a decision's `title` |
| `map` | `statement` | characters in a decision's `statement`, and in the `statement` of a removed entry |
| `map` | `details` | characters in `details`, the Why, its code line included |
| `map` | `option` | characters in an option's `text` |
| `map` | `link_reason` | characters in a `depends_why` reason |
| `map` | `change_note` | characters in `from_agents.change_note` |
| `map` | `reply` | characters in `from_agents.reply` |
| `map` | `summary` | characters in `report.summary`, in the zones step too |
| `map` | `progress` | characters in `report.progress` |
| `map` | `zone_sentence` | characters in a zone entry's `summary` in the report |
| `map` | `removed_why` | characters in a removed entry's `why` |
| `zones` | `title` | characters in a zone's name, when the agent wrote it, in the zones step and on the map |
| `zones` | `summary` | characters in a zone's description, when the agent wrote it, in the zones step and on the map |
| `tasks` | `parts_per_wave` | parts in one wave of the plan |
| `tasks` | `plan_name` | characters in the plan's `project`, its name |
| `tasks` | `plan_inputs` | characters in the plan's `inputs` |
| `tasks` | `guiding_principle` | characters in the plan's `guidingPrinciple` |
| `tasks` | `wave_name` | characters in a wave's `name` |
| `tasks` | `wave_gives` | characters in a wave's `gives` |
| `tasks` | `wave_decides` | characters in a wave's `decides` |
| `tasks` | `wave_leaves_open` | characters in a wave's `leavesOpen` |
| `tasks` | `wave_after` | characters in a wave's `afterWave` |
| `tasks` | `part_name` | characters in a part's `name` |
| `tasks` | `part_scope` | characters in a part's `scope` |
| `tasks` | `legend_line` | characters in the `line` of a part's legend entry |
| `tasks` | `task_pv` | characters in a task's `pv`, the product improvement view |
| `tasks` | `task_pv_sentences` | sentences in a task's `pv` |
| `tasks` | `task_pv_ref` | characters in a task's `pvRef` |
| `tasks` | `task_cell` | characters in a task's `task` cell |
| `tasks` | `task_target` | characters in a task's `target` |
| `tasks` | `task_notes` | characters in a task's `notes` |
| `tasks` | `coverage_why` | characters in the `why` of a decision's coverage |
| `tasks` | `ledger_text` | characters in a ledger line's `text` |
| `tasks` | `verdict_summary` | characters in the reviewer's `summary` |
| `tasks` | `verdict_sentences` | sentences in the reviewer's `summary` |
| `tasks` | `verdict_note` | characters in the `note` of a decision in the verdict |
| `tasks` | `verdict_where` | characters in a plan fault's `where` |
| `tasks` | `verdict_fault` | characters in a plan fault's `fault` |
| `tasks` | `verdict_fix` | characters in a plan fault's `fix` |
| `tasks` | `verdict_fixed` | characters in one line of the verdict's `fixed` |
