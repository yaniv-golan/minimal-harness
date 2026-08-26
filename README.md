# minimal-harness

**The smallest coding-agent harness worth studying.** One shell tool, one explicit
`submit` tool, a bounded loop, and five distinct terminal states — in about 200
lines of Python.

```
task -> model -> tool request -> execute tool -> return observation -> model -> ... -> submit
```

A coding-agent harness is a distinct layer from the model. The model never
executes anything: it emits a typed request, and application code decides whether
and how that request becomes an action, records the result, and determines whether
another turn is allowed. This repository is that layer, reduced to the parts you
cannot remove and still have a working agent.

> [!WARNING]
> This is a **minimal** harness, not a secure one. `cwd=ROOT` is a working-directory
> convention, not a sandbox. Run it only in a disposable container, VM, or checkout.
> See [SECURITY.md](SECURITY.md).

## What it is made of

A single shell tool is enough to demonstrate the mechanism, because it lets the
model inspect files, edit them, and run tests. One more tool is needed for a reason
that is easy to miss: something has to let the model say the work is finished,
because the absence of a tool call does not mean that.

So the shortest version worth studying needs six things:

1. **instructions** that define the role and stopping behavior;
2. **tool schemas** the model can call;
3. **host code** that actually executes the tool;
4. **a loop** that returns each result to the model;
5. **an explicit signal** the model sends when it believes the task is done; and
6. **hard stop conditions** for every way a run can end without that signal.

## Install

```bash
git clone https://github.com/yaniv-golan/minimal-harness
cd minimal-harness
pip install -e .
```

## Run it

Use a disposable checkout or, preferably, a disposable container or VM:

```bash
export OPENAI_API_KEY="..."
export HARNESS_ROOT="/path/to/disposable/repository"

mini-harness "Find the failing tests, fix the implementation, and rerun the tests."
```

The harness reads `OPENAI_API_KEY` from the environment and does **not** load a
`.env` file. If you keep the key in one, source it first:

```bash
set -a; . ./.env; set +a
```

`python -m minimal_harness "..."` is equivalent if the console script is not on your
PATH. To run straight from a clone with nothing installed but `openai`, use
`PYTHONPATH=src python -m minimal_harness "..."` — the src layout means the package
is not importable from the repository root otherwise.

The process exits `0` only when the agent called `submit`, `1` for every other
terminal state, and `2` for a usage error — so it composes with CI and shell
pipelines.

### Try it on the example

[`examples/broken-repo/`](examples/broken-repo) is a four-test fixture with one
deliberate bug, so you can watch a full cycle — inspect, edit, run tests, `submit` —
on something disposable. See [`examples/README.md`](examples/README.md).

### Configuration

| Variable         | Default   | Meaning                                          |
| ---------------- | --------- | ------------------------------------------------ |
| `OPENAI_API_KEY` | *(none)*  | Required. Never reaches a child process.         |
| `OPENAI_MODEL`   | `gpt-5.6` | Model alias passed to the Responses API.         |
| `HARNESS_ROOT`   | `.`       | Working directory for the agent's shell commands. |

#### API key permissions

