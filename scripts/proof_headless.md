# Proof of the Claude Code calls: findings

Run on 2026-11-29 with `uv run python scripts/proof_headless.py`, Claude Code 2.1.332, Opus 5.5, on a throwaway copy of `tests/sample_project`. Every check passed. The raw answers of a run are written to `scripts/proof_headless_findings.json` (not committed).

| What | Result | How |
|---|---|---|
| Start with no terminal, read the session id | Works | `claude -p "<prompt>" --output-format json --model <model>`; the answer is one JSON object with `session_id`, `result`, `is_error`. |
| Continue by id, memory kept | Works | Add `--resume <id>`. The session id stays the same after every continue. |
| Watch it work | Works | `--output-format stream-json --verbose`: one JSON event per line. An `assistant` event with a `tool_use` block gives the live line (tool name and input). Other kinds seen: `system`, `user`, `result`, `rate_limit_event`. |
| Stop a running call | Works | An interrupt signal (SIGINT) to the call's process group. It ended within seconds, with a final `result` event and exit code 0. |
| Continue after a stop | Works | Same `--resume <id>`; it still remembered the first call. |
| Write inside the design's folder | Works | No prompt, no refusal. |
| Write outside the design's folder | Not refused | The worker runs with the owner's normal settings. Owner's ruling, 2026-11-29: leave it so; no refusal mechanism is built. |
| Asked model does not exist, no fallback | Fails cleanly | Exit code 1 at once (Claude Code reported under a second); the JSON has `is_error: true` and the reason in `result`. |
| Asked model does not exist, with `--fallback-model` | Works | The fallback model answered; `modelUsage` names the model really used. |
| The workers' model, Fable 5.2 | Available | `--model claude-fable-5-2 --fallback-model claude-opus-5-5` answered with Fable. |

## What the worker runner (part 1B) must take from this

- **Exit code 0 does not mean a round was delivered.** A stopped call also ends with 0. The round is delivered only when its file is there and passes the checks.
- **A failed call is told by `is_error` or a non-zero exit**, with the reason in `result`.
- **Start each call in its own process group** and send the stop to the group. Not checked here: that a worker's own sub-processes die with it.
- **Clean the environment**: no `ANTHROPIC_*` (so the owner's login is used) and no `CLAUDE*` variables (so a worker started from inside another Claude Code session is not taken for its child).
- **Which model really ran** is in `modelUsage` of the final answer.
- Not tried: a real case of Fable being unavailable (only a model name that does not exist), and sessions older than 30 days.
