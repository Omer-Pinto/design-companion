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
| `map` | `statement` | characters in a decision's `statement` |
| `map` | `details` | characters in `details`, the Why, its code line included |
| `map` | `option` | characters in an option's `text` |
| `map` | `link_reason` | characters in a `depends_why` reason |
| `map` | `change_note` | characters in `from_agents.change_note` |
| `map` | `reply` | characters in `from_agents.reply` |
| `map` | `summary` | characters in `report.summary`, in the zones step too |
| `map` | `progress` | characters in `report.progress` |
| `map` | `zone_sentence` | characters in a zone entry's `summary` in the report |
| `map` | `removed_why` | characters in a removed entry's `why` |
| `zones` | `title` | characters in a zone's name, when the agent wrote it |
| `zones` | `summary` | characters in a zone's description, when the agent wrote it |
| `tasks` | | the task breakdown's texts |
