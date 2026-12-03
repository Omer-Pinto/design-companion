---
name: map-structure
description: Technical manual of the design map, its reply, its eleven rules and the two programs (merge, check) a worker runs every round. Load it before touching a map.
---

# The design map: structure, rules, programs

This is a reference, not a method. It says what the map is made of, what you may do to it, and how the two programs help you. How to design (what to decide, how far to go) is in the phase skill that sent you here.

The map is one JSON file holding the whole design as it stands now. The engine tells you its paths in the instruction lines (`Last round`, `Review`, `Hand in`, `Open work`, `Check`, `Merge`, `Limits`). You write only the hand-in file.

The `Limits` line is the full path of the limits file, a small JSON file. It holds every limit on what you write, each number under a key that says what it limits: `points` (the list of changes), `map` (the texts of a map), `zones` (a zone's name and description), `tasks`. Read it before you write. No number is repeated in the skills: the file is the only place one lives, and the check reads the same file at every run.

## 1. What a round is, in order

First round of a step (`Last round: none`):

1. Write the whole map to the hand-in path.
2. Run the check on it (section 2). Fix every line it prints and run it again until it prints nothing.
3. Finish with a short last message.

Every later round (`Last round` is a file):

1. Run the merge program (section 2). It writes the new map to the hand-in path and a list of open work to the open-work path. It applies the human's marks by fixed rules and copies every other decision exactly. Do not rebuild the map by hand; edit the hand-in file in place.
2. Read the open-work file and do every item in it (section 3).
3. Do the thinking the phase skill asks for: new decisions, rewording, trimming.
4. Write the fresh report (section 7).
5. Run the check with the last round's file after the map (section 2). Fix every line and run it again until it prints nothing.
6. Finish with a short last message.

A map that has not passed the check must not be left as the hand-in. The engine runs the same check, holds a later round to the human's two limits (section 9), and sends a failing round back to you.

## 2. The two programs

Both are commands from the instruction. Use the `Check` and `Merge` lines as they are given and add the arguments below, with full paths. They run from the project folder.

**Merge**, once, first thing in every later round:

```
<Merge command> <last round> <review> <hand-in> <open-work>
```

- Writes two files: the new map (to the hand-in path, overwriting it) and the open-work list. Prints nothing when it works.
- Stays silent and writes nothing when the review does not fit the map, and prints `merge: <reason>` on stderr with exit 1. The review is the human's: do not edit it. Write no hand-in, and say in your last message what the merge said.
- Do not run it twice on the same round: the second run overwrites your edits with a fresh merge. If you must rerun it, redo the open work.
- What it does: round number is last round plus one (it must equal `Round to write`); the settings in the review replace the same settings of the map; every decision comes through exactly as it was, with `from_agents` emptied; `report.summary` and `report.points` are empty and the report has entries only for what the merge itself did (rejections and fork choices, section 7).

Marks it applies:

| The human's mark | What the merge does |
|---|---|
| `approve` | status becomes `approved` (on a fork it is refused unless a `choice` comes with it, then the choice wins) |
| `reject`, also "don't prototype" | the decision is removed from the map and entered in its zone's `removed` list; its zone becomes `in_process`; everything that depends on it, at any depth, is listed as a candidate for removal |
| `keep` | nothing changes on the decision; it and what hangs only under it are not listed as candidates |
| `needs_details` | nothing changes; it is listed in `needs_details` |
| `choice` on a fork | statement becomes the option's text, status `approved`, `options` and `recommended` cleared, id listed as changed in the zone's report |
| `prototype_worked`, `prototype_failed` | nothing changes; listed in `finished_prototypes` |
| zone `rename` | the zone's title changes |
| zone `mark: reopen` | the zone becomes `in_process`; listed in `reopened_zones` |
| zones phase: `delete`, `summary`, `new_zones` | zone removed; description replaced; zone added as `in_process` |
| `settings` | replace the map's settings key by key |

Comments change nothing; they are listed for you.

**Check**, before any round is handed in:

```
<Check command> <hand-in>                          first zones round with no review
<Check command> <hand-in> <start from>             first map round: the accepted zones file
<Check command> <hand-in> <last round> <review>    every later round; in the zones phase add the review whenever there is one, also in the first round
```

The files after the hand-in tell the check whose words a zone's name and description are. The human's are never judged, so give it every file the line above names.

- Prints nothing and exits 0 when the map passes. Otherwise one line per fault, `place: message`, and exit 1.
- The place is a path into the JSON, counted from 0: `decisions.1.depends_on.0` is the first entry of `depends_on` of the second decision in the list; `report.zones.0.added.2` the third added id of the first zone report. A place without a number (`decisions`) is about the list as a whole.
- Faults come from two layers. First the map itself: field types, unknown fields (none are allowed anywhere), and the eleven rules (section 8). Then, with a last round given, the comparison (section 9), which says only what the report fails to name.
- A hand-in in the `design` phase with no point in `report.points` gets `report.points: the list of the round's changes is empty; write at least one point`. The line comes only once the map passes the first layer. A list that would not be scanned in a few seconds gets one line per place that is too long or too many:
  - `report.points: <n> points; the list is at most <most>`
  - `report.points.2.text: <n> characters; a point is one short line, at most <most>`
  - `report.points.0.sub: <n> sub-points; a point holds at most <most>`
  - `report.points.1.sub.0: <n> characters; a sub-point is a few words, at most <most>`

  In every such line `<n>` is what you wrote and `<most>` is the number the check read from the limits file.

  A text longer than its most (section 4, Lengths) gets one line naming the place, the count and the most:
  - `decisions.1.details: <n> characters; the Why is a few lines of one short sentence each and the code line, at most <most>`
  - `decisions.1.details: <n> lines; the Why is a few lines beside the code line, each a bullet on the card, at most <most>`
  - `decisions.1.details.0: <n> characters; a line of the Why is one short sentence, at most <most>` (the last number of the place is the line of the Why, counted from 0)
  - `decisions.1.statement: <n> characters; the statement is one short sentence, at most <most>`
  - `decisions.1.from_agents.reply: <n> characters; the reply is one or two short sentences, at most <most>`
  - `report.summary: <n> characters; the round's summary is one or two short sentences, at most <most>`
  - `decisions.1.title: <n> characters; a decision's title is a few words that name it, not a sentence, at most <most>`
  - `title: <n> characters; the map's title is the feature's short name, a few words, at most <most>`

  With the last round given, a text that stands as the last round had it gets no line; with no last round every text is counted.

  Shorten by saying less, not by splitting one long point into several: what does not fit has its home on the map (section 7). That the list is there and short is all the check knows of it; that it is complete and true is yours.
- A hand-in in the `zones` phase is held to the same list, with the same lines, in every round that has a last round (the first zones round has no list). Its texts are short, and the check says so for each one of yours that is not:
  - `zones.1.title: <n> characters; a zone's name sits under its planet, two or three words, at most <most>`
  - `zones.1.summary: <n> characters; a zone's description is one short line under its name, at most <most>`

  Its `report.summary` is held to the same most as the map's (`map.summary`), with the same line, in the first round too.

  A zone's name or description that the human wrote (a zone he added, a text he edited) is never judged, and neither is one that did not change since the last round. The check knows them from the review and the last round, so give it both. If a line names a text that is the human's, you left the review out: add it, do not shorten his words.

  On the map (the `design` phase) the zones are the human's and you do not rename them. The same two lines come only for a zone's name or description that you changed yourself.
- A line starting `previous round:` is about the last round's file, not yours. Say so in your last message.
- A line starting `the limits file` means the limits file itself cannot be used; it names the file and what is wrong in it. It is not a fault of your map and not yours to fix: leave the hand-in as it is and say so in your last message.
- A fault in a field type (`Field required`, `Input should be ...`) comes alone: the rules cannot run on a map that is the wrong shape. Fix it, run again, and expect new lines.

## 3. The open-work list

The open-work file is a JSON object. All keys are always there except `general_comment`. Empty means nothing to do for that key.

| Key | What it holds | What you must do |
|---|---|---|
| `report` | a reminder text | Write the report (section 7). |
| `comments_to_answer` | `{id, comment}` for each decision the human commented on | Answer in that decision's `from_agents.reply`. If the comment asks for a change, make it and list the decision as changed. |
| `needs_details` | `{id, comment}` | Write the details in the decision's `details`; list it as changed. |
| `finished_prototypes` | `{id, outcome: "worked" or "failed", comment}` | The comment says where the prototype is and what it showed. Replace the node with the decisions that came out of it, or with nothing: remove it and list it as removed (nothing may depend on it, so no links are left). |
| `candidates_for_removal` | ids of decisions that hang, at any depth, under a rejected one and are not kept | Decide each: remove it (list it as removed, with why) or keep it. A kept one must lose its link to the removed decision (see `dangling_links`) and, being kept by you, may need its own reason in `details`. |
| `dangling_links` | `{id, removed: [ids]}`: decisions whose `depends_on` still names a removed decision | The merge leaves these links in place on purpose. Delete every named id from that decision's `depends_on` and from its `depends_why`. Until you do, the map fails rule 1. Decide the candidates first: removing one makes new dangling links that are not in this list (anything that named it), so run the check and clear what it reports. |
| `zone_comments` | `{zone, comment}` | Answer in the report: the summary of that zone's entry (in the zones phase: a point of `report.points`). Act on it when it asks for something. |
| `reopened_zones` | `{zone, comment}`: zones the human reopened | They are already `in_process`. The comment says what is missing: work on it, then decide again whether the zone is done. |
| `general_comment` | the human's one general comment, when there is one | Answer in `report.summary` (in the zones phase: in `report.points`, one point per thing he asks). |

## 4. Elements of the map

Top level of the map, every key required unless marked: `map_id`, `title`, `phase` (`zones` or `design`), `round` (equal to `Round to write`), `sent_by` (always `"agents"`), `settings`, `restored_from` (null; the store sets it, never you), `report`, `zones`, `decisions`. No other key is allowed, here or below.

- `settings`: `agent_runway` (1 to 5, required), `max_new_per_round` (number or null), `expand_zones` (list of zone ids or null). The human sets them; the merge copies them; you read them.
- Zone: `id`, `title` (the name under its planet), `summary` (one short line), `state` (`in_process` or `complete`).
- Decision: `id`, `zone` (a zone id), `kind` (`pivotal`, `ordinary`, `prototype`), `title` (a few words that name the decision, shown beside its moon), `statement` (the decision, one short exact sentence), `details` (the Why he reads on the card: a few lines, one short sentence each, then the code line if there is one, see "The Why" below; may be empty text), `depends_on` (list of decision ids), `depends_why` (optional: `{id: short reason}`), `status`, `options`, `recommended`, `from_agents`.
- `from_agents`: `change` (`new`, `changed`, `back_for_approval` or null), `change_note` (what changed, one plain line), `reply` (your answer to the human's last comment on this decision, one or two short sentences). The merge empties it on every decision; set it again on whatever you add, change or send back, and on what you answer.
- Fork: `status: "fork"`, `options` is a list of `{id, text}`, `recommended` is the id of one of them. On anything else `options` is `[]` and `recommended` is null.
- Ids: never change once given; a decision keeps its id when reworded. They must not contain a dot (the places printed by the check split on dots). Use lowercase words and hyphens, with the zone first: `api-bulk-limit`.
- Links go from the dependent decision to what it needs, in any zone. `depends_why` explains a link, a reason of a few words per id.

**Lengths.** The human opens the map little by little and glances at a card; a text he has to scroll is not read. So every text he reads has a most, counted in characters. The numbers are in the `map` section of the limits file, under the keys below, and the check holds a design-phase hand-in to them:

| Text | Where he reads it | How long | Its key in the limits file |
|---|---|---|---|
| the map's `title` | the heading of the map | the feature's short name, a few words | `map.map_title` |
| a decision's `title` | beside its moon, and on every list that names it | a few words, not a sentence | `map.title` |
| `statement` | the card, and beside the decision on the map | one short sentence | `map.statement` |
| `details` (the code line included) | the card's Why | a few lines and the code line | `map.details` |
| the lines of `details`, the code line not counted | the card's Why, one bullet per line | a few | `map.why_lines` |
| one line of `details`, the code line too | one bullet of the Why | one short sentence | `map.why_line` |
| an option's `text` | the card of a choice | one short sentence | `map.option` |
| a `depends_why` reason | the card's Links | a few words | `map.link_reason` |
| `from_agents.change_note` | the card's What changed | one line | `map.change_note` |
| `from_agents.reply` | the card's What changed | one or two short sentences | `map.reply` |
| `report.summary` | the list of changes, as the line above the points | one or two short sentences | `map.summary` |
| `report.progress` | the line above the sun | one line | `map.progress` |
| a zone entry's `summary` in the report | the opened planet, in the round as it arrived | one or two short sentences | `map.zone_sentence` |
| a removed entry's `why` | the list of what was removed | one or two short sentences | `map.removed_why` |

A removed entry's `statement` is the statement the decision had, word for word; one you write anew is held to `map.statement`.

Only what you write in this round is held to it. A text that stands as the last round had it is never a fault, so an approved decision is not reworded to fit.

**The Why.** `details` is one text of a few lines, split by a line break (`\n` in the JSON). The card draws each line as one bullet, so:

- each line is one short sentence that stands alone, and there are at most `map.why_lines` of them;
- a line is one fact he needs to say yes or no: what the decision gives, the one number behind it, what it rules out, what would make him choose otherwise;
- no line says the statement again, and no line only leads in to the next one;
- the code line, when there is one, is the last line and starts with `In the code:`. It is not counted as a bullet;
- write no bullet mark (`-`, `•`, a number) at the start of a line: the page draws it.

For example, as the JSON holds it: `"Tags that differ only by case become one tag.\nThe list shows a tag as it was first typed.\nIn the sample store 14 of 120 tags are such doubles.\nIn the code: notes/service.py, add() stores a tag as typed."`

**Plain words.** This holds for every text the human reads: a title, a statement, the Why, an option, a link's reason, the note of a change, a reply, the report's summary, progress and points, a zone's name and description. It is the one place the rule is written.

- **Say the thing itself, not a remark about it.** Not "This is the test every later decision on the page must pass." Say what is decided: "The page always opens on the newest turn."
- **One sentence, one thing.** Who or what, does what. No sentence joined with a semicolon, and no list packed into one sentence: three things are three lines.
- **Everyday words.** If he would stop at a word, write what it means instead. Not "Disorientation comes from not knowing which turn you are looking at." Say "The user must always see which turn is on the screen."
- **Only technical words he already knows.** Two kinds are allowed. Common ones that anyone who works in software uses every day: file, database, table, API, test, command, tech stack, design, mock, prototype. And the project's own words: the ones in the feature text, in the project's README and screens, and in his comments. Any other term of the trade is replaced with what it does or what the user sees, even when it is the exact name. Not "A byte-order mark at the start of the file is dropped." Say "Excel puts an invisible mark at the start of the file; the import ignores it." Not "a seam between the two modules". Say "the one place where the two parts meet". The test: would he have to look the word up? Then it is out. The exact name belongs in the analysis folder.
- **His words and the code's names, never yours.** Call a thing what the user sees on the screen, or what the code calls it. The words these skills use for thinking (root, ring, ground, lean, settled, hole) are for you: in a text he reads write "depends on", "not decided yet", "nothing is built on it yet".
- **Decided, not discussed.** "Tags are stored in lower case." Not "We could consider", "should probably", "it may make sense to".
- **No lead-in and no padding.** Drop "It is worth noting that", "In order to", "This ensures that", "Essentially". Start with the fact.
- **Short by saying less.** If a text does not fit, one of its facts goes to the analysis folder. Squeezing the same facts into denser words makes it worse.

The same Why, wrong and right. Wrong, a wall: "This is the test every later decision on the page must pass. It rules out opening on an older turn, a new step before sending, and new keys that take over existing ones. Disorientation comes from not knowing which turn you are looking at; how each turn is labelled waits for the layout choice." Right, three lines: "The page never opens on an older turn." / "Sending stays one step." / "No key that works today gets a new meaning."

Elements of the reply (the human's file, called `Review`; you only read it, the merge reads it too): `map_id`, `round` (the round it answers), `sent_by: "human"`, `settings`, `comment` (one general comment, optional), `zones` (each: `id`, `mark` `reopen` or null, `comment`, `rename`, and in the zones phase `delete`, `summary`), `new_zones` (each `id`, `title`, `summary`), `decisions` (each `id`, `mark`, `choice`, `comment`). Only what the human touched is listed. Before the first zones round there may be a reply with only `new_zones` and a comment; there is no map to merge it with, so you read it by hand.

## 5. Statuses and what they mean

| Status | Meaning |
|---|---|
| `approved` | The human approved it, or chose its fork option. Only the human's mark gives this status; never give it to a new decision. |
| `pending` | New, or changed, and not yet approved by the human. This is what a new decision starts as. |
| `back_for_approval` | The human approved it before, something it depends on changed, and it needs a second look. |
| `fork` | You hand a choice to the human: options plus a recommendation. |
| `rejected` | Never written in a map. A rejected decision is removed in the next round. |

Rules of thumb that the programs enforce or rely on:

- A decision the human approved keeps `approved` as it comes out of the merge. You may take approval away only by naming it as changed in the report (rewording it, or it no longer holds). Quietly changing an approved status fails the comparison.
- Send back for approval: when a decision changes (is reworded or removed), look only at the decisions linked to it, in any zone. Those that were `approved` and need a second look become `back_for_approval`, get `from_agents.change: "back_for_approval"` and a `change_note`, and are listed under `back_for_approval` in the zone's report entry. A decision that was already `pending` stays pending.
- A changed decision: `from_agents.change: "changed"`, a `change_note`, and its id under `changed` in the report. If the new wording is not yet approved, its status is `pending`.
- A new decision: `from_agents.change: "new"`, status `pending` (or `fork`), id under `added`.
- Prototype (`kind: "prototype"`): a node meaning "something must be built and looked at first". Nothing may depend on it (rule 2). Its statuses are `pending`. The human closes it with worked, failed or don't prototype (section 3). The prototype itself is made outside the map.
- Candidates for removal: decisions that hang under a rejected one. The map has no status for them; they are the `candidates_for_removal` list for this round only. Removing one is your decision; the human's `keep` already excluded his.
- Done zones: `state: "complete"` means you have nothing more to add and every decision in it is approved (approved alone is not enough, and rule 9 refuses `complete` with any other status). A zone stops being done when one of its decisions goes back for approval or is removed, also when the cause is in another zone: set its `state` to `in_process` yourself when you do either. The merge does it only for the rejections it applied. The human reopens a zone with a comment (`reopen`).
- Zones may depend on each other through decisions; decisions never form a circle.

## 6. Operations on a map

Allowed, each with what it asks of the report:

| Operation | Report |
|---|---|
| Add a decision | its id under `added` in its zone's entry |
| Change any field of a decision other than `status` and `from_agents` (including links, options, kind, zone, title) | under `changed` |
| Take approval away from an approved decision | under `changed` |
| Send an approved decision back for approval | under `back_for_approval` |
| Remove a decision (after clearing every link to it: nothing may name a missing id) | an entry `{id, statement, why}` under `removed`, with its statement as it was in the last round |
| Set a zone `complete` or `in_process` | nothing, but rule 9 must hold |
| Change `from_agents.reply` | nothing |

Not allowed: changing an id; giving a decision `rejected` status; leaving a link to a missing id; making anything depend on a prototype; writing a `restored_from`; any key the map does not have; writing a `round-*` file.

Zones are normally set by the zones step. Nothing in the check stops a design-phase worker from adding a zone, but the merge refuses zone deletion, description edits and additions in a reply outside the zones phase, so whether to touch zones in the design phase is for the phase skill to say.

Which linked decisions to send back after a change is your judgement; the report must list exactly what you did.

## 7. The report

`report` is written fresh each round and covers only the last round's work. Never copy the old one.

- `summary`: the round in one or two short sentences: he reads it as the line above the points, in a narrow panel. Answer the general comment here.
- `progress`: one short line saying how the design is progressing, with its reason, for example `Settling: Security and Email are closed, the open work is all in API.` Null in the zones phase.
- `points`: the round's changes as a list, which the human scans on the site when the round arrives to know where on the map to look. Each point is `{text, sub}`: `text` is one short line that says what changed and names a decision by its title; `sub` is an optional list that names the items of that one point, each a few words (one level, no deeper). For example `{"text": "2 decisions back for approval: they lean on the lifetime you changed", "sub": ["Expiry on the row", "Accept page"]}`. The list only points at the map: reasoning lives in `details`, the answer to a comment in `reply`, where the design stands in `summary` and `progress`, and what did not change is not in the list. In the design phase at least one point must have words in it, and the list is short: the most points, the most sub-points under one point and the most characters in a point or a sub-point are the three numbers of the limits file's `points` section (the check, section 2). It is the same truth as the lists of ids in `zones`, said for a human; nothing compares the two, so keeping them equal is yours. In the zones phase the list is left out or `[]` in the first round only; every later round carries it under the same limits, and there a point says what was done with each comment and edit of the human (the zones-planner skill says how).
- `zones`: one entry per zone that had anything happen, each `{zone, summary, added, changed, back_for_approval, removed}`; lists may be empty. In the zones phase this list is empty: the report is the summary and, after the first round, the points.
- Each decision you add, change, send back for approval or remove must be named in the entry of its zone, or the comparison refuses the round. The reverse also fails: an id named as `changed` that did not change, as `added` that existed in the last round, or as `removed` that was not in the last round.
- `removed` entries hold `{id, statement, why}`.
- The merge pre-fills the entries for what it did (rejected decisions under `removed`, fork choices under `changed`) with empty `summary`. Keep those lists and fill in the summaries; an empty summary on an entry is the merge's blank, not an answer.
- `change_note` and `reply` belong to the decision; the report says what happened to the zone.

## 8. The eleven rules, with one broken example each

The check runs all of them and prints every fault. Each example is a small real map in `examples/`, in this skill's folder (the base directory shown when the skill loaded). Each fails on its rule only. `examples/valid-map.json` is a passing map showing a fork, a link with a reason, and a prototype. Run any with the check program to see its line.

| # | Rule | Example | The line it prints |
|---|---|---|---|
| 1 | Every id in `depends_on` is a decision in the map. | `examples/rule-01-missing-link.json` | `decisions.0.depends_on.0: depends on api-gone, which does not exist` |
| 2 | No `depends_on` names a prototype. | `examples/rule-02-prototype-link.json` | `decisions.1.depends_on.0: depends on api-a, which is a prototype` |
| 3 | Decisions never depend on each other in a circle. | `examples/rule-03-circle.json` | `decisions.1.depends_on: closes a circle: api-a -> api-b -> api-a` |
| 4 | `recommended` is one of the decision's own options. | `examples/rule-04-recommended.json` | `decisions.0.recommended: o3 is not one of its options` |
| 5 | Only a fork has options. | `examples/rule-05-options.json` | `decisions.0.options: has options but is pending, not a fork` |
| 6 | Every decision's `zone` is a zone in the map. | `examples/rule-06-zone.json` | `decisions.0.zone: is in nowhere, which does not exist` |
| 7 | No two decisions share an id. | `examples/rule-07-duplicate-id.json` | `decisions.1.id: api-a is also the id of decisions.0` |
| 8 | Every key of `depends_why` is also in that decision's `depends_on`. | `examples/rule-08-depends-why.json` | `decisions.1.depends_why.api-z: explains api-z, which is not in its depends_on` |
| 9 | A `complete` zone holds only approved decisions. | `examples/rule-09-complete-zone.json` | `zones.0.state: is complete, but api-a is pending` |
| 10 | Every id the report lists as added, changed or back for approval is in the map; every id it lists as removed is not. | `examples/rule-10-report.json` | `report.zones.0.added.0: names api-nope, which is not in the map` |
| 11 | In the `zones` phase the map holds no decisions. | `examples/rule-11-zones-phase.json` | `decisions: the zones phase holds no decisions` |

Fixes, shortly: 1 and 6 name something that is not there (fix the name or add it); 3 remove one link of the circle (a circle usually means one of the two decisions does not really need the other); 2 move the link to what the prototype will decide, or drop it; 4 and 5 make options, recommended and status agree; 7 give each decision its own id; 8 delete the stray key or add the link; 9 set the zone `in_process`, or approve nothing yourself and leave it open; 10 name only ids that match what is in the map; 11 make the phase `design` or empty the decisions.

## 9. What the comparison with the last round refuses

Given the last round's file, the check also refuses:

- a decision new in the map that the report does not list as `added`;
- a decision whose content changed (anything except `status` and `from_agents`) that the report does not list as `changed`;
- a decision that went to `back_for_approval` without being listed under `back_for_approval`;
- a decision that was approved and is now neither approved nor back for approval, without being listed as `changed`;
- a decision gone from the map that the report does not list as `removed`;
- the reverse: a report list naming something that did not happen (see section 7).

A fork the human chose on is not a change of yours: the merge already lists it.

The engine also holds the round to the two limits in the settings, as the review set them (a setting the review does not carry stays as the last round had it). The check program does not see the review, so count for yourself before you hand in. The engine refuses:

- more new decisions (in the map and not in the last round; a decision he rejected is new even when it comes back under its old id) than `max_new_per_round`: `decisions: 9 new decisions, but the most allowed in this round is 4`;
- a new decision in a zone that is not open: `decisions.5.zone: api-retry is new in zone api, which was not open for new decisions in this round`. Open are the zones in `expand_zones`, every zone the review has an entry for, and the zone of every decision the review has an entry for.

A limit that is `null` is no limit: any number, every zone. A decision already in the last round is never one of these faults, whatever you change in it.
