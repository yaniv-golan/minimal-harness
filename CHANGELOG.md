# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-08-27

### Added

- Initial extraction of the harness from section 8 of the essay *Coding-Agent
  Harnesses in 2026*: `run_bash`, `call_model`, `run_agent`, and the `Result`
  terminal states (`submitted`, `stopped_early`, `truncated`, `step_limit`,
  `error`).
- Packaging as `minimal-harness`, with a `mini-harness` console script and
  `python -m minimal_harness` entry point.
- Test suite covering shell execution, output truncation, the child environment,
  the process-group kill, both budgets, and all five terminal states, using a stub
  client so no API key is needed.
- CI on Python 3.10-3.13 (ruff + pytest), plus `SECURITY.md` and `CONTRIBUTING.md`.

### Changed — packaging differences from the essay listing

- The `OpenAI` client is constructed lazily by `client()` instead of at import time,
  so the module can be imported and tested without `OPENAI_API_KEY` set.
- The `if __name__ == "__main__":` block became `main(argv=None) -> int`, so it can
  serve as a console-script entry point. It now prints a usage line and returns `2`
  when given an empty task.
- The command timeout and output truncation limit became the named constants
  `COMMAND_TIMEOUT` and `MAX_OUTPUT_CHARS`.
- The `# mini_harness.py` header comment became a module docstring.
- `from __future__ import annotations` was added. It is not required at
  `requires-python = ">=3.10"`, where PEP 604 unions already evaluate at runtime;
  it is there for consistency with the rest of the package.

### Changed — behavior differences from the essay listing

- `error` is a fifth terminal state. `OpenAIError`, `json.JSONDecodeError`, and
  `OSError` end the run under a named outcome instead of unwinding as a traceback.
  The process still exits `1`, as it does for every non-`submitted` outcome.
- The loop runs `for step in range(MAX_STEPS + 1)`, inspecting one more response
  than it allows actions, so a `submit` arriving in the final response is honoured
  rather than discarded as `step_limit`.
- A wall-clock budget, `RUN_DEADLINE`, bounds a run alongside the step cap, and
  `REQUEST_TIMEOUT` bounds each API call. A step is not a fixed amount of time, so
  a step cap on its own does not bound one.
- The status check requires `response.status == "completed"` rather than excluding
  `"incomplete"`, so a status the loop has never heard of is a `truncated` outcome
  rather than a silent success.
- `run_bash()` builds the child environment from an allowlist (`PATH`, `HOME`,
  `LANG`) instead of copying `os.environ` and deleting `OPENAI_API_KEY`, and runs
  `bash --noprofile --norc -c`: a non-interactive shell still sources whatever
  `BASH_ENV` points at.
- A timed-out command is killed by process group (`start_new_session=True` plus
  `os.killpg`), so a shell's children do not outlive the shell.

The tool schemas and the instructions are unchanged from the essay listing.

[0.1.0]: https://github.com/yaniv-golan/minimal-harness/releases/tag/v0.1.0
