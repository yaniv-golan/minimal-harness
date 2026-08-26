# Contributing

Thanks for taking a look. A note on scope first, because it shapes what gets merged.

## Scope

This repository is a **teaching artifact**: the smallest coding-agent harness that
still demonstrates the real mechanism. Its value is that it fits in one reading.

Pull requests that make the loop clearer, more correct, or better explained are very
welcome. Pull requests that add features — sandboxing, retries, event logs, planning,
multi-agent structure, provider abstraction — are almost certainly out of scope, even
when they are good ideas. Those belong in the ["What this harness deliberately does
not solve"](README.md#what-this-harness-deliberately-does-not-solve) list, which
exists precisely so the code does not have to grow them.

If you are unsure, open an issue before writing code.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest
ruff check .
ruff format --check .
```

The tests use a stub client and never contact the API, so no key is required. CI
runs the same three commands on Python 3.10 through 3.13.

## Pull requests

- Keep the diff small and the reasoning in the PR description.
- If you change behavior, update `README.md` and add or adjust a test.
- If you change something the essay explains, update the corresponding README
  section too — the code and the explanation are meant to stay in step.
