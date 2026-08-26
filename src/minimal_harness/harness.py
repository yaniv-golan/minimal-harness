"""The smallest coding-agent harness worth studying.

task -> model -> tool request -> execute tool -> return observation -> model -> ... -> submit

Six moving parts, and nothing else:

1. instructions that define the role and stopping behavior;
2. tool schemas the model can call;
3. host code that actually executes the tool;
4. a loop that returns each result to the model;
5. an explicit signal the model sends when it believes the task is done; and
6. hard stop conditions for every way a run can end without that signal.

This is a minimal harness, not a secure production harness. ``cwd=ROOT`` is a
working-directory convention, not a sandbox. See SECURITY.md before running it
anywhere you care about.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

from openai import OpenAI, OpenAIError

MODEL = os.getenv("OPENAI_MODEL", "gpt-5.6")
ROOT = Path(os.getenv("HARNESS_ROOT", ".")).resolve()
MAX_STEPS = 20
COMMAND_TIMEOUT = 60
REQUEST_TIMEOUT = 120
RUN_DEADLINE = 900
MAX_OUTPUT_CHARS = 20_000

INSTRUCTIONS = f"""
You are a coding agent working in {ROOT}.
Use bash to inspect files, make the requested changes, and run tests.
Change files only when the task asks for a change. If the task only asks a
question, investigate and submit your answer without editing anything.
Call submit only once the work you were asked to do is actually done.
Never end your turn with a plain message: call a tool, or call submit.
""".strip()

TOOLS = [
    {
        "type": "function",
        "name": "bash",
        "description": "Run a Bash command in the repository.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "submit",
        "description": "Declare the task finished. Use this instead of ending with a message.",
        "parameters": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "evidence": {
                    "type": "string",
                    "description": "The exact command whose output shows the task is done.",
                },
            },
            "required": ["summary", "evidence"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

_client: OpenAI | None = None


def client() -> OpenAI:
    """Construct the API client on first use, so importing needs no API key."""
    global _client
    if _client is None:
        _client = OpenAI(timeout=REQUEST_TIMEOUT)
    return _client


class Result(NamedTuple):
    outcome: str  # submitted | stopped_early | truncated | step_limit | error
    text: str
    evidence: str = ""


def run_bash(command: str) -> str:
    # An allowlisted environment, not a copy with one key deleted: a
    # non-interactive shell still sources whatever BASH_ENV points at.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ}
    proc = subprocess.Popen(
        ["bash", "--noprofile", "--norc", "-c", command],
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        output, _ = proc.communicate(timeout=COMMAND_TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)  # the whole tree, not just the child
        proc.communicate()
        return json.dumps({"error": "Command timed out."})
    return json.dumps({"exit_code": proc.returncode, "output": output[-MAX_OUTPUT_CHARS:]})


def call_model(**kwargs):
    return client().responses.create(
        model=MODEL,
        instructions=INSTRUCTIONS,
        tools=TOOLS,
        parallel_tool_calls=False,
        **kwargs,
    )


def run_agent(task: str) -> Result:
    deadline = time.monotonic() + RUN_DEADLINE
    try:
        response = call_model(input=task)

        # One more response is inspected than there are actions allowed, so a
        # submit arriving in the final response is honoured, not discarded.
        for step in range(MAX_STEPS + 1):
            # Anything other than a finished generation is its own outcome.
            if response.status != "completed":
                detail = getattr(response.incomplete_details, "reason", None)
                return Result("truncated", f"Response ended as {response.status}: {detail}.")

            calls = [item for item in response.output if item.type == "function_call"]

            # No tool call is an outcome, not a success. The model stopped
            # without claiming the work was done: it may be stuck, asking a
            # question, or refusing.
            if not calls:
                return Result("stopped_early", response.output_text or "(no message)")

            for call in calls:
                if call.name == "submit":
                    arguments = json.loads(call.arguments)
                    return Result("submitted", arguments["summary"], arguments["evidence"])

            if step == MAX_STEPS:
                return Result("step_limit", "Step budget exhausted.")
            if time.monotonic() > deadline:
                return Result("step_limit", "Wall-clock budget exhausted.")

            outputs = []
            for call in calls:
                arguments = json.loads(call.arguments)
                outputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": call.call_id,
                        "output": run_bash(arguments["command"])
                        if call.name == "bash"
                        else json.dumps({"error": f"Unknown tool: {call.name}"}),
                    }
                )

            response = call_model(previous_response_id=response.id, input=outputs)

    except (OpenAIError, json.JSONDecodeError, OSError) as exc:
        # Operational failure is a fifth way a run ends. Name it; do not crash.
        return Result("error", f"{type(exc).__name__}: {exc}")

    return Result("step_limit", "Step budget exhausted.")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    task = " ".join(args).strip()
    if not task:
        print('usage: mini-harness "<task description>"', file=sys.stderr)
        return 2

    outcome = run_agent(task)
    print(f"[{outcome.outcome}] {outcome.text}")
    if outcome.evidence:
        print(f"evidence: {outcome.evidence}")
    return 0 if outcome.outcome == "submitted" else 1


if __name__ == "__main__":
    sys.exit(main())
