# Examples

## `broken-repo/`

A three-file repository with one deliberately broken function and a test suite that
catches it. It exists so you can watch the loop do a full cycle — inspect, edit,
run tests, `submit` — on something disposable.

```bash
cp -r examples/broken-repo /tmp/broken-repo   # never point the harness at the original
export HARNESS_ROOT=/tmp/broken-repo
export OPENAI_API_KEY="..."

mini-harness "Run the tests, fix the implementation so they pass, and rerun them."
```

A good run ends with `[submitted]` and an `evidence:` line naming the test command.
Then check the claim yourself, which is the part the harness does not do for you:

```bash
cd /tmp/broken-repo && python -m pytest -q && git diff
```

The failure worth watching for is a `submitted` run whose evidence does not actually
reproduce — for instance because the test was weakened rather than the implementation
fixed. `submit` converts an inference into a claim; checking the claim is still yours.

The non-`submitted` outcomes are hard to provoke by prompt alone: with this
instruction scaffold and a current model, the agent finds something to do and does
it. `step_limit` is the exception — set `MAX_STEPS = 1` and rerun the task above. For
the others, the deterministic demonstration is the test suite:

```bash
python -m pytest tests/test_run_agent.py -v -k "stopped_early or empty_response or truncated or step_cap"
```
