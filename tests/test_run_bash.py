from __future__ import annotations

import json
import os
import signal
import time

import pytest

from minimal_harness import harness


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def test_reports_stdout_and_exit_code():
    result = json.loads(harness.run_bash("echo hello"))
    assert result["exit_code"] == 0
    assert result["output"].strip() == "hello"


def test_reports_failure_without_raising():
    result = json.loads(harness.run_bash("exit 3"))
    assert result["exit_code"] == 3


def test_merges_stderr_into_output():
    result = json.loads(harness.run_bash("echo oops >&2"))
    assert "oops" in result["output"]


def test_runs_in_the_workspace(workspace):
    (workspace / "marker.txt").write_text("here")
    result = json.loads(harness.run_bash("ls"))
    assert "marker.txt" in result["output"]


def test_strips_the_api_key_from_the_child(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    result = json.loads(harness.run_bash("printenv OPENAI_API_KEY"))
    assert "sk-should-not-leak" not in result["output"]
    assert result["exit_code"] != 0


def test_truncates_long_output_keeping_the_tail(monkeypatch):
    monkeypatch.setattr(harness, "MAX_OUTPUT_CHARS", 10)
    result = json.loads(harness.run_bash("printf '%s' 0123456789abcdef"))
    assert result["output"] == "6789abcdef"


def test_timeout_is_reported_as_an_error(monkeypatch):
    monkeypatch.setattr(harness, "COMMAND_TIMEOUT", 1)
    result = json.loads(harness.run_bash("sleep 5"))
    assert result == {"error": "Command timed out."}


def test_the_child_environment_is_an_allowlist_not_a_denylist(monkeypatch):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "not-a-real-secret")

    result = json.loads(harness.run_bash("printenv"))

    names = {line.split("=", 1)[0] for line in result["output"].splitlines()}
    assert "AWS_SECRET_ACCESS_KEY" not in names
    assert "not-a-real-secret" not in result["output"]
    assert "PATH" in names  # the allowlist still leaves a usable shell


def test_bash_env_cannot_reinstate_what_the_allowlist_withheld(monkeypatch, workspace):
    startup = workspace / "startup.sh"
    startup.write_text("export SMUGGLED=leaked\n")
    monkeypatch.setenv("BASH_ENV", str(startup))

    result = json.loads(harness.run_bash("printenv SMUGGLED"))

    assert "leaked" not in result["output"]
    assert result["exit_code"] != 0


def test_a_timeout_kills_the_whole_process_group(monkeypatch, workspace):
    """A backgrounded command must not outlive the shell that started it."""
    monkeypatch.setattr(harness, "COMMAND_TIMEOUT", 1)
    pidfile = workspace / "background.pid"

    # The background command releases stdout, so the only thing that can end it
    # is the kill: if the pipe held it, this would pass by waiting it out.
    command = f"sleep 300 >/dev/null 2>&1 & echo $! > {pidfile}; wait"
    result = json.loads(harness.run_bash(command))

    assert result == {"error": "Command timed out."}
    assert pidfile.exists(), "the background command never started"
    pid = int(pidfile.read_text())

    for _ in range(50):  # allow a moment for the orphan to be reaped
        if not _alive(pid):
            break
        time.sleep(0.05)
    else:
        os.kill(pid, signal.SIGKILL)
        pytest.fail(f"backgrounded process {pid} outlived the timeout")
