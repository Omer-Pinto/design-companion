# The quorum's structured output

What a Dragonpit quorum's output is today, what it cannot say, and what must change so one quorum run can return the design map. Read from the Dragonpit code at commit `8879d62` (branch `main`) on 2026-11-25. Paths are relative to `~/code/dragonpit` unless they start with `~`.

## 1. How the output works today

**The idea.** A quorum ends with a verdict: pass or fail. With the verdict the proposer (the one participant allowed to give it) must hand over a filled form. The form's fields are decided before the run. That form is the **output**. A program checks the filled form, so a missing or wrong field is caught before the quorum closes.

Real example: the quorum `postgres-or-redis-queue` (run `b91d`).

**Step 1. A person builds the form on the site** (tab 02, "output"). One card per field: a name, a type, a description. This is the **field list**. The site sends it like this:

```json
{"class_name": "JobQueueDecision", "fields": [
  {"name": "choice", "type": "choice", "values": ["Postgres", "Redis"], "description": "The store chosen for the job queue.", "optional": false},
  {"name": "reason", "type": "text", "description": "The reason for the choice.", "optional": false}]}
```

`class_name` is only the form's name. There are eight field types: text, number, whole (whole number), bool (yes/no), path (a file's path), choice (one of fixed values), list, record (a group of named fields). Code: `src/website/src/quorum/FieldBuilder.jsx:6-8`, `src/l2/skills/quorum-manager/settings.py:298-299`.

