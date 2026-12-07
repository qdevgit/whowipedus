import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from whowipedus.analyzers.claude_terminal import (
    EFFORT,
    MODEL,
    analyze,
    parse_output,
    usage_summary,
)
from whowipedus.schemas.analysis import AnalyzerName, Prompt

# Stands in for the `claude` CLI: echoes back what it was given, or fails like the real one.
FAKE_CLAUDE = """
import json, os, sys, time
stdin = sys.stdin.read()
if os.environ.get("FAKE_CLAUDE_MODE") == "hang":
    with open(os.environ["FAKE_CLAUDE_PID_FILE"] + ".tmp", "w") as pid_file:
        pid_file.write(str(os.getpid()))
    os.rename(os.environ["FAKE_CLAUDE_PID_FILE"] + ".tmp", os.environ["FAKE_CLAUDE_PID_FILE"])
    time.sleep(60)
if os.environ.get("FAKE_CLAUDE_MODE") == "error":
    print(json.dumps({"type": "result", "subtype": "success", "is_error": True,
                      "result": "usage limit reached"}))
    sys.exit(1)
seen = {"stdin": stdin, "argv": sys.argv[1:], "cwd": os.getcwd(),
        "api_key": "ANTHROPIC_API_KEY" in os.environ,
        "no_cache": os.environ.get("DISABLE_PROMPT_CACHING")}
print(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                  "result": json.dumps(seen),
                  "modelUsage": {"claude-haiku-5-5": {"outputTokens": 3},
                                 "claude-opus-5-5": {"outputTokens": 40}}}))
"""


@pytest.fixture
def fake_claude(tmp_path: Path) -> str:
    path = tmp_path / "claude"
    path.write_text(f"#!{sys.executable}\n{FAKE_CLAUDE}")
    path.chmod(0o755)
    return str(path)


async def test_runs_claude_without_tools_project_files_or_api_key(
    fake_claude: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "must-not-reach-claude")

    result = await analyze(Prompt(system="SYSTEM", user="FIGHT DATA"), executable=fake_claude)

    seen = json.loads(result.text)
    argv = seen["argv"]
    assert seen["stdin"] == "FIGHT DATA"
    assert argv[argv.index("--system-prompt") + 1] == "SYSTEM"
    assert argv[argv.index("--tools") + 1] == ""
    assert not seen["api_key"]
    assert Path(seen["cwd"]).name.startswith("whowipedus-claude-")
    assert (result.analyzer, result.model) == (AnalyzerName.CLAUDE_TERMINAL, "claude-opus-5-5")


async def test_runs_the_fixed_model_and_effort_without_prompt_caching(fake_claude: str) -> None:
    result = await analyze(Prompt(system="s", user="u"), executable=fake_claude)

    seen = json.loads(result.text)
    argv = seen["argv"]
    assert argv[argv.index("--model") + 1] == MODEL
    assert argv[argv.index("--effort") + 1] == EFFORT
    assert seen["no_cache"] == "1"


async def test_raises_when_claude_reports_an_error(
    fake_claude: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "error")

    with pytest.raises(RuntimeError, match="usage limit reached"):
        await analyze(Prompt(system="s", user="u"), executable=fake_claude)


async def test_kills_claude_when_the_analysis_is_cancelled(
    fake_claude: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid_file = tmp_path / "pid"
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "hang")
    monkeypatch.setenv("FAKE_CLAUDE_PID_FILE", str(pid_file))
    task = asyncio.create_task(analyze(Prompt(system="s", user="u"), executable=fake_claude))
    for _ in range(200):  # until claude has started, at most 10 s
        if pid_file.exists():
            break
        await asyncio.sleep(0.05)
    pid = int(pid_file.read_text())

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_raises_with_stderr_when_output_is_not_json() -> None:
    with pytest.raises(RuntimeError, match="exited with 127: not logged in"):
        parse_output(b"", b"not logged in", 127)


def test_usage_summary_reports_time_turns_tokens_and_cost() -> None:
    output = {
        "duration_ms": 52100,
        "duration_api_ms": 51900,
        "num_turns": 1,
        "stop_reason": "end_turn",
        "total_cost_usd": 0.1234,
        "modelUsage": {
            "claude-opus-5-5": {
                "inputTokens": 10,
                "cacheReadInputTokens": 20,
                "cacheCreationInputTokens": 30,
                "outputTokens": 40,
                "costUSD": 0.12,
            }
        },
    }

    assert usage_summary(output) == (
        "52.1 s (51.9 s in the API), 1 turn(s), stop reason end_turn, ~$0.1234 in all; "
        "claude-opus-5-5: 10 input + 20 cache-read + 30 cache-write tokens, 40 output tokens, "
        "~$0.1200"
    )


def test_usage_summary_survives_missing_fields() -> None:
    assert usage_summary({}) == (
        "0.0 s (0.0 s in the API), ? turn(s), stop reason None, ~$0.0000 in all; "
        "no model usage reported"
    )
