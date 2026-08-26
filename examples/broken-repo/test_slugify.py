from slugify import slugify


def test_basic():
    assert slugify("Hello, World!") == "hello-world"


def test_collapses_runs_of_separators():
    assert slugify("a   --  b") == "a-b"


def test_strips_leading_and_trailing_separators():
    assert slugify("  Wrapped in spaces  ") == "wrapped-in-spaces"


def test_leaves_clean_input_alone():
    assert slugify("already-a-slug") == "already-a-slug"
