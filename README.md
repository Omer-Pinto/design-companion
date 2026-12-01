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

1. **Open the project.** Open the printed address. Press Pick and browse to the project's folder, or type its full path and press Open. The folder does not have to be a git repository. Folders you opened lately are offered again, one click each.
2. **Start a design.** Under "Start a new design" give a name and the feature in a few lines. Press Start, then Use Basic. A design you already have is in the list above, with the step it is on: click it to go on.
3. **Zones.** Press Run. The zones come back as a table, and as planets on the map beside it (to look at only).
   - Edit or delete a zone, press "Add zone" for your own, write a comment, and run again if you want. Your edits show on the map after the next round.
   - The rounds are numbered above the table. Click an older one to read it; "Bring it back" makes it the latest again.
   - Press Accept Zones.
4. **Design map.** Press Run for the first map. It reads the code first, so it is the longest round. Then mark on the map and press "Send changes" for each next round. Press Accept map when it is good enough; open decisions may stay.
5. **Task breakdown.** Choose the wave system or a flat list and press Run. One agent writes the plan (waves, parts, tasks, test tasks) from the accepted map. A second agent reviews it. The page shows each step as it happens, one short line each.
   - Then read the verdict: one word (Good or Fix), two sentences, and a row for each decision that is not fully covered and each problem in the plan.
   - "Read the whole plan" opens the plan as the wave system shows it.
   - Write a comment and press "Send back", or press Accept.
6. **Done.** The page counts what the design holds (zones, decisions, tasks, waves) and says when each step was accepted.
   - Two cards open the two results inside the site: the design map and the task breakdown. A button leads back to Done.
   - Both results are also files in the design's folder (see below). They open without the site.
   - One row under them hands the plan over to the wave system (next section).

To delete a design, press the trash button at the end of its row on the opening page. It asks first. The design's folder is removed from the project; its Claude Code sessions are not. It does not work while a round runs on that design.

### Run the plan with the wave system

Accept writes the plan as the wave system's own files (`plan/plan.json`, `progress/status.json`, `progress/ledger.jsonl`) inside the design's folder, under `.devflow-visual/`. Nothing is written into the project itself until you say so.

On the Done screen press **Hand over to the wave system**. It copies those files into `<project>/.devflow-visual/`, where the wave system looks for a plan. Then open Claude Code in the project and type:

```
/devflow-visual-parallel-wave-executor
```

It runs the first wave that is not done, one agent per part. `/devflow-visual-wave-executor` runs one task at a time instead; wave 0 and a flat list are run that way. While the plan runs, the task breakdown on the site shows its progress.

The button never replaces anything. The row has three states:

- **The folder is free:** the button is there.
- **Already handed over:** it says when, where the plan lives, and what to type.
- **The folder is taken** (the project's `.devflow-visual/` already holds a plan or a planning session of your own): nothing is changed. It says what is there and shows the command to copy by hand once that folder is out of the way:

```
cp -R .design-companion/<design name>/.devflow-visual .
```

### The top bar

One row, the same on every step.

- **Left:** the logo (back to the opening page), the design's name, and the steps. Click a step you already passed to look at it. Nothing changes, and a button brings you back.
- **Middle, the buttons that move the design:** **Back** (reopens the step before; the step you are on then starts again from the beginning), **Run** and **Accept**. While a round runs, **Stop** stands in their place, with one line of what the agent is doing now.
- **Right, what you only open and close:**
  - **Log**: its button says what the design is doing now, for example "Round 4 running 2:14". Open, it lists everything that ran, each line with its time.
  - **Changes**: the agent's list of what the round on the screen changed. It is marked until you read it, and it stays open while you work.
  - **Terminal**: the agent's session, whole, to read only. Long parts are folded to a line; click one to open it, or press "Unfold all".
  - **Sessions**: the command that opens each agent's session in a terminal.
  - **Help**: the map, explained. Escape closes it.

A round that failed says so in a band under the bar, with what to do: press Run to try again. The exact problems are one click away. Until then nothing else works.

The address in the browser holds the project's folder and the design's name (`/app/?project=<folder>&design=<name>`), so it can be kept as a bookmark or opened from another machine.

Close the browser or stop the server at any time. Open the same address again and the design is where it was. A round that a server stop cut off is picked up when the server starts again.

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
| `.devflow-visual/` | the accepted plan as the wave system's own files: `plan/plan.json`, `progress/status.json`, `progress/ledger.jsonl`, and `coverage.json` (which tasks build which decision). The button on the Done screen copies the plan's files into the project's own `.devflow-visual/` |

## The limits on what agents write

One file, `skills/limits.json`, holds every limit on how long an agent's texts may be. Example: a decision's statement, a zone's name, a point in Changes. `skills/LIMITS.md` says what each number is.

- Change a number and save. It holds from the next check of a round, with no restart.
- Text an earlier round already held is not judged again.
- If the file is broken, no round starts and the site says why.
- There is no settings page for it.

## Reattach to a session

Each agent is one Claude Code session: one for the zones, one for the map, two for the task breakdown. **Sessions** in the top bar shows the command that opens each step's session; for the task breakdown it is the builder's. To talk to a session yourself, run its command in the project's folder:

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
