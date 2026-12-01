# Design Companion: the application

Last updated 2026-11-30. This is the decision document of the application that runs a design from the idea to the task breakdown. The map is its major part, but not all of it. Basic mode is built and runs; Advanced mode is not built.

- The map itself (its JSON, its rules across rounds, its look) is decided in `docs/design-brief.md` and shown in the lead mock. That document holds for the map. This one never repeats it.
- Facts about Dragonpit are in `docs/dragonpit.md` and `docs/quorum_structured_outputs.md`.
- The owner's drawing of the screens ("Design Companion", seven boxes) is the backbone. The screens were built plain, with no mock first; the owner changes what he does not like on the real website.
- Each decision is tagged: **ruled** (the owner said it) or **open** (not decided). A change of mind edits the line in place. This is not a log.

## The steps

| # | Step | What the human does there |
|---|---|---|
| 1 | Idea | Picks the folder the workers work in, by browsing the server's disk or by typing its path, and writes the feature to design. Coming back, he opens a folder he opened lately in one click and picks the design from the list. |
| 2 | Running mode | Picks Basic (Claude Code agents) or Advanced (Dragonpit quorums). |
| 3 | Zone selection | Sees the zones as a table (name, description), starting empty, and beside it the zones of the latest round on the map: planets only, to look at. Deletes, edits and adds zones in the table, writes comments, presses Run Round, and at the end Accept Zones. |
| 4 | Design map | Works on the map, round by round, as `docs/design-brief.md` says. At the end, Accept map. |
| 5 | Task breakdown | Picks wave system or flat task list and presses Run Round. One agent writes the plan, a second agent reviews it, and the reviewer's fixes go back to the first; he sees each of these happen on the page. He then reads the reviewer's verdict, may read the whole plan, may send it back for fixes with a comment, and at the end presses Accept. |
| 6 | Design done | Gets the results: the task breakdown page and the design map page. |
| 7 | Out of scope | A live map of the implementation on top of the final design map. |

## A. The application

| # | Decision | Tag |
|---|---|---|
| A1 | It is a website of its own, with its own server and database, not a Claude Code app. It is more predictable and does not suffer from a Claude Code update or a misbehaving session. A design is found again through the database. If this proves wrong we circle back. | ruled |
| A2 | Two running modes, picked once per design: Basic (Claude Code agents) or Advanced (Dragonpit quorums). No mix. | ruled |
| A3 | Basic is built first. Advanced waits for one Dragonpit change (C4). | ruled |
| A4 | Three workers: one for zones, one for the map, one for the task breakdown. In Basic mode the zones worker and the map worker are one agent each, and the task breakdown worker is two agents (D5). In Advanced mode a worker is one quorum. | ruled |
| A5 | A worker is kept through all the rounds of its step. It delivers a round, waits for the human's review, then continues from where its own thinking stood. Why: one round is only a part of a design the worker has in mind; a new worker would have the map and the review, but not where the design was going. A fresh worker each round is the easier option, mostly with quorums, and stays the fallback. | ruled |
| A6 | Every round is started by the human (Run Round) and every step is closed by the human (Accept). The work inside a round is done fully by the workers. | ruled |
| A7 | Accept is the human's at any time. He may accept a map with open decisions or with a prototype still open, and a task breakdown as it is. | ruled |
| A8 | In zone selection the human's delete, edit and add take effect at once. They go back to the worker with his comments, and the worker is told to respect them. | ruled |
| A9 | The application does not build prototypes. A prototype is closed by the human on the map. A step for prototyping, with its own agent or quorum, may be added later. Why: a prototype is mostly a UI mock of a hundred elements or more; they must not become a hundred nodes on the map. The map worker never builds or runs a prototype on the way: it may only propose one as a node on the map (owner, 2026-11-29). | ruled |
| A10 | If a worker stops before it delivers a round, the human's review is kept and is run in a new round. | ruled |
| A11 | A notes file kept by the worker, to hold where the design is going, is not built. It can be added later. | ruled |
| A12 | The first round of zones waits for a click, like every round. | ruled |
| A13 | How step 4 is framed. Built for now: the map as in the mock, under a thin top bar that holds the steps, Back, Accept, Help, Sessions and the Log. The owner likes the mock as it is; even a bar may hurt it. He judges it on the real website. | open |

## B. Checking a round

