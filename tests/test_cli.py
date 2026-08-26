from __future__ import annotations

from openai import OpenAIError

from minimal_harness import harness

from .conftest import FakeResponse, FunctionCall, Message


def test_submitted_run_exits_zero(fake_client, capsys):
    fake_client(
        FakeResponse(output=[FunctionCall("submit", {"summary": "Done.", "evidence": "pytest"})])
    )

    assert harness.main(["fix", "the", "tests"]) == 0

    out = capsys.readouterr().out
    assert "[submitted] Done." in out
    assert "evidence: pytest" in out


def test_non_submitted_run_exits_non_zero(fake_client, capsys):
    fake_client(FakeResponse(output=[Message()], output_text="I cannot help with that."))

    assert harness.main(["fix", "the", "tests"]) == 1
    assert "[stopped_early]" in capsys.readouterr().out


def test_an_empty_task_is_a_usage_error(capsys):
    assert harness.main([]) == 2
    assert "usage:" in capsys.readouterr().err


def test_an_error_run_exits_non_zero_and_names_the_failure(fake_client, capsys):
    fake_client(OpenAIError("connection reset"))

    assert harness.main(["fix", "the", "tests"]) == 1
    assert "[error] OpenAIError: connection reset" in capsys.readouterr().out
