# Dragonpit quorum: what we know

Facts about Dragonpit layer 2 (quorum), gathered on 2026-11-25 by two agents that read the code on `main` and past runs, then corrected by the owner. A quorum is a planned building block of the application around the map. Layer 3 (graphs) is not covered. Do not read Dragonpit's code into a session; send an agent.

The detail on structured outputs, their gaps and a feature request is in `docs/quorum_structured_outputs.md`.

## What a quorum is

- A general way to arrange a discussion between several Claude Code sessions (seats) and one human, in one Zulip topic. Most quorums are collaboration.
- Config and inputs direct the talk; the agents have the agency to act. Guardrails are light. Agents and the manager can misbehave; the human can halt the talk and redirect.
- It ends with a verdict, pass or fail, plus a filled output.
- Past runs showed that agents with roles, also with contradicting starting positions, give great results when they work together willingly under supervision.
- Why it beats one session: each seat has its own role and state of mind, and gets a "contra" from the others. Left alone for an hour, seats reach conclusions one session does not.

## Who takes part

- **Manager**: gives the turn to one seat at a time, counts turns and minutes, calls the human when stuck, writes the record, closes. It never concludes for the proposer. Its turn messages can be long. It should push for a conclusion only when the turn or time cap is near.
- **Seat**: a name, a role (free text), a personality (an agent file) and a model. Speaks only when given the turn, one message per turn. Told to change its mind on evidence.
- **Proposer**: any seat, or the manager. Only the proposer gives the verdict.
- **Scribe**: silent; writes short summaries of each turn for the run page.
- **Human**: free text to the manager in the topic. Can take control and direct any seat, give control back, stop, change a setting, and at the end accept, overrule or send back.

## How it is shaped is a choice, not a rule

- Speaking order: fixed, or the manager picks.
- The turn cap and the time cap are each optional. In past runs they never tripped; they are a safety net.
- Opposed roles are one design ("argue for" / "argue against", each naming the strongest objection to its own side). Sides can also be told to keep talking until they agree. Winner 16 did not use opposed roles.
- Fact seats speaking first was a manager's choice in one run, not a custom.

## Inputs

- Inputs are typed fields declared per quorum; their values are given per run. All seats read them. An input of type path is a file the seats read before their first turn.
- A brief is an ordinary input of type path, added to a quorum or not. It has no special standing. It sets the quorum up for the discussion and usually carries: why we meet, scope, what must not be lost, how to judge, what to answer, sometimes the plan of the talk.
- Keep briefs short. The longest found was about 1,100 words; the owner wants much shorter.
- Other per-run material: `folder` (where every bot starts) and `documents` (files a seat's raised question is checked against).
- Seats can write files: in their own run folder, or where the brief says.

## Output: structured, and checked

- The quorum's output is a class: a name plus a JSON schema. The proposer fills it as one JSON block in the verdict.
- Code checks it twice with a full JSON Schema check. A wrong output goes back to the proposer with the exact fault named; a second miss goes to the human.
- It is stored as plain JSON in the run's `record.json` and returned by `GET /api/runs/<id>`.
- The site's field builder allows one level of nesting only (a list of records with plain fields). The map goes deeper.
- A ready nested JSON schema, given directly and not through the site, is accepted and checked today. The map's shape was tried against the real checking code: it passed, and a bad value was named exactly. A schema printed by a Pydantic class of the full map was also tried against the real code: the backend accepts it, saves it, and checks good and bad values correctly. So any Pydantic class whose fields have descriptions can be the output.
- The one-level limit in the site's field builder is a deliberate choice of the owner, not an oversight.
- Today the site cannot open or show a quorum with such an output, and the opening message shows only the top-level fields.
- Direction (owner): declare the class in our code, make it available to the quorum config, and let Dragonpit's UI treat it opaquely by class name. A small Dragonpit feature.
- A schema cannot check cross-references (an id that `depends_on` names exists; nothing depends on a prototype). Not critical: a seat can run a checker before submitting, and the brief can tell the manager to verify.

## The human's part is a virtue

- With "wait on pass", the manager holds a pass until the human answers. Sending back a pass that is right in structure but weak in quality, and directing seats one by one, produced several of the best results.
- "Fail" also covers "the human did not take the result". It does not mean the quorum worked badly: the hyped-clip run was an extremely hard task, did very well, and was closed by the owner.

## Running it

- A run starts through the server's local web address: save the quorum, then `POST /api/run`; follow with `GET /api/runs/<id>` (states: running, waiting, pass, fail, crashed). Read in the code, not tried from a script.
- A run needs the Dragonpit server, a herdr session, Zulip, and a folder that Claude Code already trusts.
- The human's answers go only through Zulip.
- One run is one quorum; nothing chains quorums in layer 2.
- Each run uses fresh bots with no memory of earlier runs.
- Real debates took about 25 to 50 minutes and 15 to 80 turns; small ones 2 to 10 minutes. Every seat, the manager and the scribe is a full Claude Code session; cost is not measured.
- 7 of 34 runs crashed, all at startup.

## Not decided

How a round of the map uses a quorum. The owner will lead this discussion.
