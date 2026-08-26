"""A tiny module with one bug in it. Fixing it is the example task."""

import re

_NON_WORD = re.compile(r"[^a-z0-9]+")


def slugify(title: str) -> str:
    """Turn a title into a URL slug: 'Hello, World!' -> 'hello-world'."""
    slug = _NON_WORD.sub("-", title.lower())
    return slug