The harness calls exactly one endpoint, `POST /v1/responses`. A
[restricted key](https://platform.openai.com/api-keys) needs a single permission:

| Permission                                        | Setting   |
| ------------------------------------------------- | --------- |
| Model capabilities → Responses (`/v1/responses`)  | **Write** |
| Everything else                                   | `None`    |

`List models` is not needed — the harness passes `OPENAI_MODEL` straight through
rather than looking it up. `Prompts` is not needed either: `INSTRUCTIONS` is sent
inline with each request, not stored server-side. Response chaining via
`previous_response_id` happens inside the same `responses.create` call and adds no
scope. The test suite stubs the client and needs no key at all.

Step, output, and time budgets are module constants in
[`src/minimal_harness/harness.py`](src/minimal_harness/harness.py): `MAX_STEPS`,
`MAX_OUTPUT_CHARS`, `COMMAND_TIMEOUT` (per shell command), `REQUEST_TIMEOUT` (per
API call), and `RUN_DEADLINE` (wall-clock, for the whole run).

## What each part contributes

- **`INSTRUCTIONS`** — *model-facing scaffold.* Defines the role, workspace,
  expected behavior, the scope boundary, and the informal completion condition.
- **`TOOLS`** — *action contract.* The JSON schemas tell the model which actions
  exist and what arguments each requires. Two are enough: one that changes the
  world, and one that ends the run.
- **`run_bash()`** — *executor.* This is where probabilistic model intent becomes a
  consequential operating-system action. It runs the command in its own process
  group, so a timeout kills the whole tree rather than the one shell whose children
  keep running unsupervised.
- **`for step in range(MAX_STEPS + 1)`** — *control loop and budget.* Repeated
  chances to observe, act, and recover, without an unbounded run. The `+ 1` inspects
  one more response than it allows actions, so a `submit` arriving in the final
  response is honoured rather than thrown away with the budget. `RUN_DEADLINE` bounds
  the run in the other dimension, because a step is not a fixed amount of time.
- **`function_call_output`** — *observation channel.* Exit codes and terminal output
  become evidence available to the next model turn.
- **`previous_response_id`** — *in-run context continuity.* It continues the current
  response chain. It is not durable project memory, and not a substitute for git,
  files, and event logs. It requires `store: true` (the default), retains responses
  for 30 days, and still bills every earlier input token in the chain.
- **`submit`** — *the completion signal.* Finishing is an action the model takes,
  with a summary and a named piece of evidence attached, rather than something the
  harness infers from silence.
- **No tool call** — *an outcome, not a success.* A response with no tool call means
  the model stopped talking. It may be stuck, asking a clarifying question,
  refusing, or reasoning aloud. The loop records `stopped_early` and exits non-zero.
- **`response.status`** — *did the generation actually finish.* A response truncated
  at the output-token limit comes back as `incomplete` with no tool call. The loop
  requires `completed` rather than testing for `incomplete`, so a status it has never
  heard of is an outcome and not a silent success. Without this check, a run cut off
  mid-sentence is indistinguishable from a clean finish.
- **`Result.outcome`** — *five terminal states, not one.* `submitted`,
  `stopped_early`, `truncated`, `step_limit`, and `error` are different events
  deserving different responses. Collapsing them into a returned string is how a
  harness comes to report failure as success. `error` is the operational one: an API
  or operating-system failure ends the run under its own name rather than as a
  traceback out of the loop.
- **`ROOT`** — *workspace convention, not isolation.* It sets the working directory;
  it does not confine the process to that directory.
- **An allowlisted `env`, and `bash --noprofile --norc -c`** — *a deliberate detail.*
  The child gets `PATH`, `HOME`, and `LANG`, not a copy of the parent environment with
  one key deleted — a denylist has to enumerate every secret that will ever be set.
  The shell flags are the other half: a non-interactive shell still sources whatever
  `BASH_ENV` points at, and a login shell re-sources the operator's profile files,
  either of which can restore what was just withheld.

## Why "no tool call" is not "done"

The naive version of this loop treats any response without a tool call as the final
answer. That is the shape most people write first, and it is worth being precise
about why it is wrong.

"No tool call" is a statement about the API turn. "The task is complete" is a
statement about the world. A loop that equates them will report success when the
model asked a clarifying question, when it refused, when it narrated a plan without
acting, and when the generation was truncated mid-sentence by the token limit.

Real harnesses do not make this equation. They use an explicit terminal action, a
typed stop reason, or both:

| Harness | How a run ends | What a text-only response means |
| --- | --- | --- |
| [SWE-agent](https://github.com/SWE-agent/SWE-agent) | The model runs a `submit` tool emitting a sentinel string, which sets `done` | Not completion; the loop continues |
| [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent) | The model echoes `COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`, which the environment turns into a `Submitted` exception | An error fed back to the model — *"Expected exactly 1 action, found 0"* — retried up to a cap |
| [OpenHands](https://github.com/All-Hands-AI/OpenHands) | The model calls a `finish` tool, producing a typed `AgentFinishAction` | Not a terminal state |
| Anthropic Messages API | The loop keys on `stop_reason`, distinguishing `end_turn` from `max_tokens`, refusal, and `pause_turn` | Depends which stop reason; they are not interchangeable |
| Claude Agent SDK | The loop does end when no tool calls remain, but emits a typed `ResultMessage` carrying `success`, `error_max_turns`, or `error_max_budget_usd` | Ends the loop, but the outcome is labelled rather than assumed |

mini-swe-agent is the sharpest illustration: it treats a response containing zero
actions as a *format error* and sends it back to the model. Where the naive loop
sees completion, a production harness sees a malformed turn. Research on
long-running agents names the same failure — "premature task completion" — and
answers it the same way, with an explicit completion tool plus checks that run
before the exit is allowed.

There is one more reason the explicit tool earns its place. A submission carries
structure: a summary, and a claim about which command proves the work. That gives
the next stage in the pipeline — a reviewer, a policy gate, a human — something to
check. A bare final message gives it a paragraph of prose.

## What this harness deliberately does not solve

The code is runnable, but it should not be run directly on a valuable host or
repository. `cwd=ROOT` is not a sandbox: a command can use absolute paths, traverse
parent directories, access the network, invoke installed programs, read other
environment variables or credentials, and delete data available to the launching
user. The allowlisted child environment keeps the harness from handing over the
secrets it happens to be holding; it stops nothing that reads them back from a file,
a keychain, or a credential helper.

It also lacks:

- approval gates and path- or command-level policy;
- a container, VM, syscall policy, or network boundary;
- durable event logs, resumability, and crash recovery;
- git checkpoints, rollback, and write-conflict handling;
- context compaction and long-term state;
- retries for transient API and tool failures;
- independent verification or a human/policy merge gate;
- token, monetary, and per-tool budgets beyond the step cap, the per-command
  timeout, and the wall-clock deadline;
- model-specific adapters and regression tests;
- tracing, attribution, security review, and incident recovery.

The completion criterion remains weak even with an explicit `submit`. The same model
that generated the change still decides when to call it, and it supplies its own
evidence. Nothing here requires that the named command was actually run, that it
exited zero, that it was the right test, or that the test suite was not quietly
weakened first. Making completion explicit converts an inference into a claim; it
does not verify the claim. A production harness re-runs the cited evidence itself,
in a clean environment, and treats a submission whose evidence does not reproduce as
a failed run.

The instructions also carry the only scope control in the program. Without the line
forbidding unrequested edits, asking this harness a question — *"Is this code
good?"* — produces a correct, minimal code change and a submission, because nothing
in the role framing distinguishes an assessment from a work order. Adding the line
stops it, but it is a soft control: the model complies because it was asked to, and
no part of the harness prevents a write. The deterministic version of the same check
lives outside the loop — run against a git worktree and reject a question-only run
whose diff is non-empty.

## From the minimal loop to a production harness

A sensible hardening order:

1. **Isolate execution.** Ephemeral container or VM, explicit filesystem mount,
   restricted network policy, resource limits, credentials injected only when needed.
2. **Narrow authority.** Replace the unrestricted shell with purpose-specific tools
   where practical, or put a policy layer in front of shell commands, file writes,
   network calls, secrets, and state-changing APIs.
3. **Make the task executable.** Translate the issue into allowed scope, forbidden
   changes, required tests, completion evidence, budgets, and an escalation path.
4. **Create durable recovery points.** Clean branch or worktree, incremental
   checkpoints, retained diffs and artifacts, every run restartable from state.
5. **Externalize the session.** Append-only event log of prompts, tool calls,
   outputs, approvals, model/configuration identifiers, costs, and artifacts. Treat
   summaries as derived views, not the source of truth.
6. **Ratchet deterministic verification.** Formatting, type checks, unit and
   integration tests, build steps, security checks, runtime probes. Do not let the
   agent delete or silently weaken the evidence that caught its change.
7. **Separate generation from judgment.** A fresh-context reviewer, deterministic
   evaluator, policy service, or human gate for properties the generator should not
   certify itself.
8. **Add recovery and escalation.** Retries, backoff, stuck-run detection, partial
   results, rollback, operator interruption, a safe terminal state.
9. **Adapt by model.** Version prompts, tool schemas, planning conventions, and
   context policies per model; test adapter changes on held-out repositories.
10. **Turn traces into an improvement loop.** Cluster recurrent failures, encode
    fixes in tests, hooks, repository guidance, tool constraints, and policies, then
    regression-test those harness changes against both prior successes and failures.

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check .
ruff format --check .
```

The test suite uses a stub client and never contacts the API, so no key is needed.

## Provenance

The harness code is extracted from section 8, *"The smallest working coding
harness"*, of the essay **Coding-Agent Harnesses in 2026**, as are the explanations
of what each part contributes, why "no tool call" is not "done", what the harness
does not solve, and the hardening order. The installation, configuration, and
development sections are specific to this repository.

The tool schemas and the instructions are identical to the essay listing. The
packaged module has moved ahead of it, first in packaging and then in behavior;
[CHANGELOG.md](CHANGELOG.md) lists every difference. In outline:

- **packaging** — a lazily constructed API client, so importing needs no key; a
  `main()` function that can serve as a console entry point, returning `2` on an
  empty task; named budget constants; a module docstring; and
  `from __future__ import annotations`.
- **behavior** — a fifth terminal state, `error`, for API and operating-system
  failures; a wall-clock `RUN_DEADLINE` and a per-request timeout alongside the step
  cap; a loop that inspects one more response than it allows actions, so a
  final-response `submit` counts; a status check that requires `completed` rather
  than excluding `incomplete`; an allowlisted child environment in place of a copy
  of `os.environ` with one key deleted; and a timeout that kills the command's whole
  process group.

## License

[MIT](LICENSE)