| # | Decision | Tag |
|---|---|---|
| B1 | A round is checked by AI, not by a script that tries to check everything: a map changes a lot between rounds, and the change depends on the human's notes. | ruled |
| B2 | Basic mode, first build: no verifier agent. A round is checked in code before the human sees it: by the map's class (types and rules, B4), by a comparison with the last round (any decision that differs must be named in the round's report), and by the round's two limits, read from the review it answers (the most new decisions, and the zones open for new decisions: the allowed ones and those where the human marked or commented). A round of the map must also carry its list of changes (C8 in `docs/design-brief.md`): only that it is there is checked, not what it says. The human judges whether his comments were answered. A verifier agent (one-off, no memory, a skill of its own) is added later if rounds come back sloppy. | ruled |
| B3 | Advanced mode: the seats of the quorum check each other, and Dragonpit's code checks the output against the class. | ruled |
| B4 | The rules that compare two places in the map (the numbered list in `docs/design-brief.md`, "Rules for the map") are written as code inside the map's Pydantic class, so one check covers the field types and the rules. Checked with a Python expert agent: accepted practice in Pydantic. Each fault must name its place in the map. | ruled |
| B5 | In Advanced mode Dragonpit itself enforces the rules of B4. With the fix of C4, Dragonpit checks the output of a predefined class by calling Pydantic on the class at the closing output check, so the rule code inside the class runs with the type check, and Dragonpit knows nothing about the rules. A broken map goes back to the proposer by the mechanism Dragonpit already has. No checker seat and no change of protocol. | ruled |
## C. Advanced mode (Dragonpit)

| # | Decision | Tag |
|---|---|---|
| C1 | A round ends with a closing-candidate: the map is the filled output, so Dragonpit checks it against the class every round. The brief and the manager say "done for this round", not "done". Dragonpit's protocol is not changed for this. | ruled |
| C2 | When the human presses Run Round, the website posts one short message in the quorum's Zulip topic, in his name, pointing to his review. | ruled |
| C3 | The page shows the status of the run, as Dragonpit's site states it, and a link to the run's page there. It does not copy that page. | ruled |
| C4 | The one change Dragonpit needs: a quorum's output can be a predefined Pydantic class, shown on its site by name only. Dragonpit issue [#59](https://github.com/Omer-Pinto/dragonpit/issues/59). | ruled |

## D. Task breakdown

| # | Decision | Tag |
|---|---|---|
| D1 | The task breakdown reads the accepted map and never writes back to it. | ruled |
| D2 | Tasks and decisions do not match one to one: several tasks may carry out one decision, and one task may cover a decision only in part. | ruled |
| D3 | Each task names the decisions it covers, and for each whether fully or in part. This is a helper made by the worker, not a rule of the application. Whether the tasks together cover each decision is checked by the reviewer (D5). This is a judgement, not arithmetic. | ruled |
| D4 | Two modes: wave system or flat task list. | ruled |
| D5 | The task breakdown is the work of two agents. The builder writes the plan and the link from every map decision to its tasks (D3). The reviewer checks that every decision of the map is covered, fully or in part as the plan claims, and that the plan is correct. The human never checks coverage himself: he reads the reviewer's verdict. Owner, 2026-11-29. | ruled |
| D6 | The reviewer is a session of its own, so it reads the plan with fresh eyes. When it asks for fixes they go back to the builder without a click from the human, up to two times; then the human gets the plan with the reviewer's last verdict, whatever it says. Nothing of this is hidden: while it runs, the page shows each step as it happens (the builder started, what the reviewer found and asks to fix, the fixes went back, the next verdict), each with its time, and the same story stays readable beside the verdict afterwards. If the reviewer leaves no verdict that can be used, it is asked once more; failing that, the human gets the plan with a line saying the review is missing. Owner, 2026-11-29: reasonable, as long as he can see it. | ruled |
| D7 | The human may send the plan back for fixes from the website, with a comment; the same two agents run again. The reviewer is given his comment too and checks every thing he asked; what was not done goes back to the builder like any other fix. | ruled |
| D8 | The plan keeps the rules of the wave system under every change, whether it comes from the human or from the reviewer: a wave starts only when the wave before it is finished, and the sub-waves of one wave (5A, 5B, 5C) are independent of each other. The builder keeps them when it changes the plan, and the reviewer checks them on every pass. Owner, 2026-11-29. | ruled |

## E. Results

| # | Decision | Tag |
|---|---|---|
| E1 | The results are two pages: the task breakdown and the design map. | ruled |
| E2 | The design map page holds the full JSON of the map. | ruled |
| E3 | The task breakdown can be read as a page before it is accepted, from the screen with the reviewer's verdict. | ruled |

## F. Basic mode: how it runs

