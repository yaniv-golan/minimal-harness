# broken-repo

A disposable fixture for `minimal-harness`. `slugify()` does not strip the leading
and trailing separators the tests expect, so `python -m pytest -q` fails here.

Copy it somewhere throwaway before pointing the harness at it — the agent gets a real
shell in this directory.
