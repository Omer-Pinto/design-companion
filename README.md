# Design Companion

A website that runs the design of a feature from idea to task breakdown, round by round, around the design map. Basic mode: each step's work is done by a Claude Code session the site starts on your machine.

## Start it

```
uv sync
uv run python -m design_companion.server
```

It prints the address to open, for example `http://127.0.0.1:8765/app/`. It never opens a browser by itself.

- **From another machine:** if this machine has a Tailscale address, the site listens on it too and prints it. Any other address is given by hand, and may repeat: `--host 127.0.0.1 --host <this machine's private address>`.
- **Another port:** `--port 9000`.
- The site has no login. Run it only on a network you trust: whoever reaches it can start sessions in any folder of this machine.
- Claude Code (`claude`) must be installed and logged in for the user who starts the server.

## Run a design

1. Open the printed address in a browser. Name the project's folder on this machine's disk (it does not have to be a git repository): press Pick and browse to it, or type its full path and press Open. Its designs are listed, each with the step it is on; click one to go on with it. The trash button at the end of a design's row deletes that design after a question (its folder is removed from the project, its Claude Code sessions are not; not while a round runs on it), and its name is then free for a new one. The folders opened lately are offered on this page the next time, in this browser, so coming back is one click.
2. Under "Start a new design" give a name and the feature in a few lines. Press Start, then Use Basic.
3. **Zones:** press Run Round. The zones come back as a table, and beside it as planets on the map (to look at only). In the table delete or edit zones, press "Add zone" to add your own, write a comment, run again if you want; what you changed shows on the map after the next round. Press Accept Zones.
4. **Design map:** press Run Round for the first map (it reads the code first, so it is the longest). Then mark on the map and press "Send changes" for each next round. Press Accept map when it is good enough; open decisions may stay.
5. **Task breakdown:** choose the wave system or a flat list and press Run Round. One agent writes the plan with the wave system's own method (waves, parts, tasks, the test tasks), reading the accepted map where that method reads a spec; a second agent reviews it. The page shows each step as it happens, one short line each. Then read the verdict: one word (Good or Fix), two sentences, and a row for each decision that is not fully covered and each fault of the plan. "Read the whole plan" opens the plan as the wave system shows it, with its progress and with the coverage of every decision of the map. "Send back for fixes" with a comment, or Accept.
6. **Done:** the page says the design is done and what it holds: its zones, its decisions and how many are approved, its tasks and waves, and when each step was accepted. Under them are the two results, the design map and the task breakdown, as two cards. A result opens inside the site, under the top bar, with a button back to Done; the browser's Back works too, and the address of an open result can be kept as a bookmark. Both results are also files in the design's folder (see below), which open from the folder without the site. "Read the whole plan" on the task breakdown screen opens inside the site the same way. Under the two results one row hands the plan over to the wave system: it says what the button does, and after the click where the plan lives and what to type (see "Run the plan with the wave system").

### Run the plan with the wave system

Accept writes the plan as the wave system's own files (`plan/plan.json`, `progress/status.json`, `progress/ledger.jsonl`) inside the design's folder, under `.devflow-visual/`. Nothing is written into the project itself until you say so.

On the Done screen press **Hand over to the wave system**. It copies those files into `<project>/.devflow-visual/`, exactly what the wave system's own planning leaves there. Then open Claude Code in the project and type:

```
/devflow-visual-parallel-wave-executor
```

It runs the first wave that is not done, one agent per part. `/devflow-visual-wave-executor` runs one task at a time instead; that is also how wave 0 and a flat list are run. While the plan is run, the task breakdown on the site shows the progress as it stands.

The button never replaces anything. If the project's `.devflow-visual/` already holds a plan, a planning session of your own, or an earlier hand-over, it changes nothing, says what is there, and shows the command to copy by hand once that folder is out of the way:

```
cp -R .design-companion/<design name>/.devflow-visual .
```