| # | Decision | Tag |
|---|---|---|
| F1 | A design lives in a folder inside the picked project (for example `.design-companion/`): every round's map, every review, and where each step stands. The files are the truth. The website keeps no database of its own (this replaces "database" in A1). | ruled |
| F2 | The website's server starts Claude Code itself, with no terminal, once per round, and continues the same session by its id (`claude -p`, `--resume <id>`). The round ends when that call ends. Herdr was the other candidate; three or more sessions are too many to watch there. | ruled |
| F3 | The website always shows the id of each worker session, the open one and the closed ones, with the command to reattach to it in a terminal. Reattaching shows the session as it stood at that moment, not what it does next, so the human watches a working session on the page (F12) and reattaches to step in if something goes wrong. Two processes must never drive one session at the same time. | ruled |
| F4 | One session per agent, never fewer: zones, map, and for the task breakdown two (the builder and the reviewer). Each has a different output and does a different kind of work, and a quorum has one type of output by definition. | ruled |
| F5 | A round that fails a check before the human sees it (the class check of types and rules, the comparison with the last round, or the round's two limits) goes back to the same worker by itself, with the faults, up to two times. If it still fails, the human sees the round marked as failed, with the faults. | ruled |
| F6 | Built with a Python server and the mock's plain JavaScript page turned into the real map. No React. The server runs the class check itself and starts the Claude Code calls. | ruled |
| F7 | One map session designs all zones; no sub-agent designs a zone. A sub-agent per zone would focus better, but links between zones and decisions that fall between two zones need one mind, or the map gets duplicates and contradictions. The collaborative way is left to Dragonpit. In its first round the session does use sub-agents, only to analyse the code (F18). | ruled |
| F8 | The zones worker writes the same map file in its `zones` phase, checked by the same class. For this step the reply (the file the page writes on Run Round: the human's marks and comments) gains three things: delete a zone, edit its description, add a zone. The map worker starts from the accepted zones file. | ruled |
| F9 | The task breakdown is made by a new skill that reads the map's JSON directly; no spec is written in between (one more step that can add mistakes). It walks the map decision by decision and writes the tasks straight from the decisions, so the link between tasks and decisions (D3) comes out of how it works. That is a middle stage: the tasks are then laid out as waves in the existing devflow format, so they are run as today, also by a regular Claude session. | ruled |
| F10 | A worker reads everything in the picked project and writes only inside the design's folder. It never changes the project's code. It runs with no terminal and with all permission checks skipped, so nothing blocks it; that it writes only inside the design's folder is kept by what it is told. | ruled |
| F11 | The human can reopen the step before the current one: its session is continued by its id, with its chain of thought, and more rounds are run. The step after it then starts again from the new result with a fresh session, its rounds counted from 1 again. Basic mode only: a closed quorum cannot be revived, so Advanced mode will need its own answer (a new quorum that gets the current map and the fix). | ruled |
| F12 | While a round runs the page shows: running, for how long, the session id with the reattach command, a Stop button, and one live line of what the worker is doing now, taken from the session as it works. In the task breakdown the line says which of the two agents is working. A panel that folds open under the top bar, closed at first, shows the session as it works, to read like a terminal and not to type in: the agent's own text, each tool it uses, and the first lines of each result, every line naming the agent in the task breakdown. It is what the server read from the session, kept as one file in the design's folder that starts over with each round, so a reload or another machine shows the round so far and the last round stays readable until the next one starts. After a server restart in the middle of a round it shows what came before and says the rest of that round cannot be shown. Basic mode only: a quorum has many seats; there the page may show, for example, whose turn it is. | ruled |
| F13 | The website is stateless. Everything is in the design's folder: one small state file (which step, each step's session id, whether a round is running), the round files and the reviews. A project may hold several designs, each in its own sub-folder. The website remembers nothing: it is given a project folder and opens what it finds there. Any browser on any machine sees the same thing. A running round is a process of the server, not of the browser; closing the browser changes nothing. | ruled |
| F14 | Every mark and comment the human makes is saved at once into the design's folder (one file per step: current changes). Run Round turns that file into the review that is sent. | ruled |
| F15 | Every round of every step is kept on disk; the rounds of a step that starts again (F11) are moved into a sub-folder of the step, never deleted, and no longer shown. The round strip and bringing an old round back work as in the mock. | ruled |
| F16 | A sent review stays on disk beside its round. It is never shown on the page (a comment lives for one round). | ruled |
| F17 | When the server comes back and the state file says a round was running, it checks in this order. (1) The new round file is there and passes the checks: it is served as the new round and nothing is run again. (2) The worker's process is still alive: the server waits for it. (3) Neither: the server runs the round again by itself, once, on the same session, from the last good round and the review, and tells the worker it was cut off. If that also dies, the round is marked stopped and the human decides. For check (2) the state file names the process that runs the round. | ruled |
| F18 | The application brings six skills. Three are phase skills, for building. **Zones planner**: the first round and the reviews; it cuts the feature by the engineering areas of the system it touches, not by the steps of its flow, and does no deep reading of the code. **Map start**: the map worker's first round, from the accepted zones, with no review yet; it analyses the code thoroughly and at length through sub-agents that return summaries (one per aspect of the analysis, if not one per zone), feels the water and lays the first ring. **Map round**: every later round including the closing one; it applies the review, looks at the whole picture and reads more code where needed. One is the sharp tool the others use, the **map-structure skill**: purely technical and about the map's structure only. It explains every element of the map, the operations allowed on it, the eleven rules the class checks and how each feature of the map works; it holds together the code that checks the rules, the Pydantic types and the merge program (F19). The fifth is **task breakdown** (F9), for the builder, and the sixth is **task review**, for the reviewer (D5). All are kept inside the application's own repository, which every Claude Code call loads as a plugin folder, so they are real skills of the session. Nothing is installed in the picked project or in the personal skills folder. A skill is fixed inside a version of the application. | ruled |
| F19 | The map-structure skill comes with a small program for the mechanical part of a round. It applies the human's marks by fixed rules (an approval, a rejection with what hangs under it flagged, a fork choice, a zone rename, the settings, the round number) and copies every untouched decision exactly as it was. The worker never rewrites the whole map by hand. The program is only a helper against slips on a large map; intelligence, not a mechanical script, takes care of each round. | ruled |
| F20 | The worker owns the round. After the marks are applied it looks at the whole picture: it is the only one, beside the human it helps, who can see that an approval, a removal and its own reading of a comment do not fit together, and that a rethinking or a change elsewhere in the map is needed. The thinking part is the worker's: new decisions that reflect the human's comments and adapt to how he thinks, rewording, clarifications he asked for (also a vague "I don't think this is good" or "I have no idea what this is"), answers to comments, what to trim, the round's report. | ruled |
| F21 | The worker moves like a grill, down the tree: first the decisions everything else leans on, deeper only where the ground is settled, in several zones at once when that makes sense. All its settings drive it: the agent runway says how far below not-yet-approved decisions it may build, and the most new decisions per round caps the size. It stops on purpose, not only when the settings stop it. A fork is kept for what makes or breaks the design; not every question becomes a fork, or the map would be a grill with pictures. Fifty decisions built on a weak root decision are a failure. All of this behaviour lives in the two map skills, in one dedicated place of each: tuning it means editing the skill, not the application's code, as far as that is feasible. | ruled |
| F22 | The worker stays close to the code. Map start analyses it thoroughly through sub-agents; the analysis that matters for the feature is saved in files in the design's folder and can be read again later. That does not stop a worker from reading more code: later map rounds go deeper where a decision needs it. A decision that rests on something existing in the code says where, in one line of its Why text. A decision about something brand new says nothing. | ruled |
| F23 | Models: the workers use Fable 5.2, falling back to Opus 5.5 when it is not available. Code analysis is always done by Opus 5.5, not Fable. Tests never fake Claude Code: every test that needs a worker runs the real one, with Opus 5.5. Such tests are few, only the end-to-end kind, and never run with the ordinary tests, so they do not eat the budget. | ruled |
| F24 | The website shows a log of the whole design, for every step, one line per event, each with its time: a round started, arrived, failed its checks and went back by itself, was shown as failed, was stopped, was run again, the server picked a round up after a restart, a step was accepted or reopened, and each step of the two agents of the task breakdown (D6). The log is a file in the design's folder, so it survives a restart. Owner, 2026-11-29. | ruled |
| F25 | A step already passed can be looked at without reopening it (F11): its name in the top bar is a link, the idea and the running mode included. The screen is read-only, one line says which step is looked at with a button back to the current step, and nothing is sent that changes anything. It works in the middle of a round too: the running row and Stop stay. Owner, issue #3, 2026-11-30. | ruled |
| F26 | The round's list of changes (C8 in `docs/design-brief.md`) shows in the top bar, behind a button named for the round ("Round 4: what changed"). It opens inside the bar like the Log and pushes the page down, with a scroll of its own; unlike the Log it stays open while the human works on the map. A round that arrives marks the button until he opens it once; it never opens by itself. It shows with the map only (the map step, or the map looked at from a later step); a round without a list has no button. There is no mock of it. Issue #2. | proposed |
| F27 | The browser remembers the project folders opened lately and the folder its picker showed last, to offer them on the opening page. It is a convenience of that browser only: nothing about a design is kept there, and F13 holds. | proposed |
| F28 | A design can be deleted from the opening page, with the trash button of its row, after a question. Its folder is removed from the project; its Claude Code sessions are not touched. It is refused while a round runs on that design. The name is then free for a new design. Owner, 2026-12-01. | ruled |

Known about F2: a continued session gets back its whole conversation (messages, tool calls, results). Session files are kept 30 days by default. The server runs with no `ANTHROPIC_API_KEY` set, so the owner's login is used. Proven on real sessions: `scripts/proof_headless.md`.

## State of the build

- Built: Basic mode, all six steps, on a Python server with the mock's page turned into the real map. How to start it: `README.md`.
- Not built: Advanced mode (it waits for C4), a verifier agent for map rounds (B2), a step for prototyping (A9).
- The plan and its history are in `.devflow-visual/` (spec, plan, progress, ledger).
