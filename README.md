# Design Companion

A website that runs the design of a feature from idea to task breakdown, round by round, around the design map. Basic mode: each step's work is done by a Claude Code session the site starts on your machine.

## Start it

```
uv sync
uv run python -m design_companion.server
```

It prints the address to open, for example `http://127.0.0.1:8765/app/`. It never opens a browser by itself.

- **From another machine:** if this machine has a Tailscale address, the site listens on it too and prints it. Any other address is given by hand, and may repeat: `--host 127.0.0.1 --host 100.90.251.7`.
- **Another port:** `--port 9000`.
- The site has no login. Run it only on a network you trust: whoever reaches it can start sessions in any folder of this machine.
- Claude Code (`claude`) must be installed and logged in for the user who starts the server.

## Open a project

1. Type the full path of the project's folder and press Open. Its designs are listed.
2. Start a new design: a name and the feature in a few lines. Pick Basic.
3. Each step works the same way: **Run Round**, look at what came back, mark and comment, Run Round again, and **Accept** when it is good enough. Zones, then the design map, then the task breakdown.
4. **Help** in the top strip explains everything on the map.

The site keeps nothing in memory. Close the browser or stop the server at any time; open the same address again and the design is where it was. A round that was cut off by a server stop is picked up when the server starts again.

## Where a design's files are

Everything is in the project, under `.design-companion/<design name>/`:

| File | What it is |
|---|---|
| `idea.txt` | the feature, as typed |
| `state.json` | the step the design is on, and each step's session |
| `zones/`, `map/`, `tasks/` | one folder per step: `round-001.json` (a round as it arrived), `review-001.json` (what you sent back on it), `changes.json` (marks not sent yet) |
| `analysis/` | the code analysis of the map's first round |
| `design-map.html` | the accepted map as one page, with its full JSON inside. Opens from disk, no server needed |
| `task-breakdown.html` | the accepted task breakdown as one page |

## Reattach to a session

Each step has one Claude Code session, and its id stays visible under **Sessions** in the top strip, with the command beside it. To talk to that session yourself, run the command in the project's folder:

```
cd /path/of/the/project
claude --resume <session id>
```

Do not do this while a round is running on that step.

## Tests

```
uv run pytest                         # everything that needs no session (about 3 minutes; the page tests need Chrome)
uv run pytest --ignore=tests/pages    # the fast part (2 seconds)
uv run pytest -m real_claude          # the few tests that start real sessions; they cost usage
```

The decisions behind all of this are in `docs/application-brief.md` (the application) and `docs/design-brief.md` (the map).
