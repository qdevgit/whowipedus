"""Claude through the Claude Code CLI (`claude -p`). The default analyzer. No extra needed.

Runs on the Claude Code login of whoever runs the bot. That login is for its owner's own use;
the owner keeps /check to themselves with Discord's channel and command permissions. Needs
Claude Code installed and logged in on the bot's machine.

`claude` runs with no tools, so text inside the fight data can't make it read files or run
commands. It runs in an empty temporary directory, so no project CLAUDE.md ends up in the
prompt, and without API credentials in its environment, so it always uses the login.
"""

import asyncio
import json
import os
import shutil
import tempfile
from collections.abc import Mapping
from typing import Any

from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, Prompt

EXECUTABLE = "claude"
TIMEOUT_SECONDS = 600
API_CREDENTIALS = frozenset({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"})


def find_executable() -> str | None:
    """Path of the `claude` command, or None if Claude Code isn't installed."""
    return shutil.which(EXECUTABLE)


async def analyze(prompt: Prompt, *, executable: str) -> AnalysisResult:
    """Send the system prompt as an argument and the rest of the prompt on stdin."""
    with tempfile.TemporaryDirectory(prefix="whowipedus-claude-") as workdir:
        stdout, stderr, returncode = await run(
            command(executable, prompt.system), prompt.user, cwd=workdir
        )
    return parse_output(stdout, stderr, returncode)


def command(executable: str, system_prompt: str) -> list[str]:
    return [
        executable,
        "--print",
        "--system-prompt",
        system_prompt,
        "--tools",
        "",
        "--no-session-persistence",
        "--strict-mcp-config",
        "--output-format",
        "json",
    ]


def login_env(environ: Mapping[str, str]) -> dict[str, str]:
    """The environment for `claude`, minus API credentials, so it uses the Claude Code login."""
    return {name: value for name, value in environ.items() if name not in API_CREDENTIALS}


async def run(args: list[str], stdin: str, *, cwd: str) -> tuple[bytes, bytes, int]:
    process = await asyncio.create_subprocess_exec(
        *args,
        cwd=cwd,
        env=login_env(os.environ),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(stdin.encode()), TIMEOUT_SECONDS
        )
    except TimeoutError:
        process.kill()
        await process.wait()
        raise RuntimeError(f"claude gave no answer within {TIMEOUT_SECONDS} s") from None
    return stdout, stderr, -1 if process.returncode is None else process.returncode


def parse_output(stdout: bytes, stderr: bytes, returncode: int) -> AnalysisResult:
    """Turn `claude --output-format json` output into a result. Raise on any failure."""
    try:
        output: dict[str, Any] = json.loads(stdout)
    except json.JSONDecodeError:
        details = stderr.decode(errors="replace").strip()[:500]
        raise RuntimeError(f"claude exited with {returncode}: {details}") from None
    if returncode != 0 or output.get("is_error") or output.get("subtype") != "success":
        raise RuntimeError(
            f"claude failed (exit {returncode}, {output.get('subtype')}): {output.get('result')}"
        )
    return AnalysisResult(
        analyzer=AnalyzerName.CLAUDE_TERMINAL,
        model=main_model(output),
        text=str(output.get("result") or ""),
    )


def main_model(output: Mapping[str, Any]) -> str:
    """The model that wrote most of the reply. Claude Code may use others for small side tasks."""
    usage: dict[str, Any] = output.get("modelUsage") or {}
    return max(usage, key=lambda name: usage[name].get("outputTokens", 0), default="claude-code")
