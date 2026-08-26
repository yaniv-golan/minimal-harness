from __future__ import annotations

import json
from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

from minimal_harness import harness


@dataclass
class FunctionCall:
    """Stand-in for a Responses API `function_call` output item."""

    name: str
    arguments: dict
    call_id: str = "call_1"
    type: str = "function_call"

    def __post_init__(self) -> None:
        self.arguments = json.dumps(self.arguments)


@dataclass
class Message:
    """Stand-in for a plain assistant message output item."""

    type: str = "message"


@dataclass
class FakeResponse:
    output: list = field(default_factory=list)
    status: str = "completed"
    output_text: str = ""
    id: str = "resp_1"
    incomplete_details: SimpleNamespace | None = None


class FakeResponses:
    def __init__(self, script: list[FakeResponse | Exception]) -> None:
        self._script = list(script)
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if not self._script:
            raise AssertionError("model called more times than the test scripted")
        scripted = self._script.pop(0)
        # A scripted exception stands in for an API failure on that turn.
        if isinstance(scripted, Exception):
            raise scripted
        return scripted


@pytest.fixture
def fake_client(monkeypatch):
    """Install a scripted stub in place of the OpenAI client."""

    def install(*responses: FakeResponse | Exception) -> FakeResponses:
        responses_api = FakeResponses(list(responses))
        monkeypatch.setattr(harness, "_client", SimpleNamespace(responses=responses_api))
        return responses_api

    return install


@pytest.fixture(autouse=True)
def workspace(monkeypatch, tmp_path):
    """Keep every shell command inside a throwaway directory."""
    monkeypatch.setattr(harness, "ROOT", tmp_path)
    return tmp_path
