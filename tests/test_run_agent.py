"""The five terminal states, which are the whole point of the loop."""

from __future__ import annotations

import json
from types import SimpleNamespace

from openai import OpenAIError

from minimal_harness import harness

from .conftest import FakeResponse, FunctionCall, Message


def test_submit_ends_the_run_with_evidence(fake_client):
    fake_client(
        FakeResponse(
            output=[
                FunctionCall("submit", {"summary": "Fixed the parser.", "evidence": "pytest -q"})
            ]
        )
    )

    result = harness.run_agent("fix it")

    assert result == harness.Result("submitted", "Fixed the parser.", "pytest -q")


def test_tool_result_is_returned_to_the_model(fake_client, workspace):
    api = fake_client(
        FakeResponse(output=[FunctionCall("bash", {"command": "echo hi"}, call_id="call_a")]),
        FakeResponse(output=[FunctionCall("submit", {"summary": "done", "evidence": "echo hi"})]),
    )

    assert harness.run_agent("look around").outcome == "submitted"

    second_request = api.calls[1]
    assert second_request["previous_response_id"] == "resp_1"
    (observation,) = second_request["input"]
    assert observation["type"] == "function_call_output"
    assert observation["call_id"] == "call_a"
    assert json.loads(observation["output"])["output"].strip() == "hi"


def test_a_text_only_response_is_stopped_early_not_success(fake_client):
    fake_client(FakeResponse(output=[Message()], output_text="Which file did you mean?"))

    result = harness.run_agent("fix it")

    assert result.outcome == "stopped_early"
    assert result.text == "Which file did you mean?"


def test_an_empty_response_still_reports_stopped_early(fake_client):
    fake_client(FakeResponse(output=[]))

    assert harness.run_agent("fix it") == harness.Result("stopped_early", "(no message)")


def test_a_truncated_generation_is_not_an_answer(fake_client):
    fake_client(
        FakeResponse(
            output=[],
            status="incomplete",
            incomplete_details=SimpleNamespace(reason="max_output_tokens"),
            output_text="I have finished the",
        )
    )

    result = harness.run_agent("fix it")

    assert result.outcome == "truncated"
    assert "max_output_tokens" in result.text


def test_the_step_cap_stops_an_unbounded_run(fake_client, monkeypatch):
    monkeypatch.setattr(harness, "MAX_STEPS", 3)
    fake_client(*[FakeResponse(output=[FunctionCall("bash", {"command": "true"})])] * 4)

    result = harness.run_agent("loop forever")

    assert result.outcome == "step_limit"


def test_an_unknown_tool_is_reported_back_to_the_model(fake_client):
    api = fake_client(
        FakeResponse(output=[FunctionCall("teleport", {"command": "away"}, call_id="call_z")]),
        FakeResponse(output=[FunctionCall("submit", {"summary": "ok", "evidence": "true"})]),
    )

    assert harness.run_agent("do something odd").outcome == "submitted"

    (observation,) = api.calls[1]["input"]
    assert json.loads(observation["output"]) == {"error": "Unknown tool: teleport"}


def test_every_request_carries_the_tool_contract(fake_client):
    api = fake_client(
        FakeResponse(output=[FunctionCall("submit", {"summary": "ok", "evidence": "true"})])
    )

    harness.run_agent("fix it")

    request = api.calls[0]
    assert request["input"] == "fix it"
    assert request["parallel_tool_calls"] is False
    assert [tool["name"] for tool in request["tools"]] == ["bash", "submit"]


def test_an_unrecognised_status_is_not_a_silent_success(fake_client):
    fake_client(FakeResponse(output=[], status="failed"))

    result = harness.run_agent("fix it")

    assert result.outcome == "truncated"
    assert "failed" in result.text


def test_a_submit_in_the_final_response_is_honoured(fake_client, monkeypatch):
    """The loop inspects MAX_STEPS + 1 responses, so the last one still counts."""
    monkeypatch.setattr(harness, "MAX_STEPS", 2)
    api = fake_client(
        FakeResponse(output=[FunctionCall("bash", {"command": "true"})]),
        FakeResponse(output=[FunctionCall("bash", {"command": "true"})]),
        FakeResponse(output=[FunctionCall("submit", {"summary": "Fixed.", "evidence": "true"})]),
    )

    result = harness.run_agent("fix it")

    assert result == harness.Result("submitted", "Fixed.", "true")
    assert len(api.calls) == 3


def test_the_wall_clock_deadline_stops_a_run_the_step_cap_would_allow(fake_client, monkeypatch):
    clock = iter([0.0, harness.RUN_DEADLINE + 1.0])
    monkeypatch.setattr(harness, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    api = fake_client(
        FakeResponse(output=[FunctionCall("bash", {"command": "true"})]),
        FakeResponse(output=[FunctionCall("submit", {"summary": "done", "evidence": "true"})]),
    )

    result = harness.run_agent("take too long")

    assert result.outcome == "step_limit"
    assert "Wall-clock" in result.text
    assert len(api.calls) == 1  # the scripted submit was never reached


def test_an_api_failure_is_an_error_outcome_not_a_traceback(fake_client):
    fake_client(OpenAIError("connection reset"))

    result = harness.run_agent("fix it")

    assert result == harness.Result("error", "OpenAIError: connection reset")


def test_a_failure_partway_through_a_run_is_still_an_error_outcome(fake_client):
    fake_client(
        FakeResponse(output=[FunctionCall("bash", {"command": "true"})]),
        OpenAIError("gateway timeout"),
    )

    assert harness.run_agent("fix it").outcome == "error"


def test_malformed_tool_arguments_are_an_error_outcome(fake_client):
    malformed = FunctionCall("submit", {})
    malformed.arguments = '{"summary": '  # the model emitted invalid JSON
    fake_client(FakeResponse(output=[malformed]))

    result = harness.run_agent("fix it")

    assert result.outcome == "error"
    assert result.text.startswith("JSONDecodeError:")


def test_a_tool_level_os_failure_is_an_error_outcome(fake_client, monkeypatch):
    def explode(command: str) -> str:
        raise OSError("Too many open files")

    monkeypatch.setattr(harness, "run_bash", explode)
    fake_client(FakeResponse(output=[FunctionCall("bash", {"command": "true"})]))

    result = harness.run_agent("fix it")

    assert result == harness.Result("error", "OSError: Too many open files")


def test_the_client_carries_a_request_timeout(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-not-used")
    monkeypatch.setattr(harness, "_client", None)

    assert harness.client().timeout == harness.REQUEST_TIMEOUT