The top bar is one row. On the left: the logo (to the opening page, where the folders opened lately are one click away), the design's name and the steps (click one you already passed to look at it; nothing changes, also in the middle of a round, and a button brings you back). Then the actions that move the design, as small icon buttons whose full names show on hover: **Back** (an arrow; reopens the step before; the step you are on then starts again from the beginning), **Run Round** (a green play button, "Run") and **Accept** (gold); while a round runs, **Stop** stands in their place, with one line of what the agent is doing now beside it. On the right, the things you only open and close; each shows when it is open: the **Log** (its button says what the design is doing now, for example "Round 4 running 2:14"; open, it lists everything that ran, one line with its time), **Changes** (what the round on the screen changed, marked until you read it; a round you brought back says whose changes it shows), **Terminal** (a panel under the bar with the agent's session, whole: everything the agent says, every tool it uses with its full input, every result in full, like a terminal you only read. What the agent says is shown whole; a tool's input, a long result and the text given to the agent are folded to a line or a few, open on a click, and **Unfold all** opens everything; on a very long round the page shows the newest lines and names the file that holds all of it; after the round it keeps the last round until the next one starts), **Sessions** and **Help** (the map, explained; it opens over the page and Escape closes it). The Log, Changes and Sessions open as panels that float over the page, so the map keeps its size and its place: Changes on the left, where the map has no buttons of its own, and it stays open while you work until you close it (its button, its x, or Escape); the Log and Sessions drop under their buttons and close on a click anywhere else. Only the Terminal pushes the page down. A round that failed shows its faults under the bar.

The address in the browser holds the project's folder and the design's name (`/app/?project=<folder>&design=<name>`), so it can be kept as a bookmark or opened from another machine.

The site keeps nothing in memory. Close the browser or stop the server at any time; open the same address again and the design is where it was. A round that was cut off by a server stop is picked up when the server starts again.

## Where a design's files are

Everything is in the project, under `.design-companion/<design name>/`:

| File | What it is |
|---|---|
| `idea.txt` | the feature, as typed |
| `state.json` | the step the design is on, and each step's session |
| `zones/`, `map/`, `tasks/` | one folder per step: `round-001.json` (a round as it arrived), `review-001.json` (what you sent back on it), `changes.json` (marks not sent yet), `before-reopen-1/` (the step's files from before a Back made it start again; kept, not used) |
| `log.jsonl` | the log the top bar shows |
| `stream.log` | everything the agent of the running round said and did, uncut (the last round's, until the next starts) |
| `analysis/` | what the map's agent learned about the code, as short text files |
| `scratch/` | small programs an agent wrote for itself |
| `design-map.html` | the accepted map as one page, with its full JSON inside. Opens from disk, no server needed |
| `task-breakdown.html` | the accepted task breakdown as one page, drawn as the wave system draws a plan: the tasks, the progress, the coverage of the map, the ledger. Opens from disk, no server needed |
| `.devflow-visual/` | the accepted plan as the wave system's own files: `plan/plan.json`, `progress/status.json`, `progress/ledger.jsonl`, and `coverage.json` (which tasks build which decision). The button on the Done screen copies them into the project's own `.devflow-visual/` |

## The limits on what agents write

How long an agent's texts may be (a decision's statement, its Why, a zone's name, the list of a round's changes and the rest) is set in one file of this repository, `skills/limits.json`; `skills/LIMITS.md` says what each number is. Change a number and save: it holds from the next check of a round, with no restart. There is no settings page for it.

## Reattach to a session

Each agent is one Claude Code session (zones, map, and two for the task breakdown), and the command that opens it, with its id, stays under **Sessions** in the top bar. To talk to that session yourself, run the command in the project's folder:

```
cd /path/of/the/project
claude --resume <session id>
```

Do not do this while a round is running on that step.

## Tests

```
uv run pytest                         # everything that needs no session (about 3 minutes; the page tests need Chrome)
uv run pytest --ignore=tests/pages    # the fast part (2 seconds)
uv run pytest -m real_claude          # the tests that start real sessions, the end-to-end ones in tests/e2e included; they cost usage
```

The decisions behind all of this are in `docs/application-brief.md` (the application) and `docs/design-brief.md` (the map).