**Step 2. The server turns the field list into a JSON schema and stores that.** A JSON schema is a standard way to describe a form in JSON, so that any program can check a filled form against it. Stored (database `~/.dragonpit/quorums.db`, table `quorums`, column `output`; and later each run's `settings.json`):

```json
{"class_name": "JobQueueDecision", "json_schema": {"title": "JobQueueDecision", "type": "object",
  "properties": {"choice": {"type": "string", "enum": ["Postgres", "Redis"], "description": "The store chosen for the job queue."},
                 "reason": {"type": "string", "description": "The reason for the choice."}},
  "required": ["choice", "reason"]}}
```

Code: field list to schema `settings.py:375-383` (`fields_to_schema`), called by `from_page` `settings.py:434-448`; schema back to field list when the site opens a quorum, `to_page` `settings.py:451-464`. From here on, everything reads the schema only: the opening, the manager, the record, the checks.

**Step 3. The seats see the empty form.** The manager's first message (the opening) has a folded part named `outputs`: one comment line per field (`// name · type · description`) and `null` for each value. Code: `settings.py:541-554` (`block`), `src/server/opening.py:120-123`.

**Step 4. The proposer fills it** in the verdict message, as one JSON block (`src/l2/skills/quorum-seat/SKILL.md:95-123`). The real one:

```
⚖️ verdict: pass
{
  // choice · str · The store chosen for the job queue.
  "choice": "Postgres",
  // reason · str · The reason for the choice.
  "reason": "No load figure was given, so the default is the option with fewer failure classes ..."
}
```

A block that makes the message longer than 9,000 characters is moved to an attached file `output.json` by itself (`src/l0/skills/zulip-bot/zchat.py:81`). The largest real output was 25,753 characters.

**Step 5. The check.** The manager saves the block and runs `settings.py check-output <settings> @file` (`src/l2/skills/quorum-manager/SKILL.md:510-522`; code `settings.py:469-476`, `:520-522`, `:734-738`). A bad form gets a plain list. For `{"choice": "mysql"}` the program says:

```
(root): 'reason' is a required property
choice: 'mysql' is not one of ['Postgres', 'Redis']
```

First miss: the proposer gets one more turn and sends the whole verdict again. Second miss: the manager stops and asks the human (reason `output`). Real case, run `winner16-2nd-922c`: the manager wrote "the output fails its class ... you wrote first_choice and second_choice ... X1 must be 1X"; the second verdict passed.

**Step 6. It is kept.** `record.py conclude` checks the values once more in code and refuses a bad form (`src/l2/skills/quorum-manager/record.py:362-365`). Then the values sit in `~/.dragonpit/runs/<run id>/record.json` under `output_values` (`record.py:186`), in the database table `runs`, column `output` (copied every 5 seconds, `src/l2/layer3_pipeline_manager_mock.py:1373-1374`), and in the answer of `GET /api/runs/<run id>` as `run.output` (`src/server/runs.py:74-81`). After the run, `src/l2/check.py:311-337` and `:346` confirm the message and the record agree.

## 2. What is limited, and why

**The limit.** In the field list, a list may hold plain values, choices or records. A record's fields may only be plain values or choices. So: a list of records is fine, a record is fine, but nothing inside a record may be a list or another record. Code: `settings.py:317-318` ("a field in a record is a plain type or a choice"), and the reverse direction `settings.py:396-404`. There is also no type for "a set of values keyed by a free name" (`settings.py:402` refuses it).

**The reasoning that is written down.** It is in two GitHub issues of the Dragonpit repository, both by the owner on 2026-10-01, not in a decision record:

- Issue #35: "Nobody reads a JSON schema, so a wrong one is found when the values are filled or never; and the free-text converter hides the schema further. Ruled: the two classes are defined as a list of typed fields, and the values are filled as a form of boxes; behind the page it is still JSON Schema".
- Issue #35: "No raw-JSON escape hatch anywhere: a shape the field list cannot say means the quorum's inputs are reshaped or the thing travels as a document."
- Issue #35: "Nesting stops at one level: a list of records, a record of scalars."
- Issue #36: "Behind the page the two classes are still JSON Schema ... the opening's folds, the script, the record and the checks change nothing."

The same rule is restated without a reason in `layers/quorum_plan.md:106-108`, `src/server/CONTRACT.md:122-131`, `docs/quorum-settings.html:314` and the commit `b0e3054`.

**What is not written down.** Why the stop is at exactly one level. The issues give the reason for a field list in place of a schema (a person can read and fill it), and state the one-level stop as a ruling. I found no text weighing two levels against one. `docs/adr/` has no record on it.

**Two things worth knowing.** First, "no raw-JSON escape hatch" speaks about the page. The code under the page does accept a raw schema (section 6); nothing in the repository says that was meant as a supported door. Second, a class declared in code is already a named idea: `settings.py:17-18` says the classes are "built on the quorum page as lists of typed fields (#36), or declared in code as Pydantic classes", and `declare_output` exists (`settings.py:286-287`). It is used only by the test configurations of the run program (`layer3_pipeline_manager_mock.py:505`).

## 3. What we need

One quorum whose single output is a **predefined class**: a form written once in code as a Pydantic class (Pydantic is the Python library Dragonpit already uses to describe and check data). The site does not edit it and does not show its fields. It shows the class by name only.

The case is the design map: `docs/design-brief.md`, section "The JSON". It needs what the field list cannot say:

| Map part | Why the field list cannot say it |
|---|---|
| `decisions[].depends_on`, `decisions[].options` | a list inside a record that is itself in a list |
| `decisions[].depends_why` | values keyed by a free name (a decision id) |
| `decisions[].from_agents`, `settings.expand_zones` | a record or a list inside a record |
| `report.zones[]` with `added`, `changed`, `back_for_approval`, `removed[]` | three levels deep |

What fits already: `map_id`, `title`, `phase`, `round`, `sent_by`, `restored_from`, the whole `zones` list.

Rules a schema cannot check (an id named in `depends_on` exists; nothing depends on a prototype; `recommended` is one of the options) are out of scope here. A seat runs a small checker before the verdict, and the brief tells the manager to verify.

## 4. Gaps

Tested with a Pydantic class for the whole map, its schema printed by `model_json_schema()` (it has `$defs`, `$ref`, `anyOf` with null, `title`, `additionalProperties`). "Works" below means I ran that code path in memory with a throwaway database.

| Place | Today, with a predefined class | Where |
|---|---|---|
| Settings rules | Works. Accepted when every top-level field has a description; refused otherwise ("NoDesc.a: no description in the schema"). | `settings.py:140-168`, `:286-287` |
| Save (`POST /api/save`, or `save.py save`) | Works. Saved as `ready`, schema kept unchanged. A class sent with a schema and no field list passes through. | `settings.py:434-448`, `src/l2/skills/scribe/quorum_db.py:162-166`, `:176-193`, `src/server/server.py:312-322`, `src/l2/skills/create-dragonpit-quorum/save.py:50` |
| Load (`GET /api/quorum`) | **Fails**: 422, "the output field settings is not one of the eight types". | `server.py:232-243`, `settings.py:451-464` |
| Site quorum page | **Cannot open** the quorum (it gets the 422 and shows the sentence). If it did get a schema it would crash on `t.output.fields.map`. | `src/website/src/shell/Shell.jsx:72-75`, `quorum/QuorumPage.jsx:26-36`, `quorum/model.js:45-46`, `:82-83` |
| Site output editor | Field cards only; no way to pick a class by name. | `quorum/Tab02Why.jsx:20`, `quorum/FieldBuilder.jsx` |
| Site run tab (Run button) | **Cannot be reached**: it opens the quorum through the same load. | `quorum/QuorumPage.jsx:26-36` |
| Wizards' side digest | Shows nothing for this quorum (same load). | `wizard/PickedDigest.jsx:16-18`; `src/server/wizard.py:148` raises on `to_page` |
| `POST /api/check`, `POST /api/checks` | Work when the body carries the schema: no errors, opening preview built. | `server.py:287-310`, `:136-166` |
| `POST /api/run` | The check part works (no errors; `parse_template` accepts). The press itself (row, herdr, bots) was not run. | `server.py:340-360`, `runs.py:128-149` |
| Opening's `outputs` fold | Builds, but shows top-level names only, and a nested part's type prints as `any` (`// report · any · ...`, `// decisions · list[any] · ...`). The seats do not see the inner fields. | `settings.py:527-538`, `:541-554` |
| Checking the proposer's values | Works through `$ref`: a good map passes; a bad one gets exact lines, e.g. `decisions.0.status: 'affected' is not one of [...]`, `report: 'progress' is a required property`, `decisions.1: Additional properties are not allowed ('first_choice' was unexpected)`. | `settings.py:469-476` |
| Record | Works: good values concluded, bad values refused, file saved and read back equal. | `record.py:362-365` |
| Run page | Output box shows the raw JSON: works. Digest tab says "no digest for this run". | `run/Boxes.jsx:27-29`, `:39-40`; `runs.py:101-110` |
| After-run check, scribe | Read the schema or nothing of the output; no change expected. Not run. | `check.py:218`, `:346` |

## 5. Feature request for Dragonpit

**Title.** A quorum's output can be a predefined class, shown on the site by name only.

**Problem.** The output can only be built in the site's field editor, which stops at one level of nesting on purpose. Some outputs are a fixed, deeper shape that another program reads (first case: the design map). Today such a quorum can be saved and run only by calling the API by hand, cannot be opened on the site, and its seats are not shown the shape.

**Wanted behaviour.** A quorum's `output` is either a field list (as today) or one predefined class picked by name. A predefined class is declared in Python code. The site shows its name and a one-line note, never its fields, and never offers to edit it. Everything after the site (opening, check, record, API) behaves as it does for any output.

**(a) Declaring a class and making it available.** Smallest fit: a folder of Python files, `~/.dragonpit/classes/<ClassName>.py`, each defining one Pydantic class of that name. A small loader in `settings.py` lists the names and returns `declare_output(cls)` (`settings.py:286-287` already does the conversion). The stored `output` stays exactly `{"class_name", "json_schema"}`, plus one marker key, e.g. `"predefined": true`, so nothing downstream changes and a run never imports the class. Note `Declared` forbids unknown keys (`settings.py:73-74`, `:140`): the marker must be added to the class. Alternatives: (1) a list in the repository, `src/l2/classes/`: simplest, but a new class needs a Dragonpit commit, and ADR 0009 says a bot needs nothing from the repository; (2) a dotted import path in the settings (`package.module:Class`): no folder, but the server must import arbitrary code; (3) no marker, just treat "schema that `to_page` cannot say" as predefined: zero new fields, but a broken field-list schema would silently become "predefined".

**(b) Backend acceptance.** `to_page` (`settings.py:451-464`) must leave a class marked predefined as it is, so `GET /api/quorum` answers 200 (`server.py:239-243`), and `runs.digest_of` (`runs.py:101-110`) and `wizard._page` (`wizard.py:148`) stop failing. `from_page` already passes it. On save and on rejudge (`quorum_db.py:162-166`, `:219-227`), a predefined class should be re-read from its file by name, so the stored schema cannot drift from the code; a name with no file makes the quorum a draft, with the error on `output.class_name`. Add `GET /api/classes` (names) beside `GET /api/personalities` (`server.py:259-260`). Update `src/server/CONTRACT.md` (the lines at `:122-131` say "never a schema").

**(c) UI.** In tab 02's output tab, a switch: "fields" or "predefined class", and for the second a drop-down of names (`Tab02Why.jsx:20`). `fromTemplate` and `toTemplate` (`quorum/model.js:45-46`, `:82-83`) must carry `{class_name, json_schema, predefined}` through untouched when there is no `fields`. The digest (`quorum/Digest.jsx:62-75`) prints the class name and "predefined class" in place of the field rows. Inputs stay field-list only.

**(d) Checking the proposer's output.** No change needed: `check_output` and `record.conclude` already validate through `$ref` (verified). Recommend the class forbids unknown fields (`model_config = ConfigDict(extra="forbid")`), so a misspelled field name is caught and not ignored. Cross-reference rules are not Dragonpit's: optional later, a hook that runs a checker named by the class.

**(e) How seats see the full shape.** Today they see `// decisions · list[any] · ...`. Smallest fix: in `type_name` (`settings.py:527-538`) resolve a `$ref` to its class title, and when the output is predefined have the opening add one row `output class` with the class name and the path of the run's `settings.json`, and one line in `quorum-seat/SKILL.md` near `:18-25`: "when the outputs fold names a predefined class, read its full schema in the settings file before you fill it". Alternative: `settings.py block` prints the whole schema as a second fold (larger opening; the 9,000-character rule moves it to an attached file by itself). The after-run check compares the opening's comment lines with the schema (`check.py:218-226`): whatever `block` prints, the check must expect the same.

**(f) Tests to add**, beside the ones that cover output today: `src/l2/test_settings.py` (`:279-287` check_output, `:318` blocks, `:406` empty output): a Pydantic class with `$defs` is accepted, checks good and bad values, `to_page` passes it through; `src/l2/test_fields.py`: the field list rules are unchanged; `src/l2/test_record.py:189`: conclude with a nested class; `src/l2/test_quorum_db.py`: save, get, rejudge, a missing class file gives a draft; `src/server/test_save.py`, `test_fields_requests.py`, `test_server.py`: `GET /api/quorum` 200, `GET /api/classes`; `src/server/test_opening.py`: the outputs fold for a predefined class; `src/l2/test_check.py:530`: the verdict fold against the record; `src/website/src/__tests__/page.test.jsx`, `digest.test.jsx`, `run-page.test.jsx`: open, show by name, save without losing the schema.

**(g) What must not change.** Every field-list quorum opens, saves, runs and checks exactly as today. The field editor keeps its eight types and its one-level stop. The stored shape of `output` for field-list quorums is byte for byte the same. Layers 0 and 1 are untouched. The seat still gives every value in the verdict block.

**Pitfalls met.**
- `settings.py` exists twice by name; `src/l2/skills/scribe/settings.py` is a link to the quorum-manager one. Edit the real file.
- Pydantic puts a nested class as `{"$ref": ..., "description": ...}`: the top-level description rule passes only if every field of the top class has `Field(description=...)`.
- An optional field prints as `anyOf` with null and `default`; the block shows `any | None`.
- `to_page` reports the first field it cannot say and stops; its message names a field, not the class.
- The site's page state is built for field lists everywhere (`model.js`); a schema-only class reaching it would throw, not show an error.
- The run program's card line reads `v.get('type', 'object')` per field (`layer3_pipeline_manager_mock.py:604`): harmless, prints `object`.

**Acceptance checklist.**
- [ ] A class file dropped in the classes folder appears by name in the output tab.
- [ ] A quorum with that class saves as ready, opens again on the site, and runs from the site's Run button.
- [ ] The site never shows or edits the class's fields.
- [ ] The opening tells seats the class name and where the full shape is.
- [ ] A verdict with a wrong nested value is sent back with the exact field path; a correct one concludes; the record and `GET /api/runs/<id>` hold the nested values.
- [ ] All existing tests pass unchanged.

## 6. Workaround without changing Dragonpit

**Route A: send the Pydantic-printed schema through the API.**
1. Write the map as a Pydantic class (every top-level field with a description, unknown fields forbidden). Print `{"class_name": "DesignMap", "json_schema": DesignMap.model_json_schema()}`.
2. Write the quorum file as the `create-dragonpit-quorum` skill does, with that object as `output` (no `fields` key), and save it: `uv run --project ~/.dragonpit python ~/.claude/skills/create-dragonpit-quorum/save.py save <file>`, or `POST /api/save` with `{"settings": <template>, "opened": null}`.
3. Start a run: `POST http://127.0.0.1:42420/api/run` with `{"settings": <the template plus "folder", "inputs.values", "documents">, "opened": "<name>"}`. Answer: `{"run_id", "run_url"}`.
4. Poll `GET /api/runs/<run_id>` until `state` is `pass` or `fail`; take `run.output`.
5. In the brief, under "What to answer", write the full shape with one filled example, and tell the proposer to read the output schema in the run's `settings.json`.

Cost: the quorum cannot be opened, edited or run from the site (every change is a new file and a save with `--replace`); the run page has no digest; seats see only top-level names in the opening. Verified in memory: save as ready, the checks behind `/api/check`, `/api/checks` and `/api/run`, the outputs fold, good and bad values, the record. Assumed: the press and a real run end to end; that a proposer fills a map of real size correctly in one block (largest real block so far: 26 KB).

**Route B: a flat class built on the site, plus a converter.** Top-level lists only: `zones`; `decisions` (flat fields, with `change`, `change_note`, `reply`); `edges` of {from, to, why} for `depends_on` and `depends_why`; `options` of {decision, id, text}; `report_zones` of {zone, summary}; `removed` of {id, zone, statement, why}; plain fields for the rest. A small program outside Dragonpit rebuilds the map (`added`, `changed`, `back_for_approval` come from each decision's `change`). Cost: the converter, two shapes to keep in step, and agents writing a shape that is not the map. Works fully on the site. Verified: each of those field kinds fits the eight types. Assumed: the converter.

**Route C: a path-typed output plus a checker.** The output is `map_file` (path) and a short `summary`. A seat writes the map file in the run's folder and runs a checker script before the verdict. Cost: Dragonpit checks nothing in the file, not even that it exists (path checks run on inputs only, `server.py:153`); the whole benefit of the output check is lost. Verified: a path-typed output field is legal. Assumed: the rest.

**Try first: Route A.** It needs no change to Dragonpit and no converter, the map is checked in full by the existing code, and the same Pydantic class is what the feature in section 5 would use, so nothing is thrown away. Its one open risk is a real run; test it once with a tiny map before building on it. If the site matters before the feature exists, fall back to Route B.

## 7. Verified, not verified, could not find

**Verified by running the real code in memory** (project environment, throwaway database, nothing written into Dragonpit): a Pydantic-printed schema of the full map is accepted by the settings rules; saves as `ready` and reads back unchanged; `to_page` fails with the sentence quoted; the server's instance check gives no errors; the opening preview builds; the outputs fold prints as quoted; nine kinds of bad value are each named with their path; `record.conclude` accepts the good map and refuses the bad one; the record file reads back equal; a filled block with comment lines reads back to the same values.

**Read in code, not run:** the site's behaviour (no browser opened); `runs.press` and the run program with such a quorum; `check.py` after a run; the wizards.

**Not verified:** a real quorum run that returns a map; how well a proposer fills a large nested block; the classes folder proposed in 5(a), which is a proposal, not existing code.

**Could not find:** a written reason for stopping at exactly one level of nesting; any decision record on the field types; any place in the site that handles a class without a field list.
