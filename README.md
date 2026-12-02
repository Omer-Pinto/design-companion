# Design Companion

A website that runs the design of a feature from idea to task breakdown, round by round, around the design map. Basic mode: each step's work is done by a Claude Code session the site starts on your machine.

## Install and start

Works on macOS and Linux. You need:

- Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/).
- Claude Code (`claude`), installed and logged in for the user who starts the server.

```
git clone https://github.com/Omer-Pinto/design-companion.git
cd design-companion
uv sync
uv run python -m design_companion.server
```

Run it from this folder: the site's pages and the agents' instructions are read from it.

It prints the address to open, for example `http://127.0.0.1:8765/app/`. It never opens a browser by itself.

- **From another machine:** if this machine has a Tailscale address, the site listens on it too and prints it. Any other address is given by hand, and may repeat: `--host 127.0.0.1 --host <this machine's private address>`.
- **Another port:** `--port 9000`.
- The site has no login. Run it only on a network you trust: whoever reaches it can start sessions in any folder of this machine.

## Run a design

1. Open the printed address and pick the project's folder.
2. Give the design a name and the feature in a few lines. Press Start, then Use Basic.
3. **Zones:** press Run, edit the zones, press Accept Zones.
4. **Design map:** press Run, mark on the map, press "Send changes" for each next round, then Accept map.
5. **Task breakdown:** press Run, read the summary, write a comment and press "Send back", or press Accept.
6. **Done:** the design map, the task breakdown and the progress open as pages, and are files in the design's folder.

The **Help** button in the top bar explains the map and the bar. Close the browser or stop the server at any time: the design is where it was when you open the address again.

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
| `task-breakdown.html` | the accepted task breakdown as one page, drawn as the wave system draws a plan, with the coverage of the map as a second view. Opens from disk, no server needed |
| `progress.html` | the plan's progress as one page, drawn as the wave system draws it: everything pending, as at Accept. Opens from disk, no server needed. The same page on the site reads `plan/status.json` each time it loads |
| `plan/` | the accepted plan's files: `plan.json`, `status.json` and `ledger.jsonl` in the wave system's own format, and `coverage.json` (which tasks build which decision) |

## The limits on what agents write

`skills/limits.json` holds every limit on the length of the texts the agents write; `skills/LIMITS.md` says what each number is. A changed number holds from the next round, with no restart. The task breakdown's plan has no limit.

## Reattach to a session

Each agent is one Claude Code session: one for the zones, one for the map, two for the task breakdown. **Sessions** in the top bar shows the command that opens each step's session; for the task breakdown it is the builder's. To talk to a session yourself, run its command in the project's folder:

```
cd /path/of/the/project
claude --resume <session id>
```

Do not do this while a round is running on that step.

## Tests

```
uv run playwright install chromium    # once: the page tests need it
uv run pytest                         # everything that needs no session (about 4 minutes; the page tests need Chrome)
uv run pytest --ignore=tests/pages    # the fast part (6 seconds)
uv run pytest -m real_claude          # the tests that start real sessions, the end-to-end ones in tests/e2e included; they cost usage
```

The decisions behind all of this are in `docs/application-brief.md` (the application) and `docs/design-brief.md` (the map).
