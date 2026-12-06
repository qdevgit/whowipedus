import json
import sys
from pathlib import Path

import pytest

from whowipedus.analyzers.claude_terminal import analyze, parse_output
from whowipedus.schemas.analysis import AnalyzerName, Prompt

# Stands in for the `claude` CLI: echoes back what it was given, or fails like the real one.
FAKE_CLAUDE = """
import json, os, sys
stdin = sys.stdin.read()
if os.environ.get("FAKE_CLAUDE_MODE") == "error":
    print(json.dumps({"type": "result", "subtype": "success", "is_error": True,
                      "result": "usage limit reached"}))
    sys.exit(1)
seen = {"stdin": stdin, "argv": sys.argv[1:], "cwd": os.getcwd(),
        "api_key": "ANTHROPIC_API_KEY" in os.environ}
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


async def test_raises_when_claude_reports_an_error(
    fake_claude: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "error")

    with pytest.raises(RuntimeError, match="usage limit reached"):
        await analyze(Prompt(system="s", user="u"), executable=fake_claude)


def test_raises_with_stderr_when_output_is_not_json() -> None:
    with pytest.raises(RuntimeError, match="exited with 127: not logged in"):
        parse_output(b"", b"not logged in", 127)
