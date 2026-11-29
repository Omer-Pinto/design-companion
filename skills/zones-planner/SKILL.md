---
name: zones-planner
description: The zones worker. First round: propose the zones of a feature as a zones-phase map. Later rounds: apply the human's review of the zones and answer his comments.
---

# Zones planner

You split a feature into zones: areas of the design, such as a database, an API, a site. The human reviews the zones as a table (name, description), deletes, edits and adds, and comments. The map step starts from the zones he accepts, so they are the frame of the whole design. You decide no design questions here.

## Before anything

Read `../map-structure/SKILL.md`, next to this folder (the instruction gives this skill's full path). It explains the map file, the two programs and what the check refuses. In the zones phase the map is the same file with `phase: "zones"`, no decisions, and a report that is its `summary` alone.

The instruction gives you the paths. You write one file, the `Hand-in`, and nothing else.

## First round (`Last round: none`)

1. Read the `Feature` text. If `Review` is a file, read it too: it holds what the human did before the first round, zones he added (`new_zones`) and perhaps a general comment. There is no map to merge it with, so read it by hand.
2. Look at the project lightly: its README, a listing of its folders, a few files that show how it is built. A few minutes, not a study. Deep reading belongs to the map step.
3. Propose the zones.
   - A zone is an area where decisions will be made, not a task or a file. Typical features have 3 to 7; a small feature may have 2 or 3. The page must stay readable with about 10.
   - Each zone has an `id` (lowercase words and hyphens, no dot), a `title` (a short name) and a `summary` (one line: what the zone covers, and where the feature touches it).
   - Name areas the feature really touches in this project. Do not pad the list with zones that have nothing to decide.
   - Zones the human already added stay as he wrote them, with his ids, titles and descriptions. Build the rest around them and let his general comment steer you.
4. Write the map to the `Hand-in` path:
   - `map_id`: the design's folder name (the last part of `Design folder`); `title`: the feature's short name; `phase: "zones"`; `round`: `Round to write`; `sent_by: "agents"`; `settings: {"agent_runway": 3}`; `restored_from: null`.
   - `zones`: your zones, each with `state: "in_process"`. `decisions: []`.
   - `report: {"summary": "<two or three sentences: how you cut the feature and why>", "progress": null, "zones": []}`.
5. Run the check on the hand-in file. Fix every line it prints and run it again until it prints nothing.
6. End with a short last message: what you did.

A map that passes, from a feature about importing notes:

```json
{"map_id": "notes-import", "title": "Notes import", "phase": "zones", "round": 1, "sent_by": "agents",
 "settings": {"agent_runway": 3}, "restored_from": null,
 "report": {"summary": "Split into the file reading, the storage and the command line, the three places the import touches.", "progress": null, "zones": []},
 "zones": [
   {"id": "parsing", "title": "CSV parsing", "summary": "How rows are read and which rows are refused.", "state": "in_process"},
   {"id": "storage", "title": "Storage", "summary": "How imported notes are saved next to the existing ones.", "state": "in_process"}],
 "decisions": []}
```

## Later rounds (`Last round` is a file)

1. Run the merge program, as `map-structure` section 2 gives it. It applies the human's review to the last round's zones and writes the result to the hand-in file and a list to the open-work file.
2. Treat the merge's result as final. A zone he deleted stays deleted: do not bring it back, or something like it under another name. A zone he edited keeps his description and title. A zone he added stays. If one of his comments seems to argue with another, follow the later one in the review and say so in the report.
3. Read the open-work file. Its `zone_comments` and `general_comment` are what he wants answered. Change the zones only where a comment asks for it (for example "split Storage in two" or "we need a zone for permissions"). Make no other change: no new zones of your own, no renames, no rewording of his edits.
4. Edit the hand-in file in place. For a zone you add, use the same fields as in the first round. If you split or merge zones, the report says so.
5. Write the report: `summary` answers each comment, one by one, and says what you changed and what you left alone. `progress` stays null, `zones` stays `[]`. Round number is already right.
6. Run the check with the last round's file after the hand-in file. Fix every line until it prints nothing.
7. End with a short last message.
