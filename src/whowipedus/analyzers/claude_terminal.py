"""Claude through the Claude Code CLI (`claude -p`). The default analyzer. No extra needed.

Runs on the Claude Code login of whoever runs the bot. That login is for its owner's own use;
the owner keeps /check to themselves with Discord's channel and command permissions. Needs
Claude Code installed and logged in on the bot's machine.

`claude` runs with no tools, so text inside the fight data can't make it read files or run
commands. It runs in an empty temporary directory, so no project CLAUDE.md ends up in the
prompt, and without API credentials in its environment, so it always uses the login.

The model and effort are fixed here, not taken from the login's Claude Code settings, and prompt
caching is off. Measured on three fights, this gives the same answers as the default (Opus at
Claude Code's default effort, cached) for about $0.14 per check instead of $0.37, in 25 s instead
of 85 s. Low effort found the same for $0.12 in 20 s. Every fight is a new prompt, so a cache
write (2x the input price for the 1-hour cache Claude Code uses) is never read back. Re-measure
before changing MODEL or EFFORT: Sonnet at low or medium effort and Haiku at any effort gave
worse answers.
"""

import asyncio
import contextlib
import json
import logging
import os
import shutil
import tempfile
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, Prompt

EXECUTABLE = "claude"
MODEL = "claude-opus-5-5"
EFFORT = "medium"
TIMEOUT_SECONDS = 600
API_CREDENTIALS = frozenset({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"})
NO_PROMPT_CACHING = MappingProxyType({"DISABLE_PROMPT_CACHING": "1"})

log = logging.getLogger(__name__)


def find_executable() -> str | None:
    """Path of the `claude` command, or None if Claude Code isn't installed."""
    return shutil.which(EXECUTABLE)


async def analyze(prompt: Prompt, *, executable: str) -> AnalysisResult:
    """Send the system prompt as an argument and the rest of the prompt on stdin."""
    with tempfile.TemporaryDirectory(prefix="whowipedus-claude-") as workdir:
        stdout, stderr, returncode = await _run(
            _command(executable, prompt.system), prompt.user, cwd=workdir
        )
    if stderr.strip():
        log.warning("claude wrote to stderr:\n%s", stderr.decode(errors="replace").strip())
    return parse_output(stdout, stderr, returncode)


def _command(executable: str, system_prompt: str) -> list[str]:
    return [
        executable,
        "--print",
        "--model",
        MODEL,
        "--effort",
        EFFORT,
        "--system-prompt",
        system_prompt,
        "--tools",
        "",
        "--no-session-persistence",
        "--strict-mcp-config",
        "--output-format",
        "json",
    ]


def _login_env(environ: Mapping[str, str]) -> dict[str, str]:
    """The environment for `claude`: no API credentials, so it uses the Claude Code login, and
    prompt caching off, since each prompt is sent once."""
    kept = {name: value for name, value in environ.items() if name not in API_CREDENTIALS}
    return kept | NO_PROMPT_CACHING


async def _run(args: list[str], stdin: str, *, cwd: str) -> tuple[bytes, bytes, int]:
    process = await asyncio.create_subprocess_exec(
        *args,
        cwd=cwd,
        env=_login_env(os.environ),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(stdin.encode()), TIMEOUT_SECONDS
        )
    except TimeoutError:
        await _kill(process)
        raise RuntimeError(f"claude gave no answer within {TIMEOUT_SECONDS} s") from None
    except asyncio.CancelledError:
        await _kill(process)  # /stop, or the bot shutting down: claude must not run on
        raise
    return stdout, stderr, -1 if process.returncode is None else process.returncode


async def _kill(process: asyncio.subprocess.Process) -> None:
    with contextlib.suppress(ProcessLookupError):  # it may have exited on its own
        process.kill()
    await process.wait()


def parse_output(stdout: bytes, stderr: bytes, returncode: int) -> AnalysisResult:
    """Turn `claude --output-format json` output into a result. Raise on any failure."""
    try:
        output: dict[str, Any] = json.loads(stdout)
    except json.JSONDecodeError:
        details = stderr.decode(errors="replace").strip()[:500]
        raise RuntimeError(f"claude exited with {returncode}: {details}") from None
    log.info("claude exited with %d after %s", returncode, usage_summary(output))
    if returncode != 0 or output.get("is_error") or output.get("subtype") != "success":
        raise RuntimeError(
            f"claude failed (exit {returncode}, {output.get('subtype')}): {output.get('result')}"
        )
    return AnalysisResult(
        analyzer=AnalyzerName.CLAUDE_TERMINAL,
        model=_main_model(output),
        text=str(output.get("result") or ""),
    )


def usage_summary(output: Mapping[str, Any]) -> str:
    """One line on what a run took: time, turns, and tokens and estimated cost per model."""
    models: dict[str, Any] = output.get("modelUsage") or {}
    per_model = "; ".join(
        f"{name}: {usage.get('inputTokens', 0)} input + {usage.get('cacheReadInputTokens', 0)} "
        f"cache-read + {usage.get('cacheCreationInputTokens', 0)} cache-write tokens, "
        f"{usage.get('outputTokens', 0)} output tokens, ~${usage.get('costUSD') or 0:.4f}"
        for name, usage in models.items()
    )
    return (
        f"{(output.get('duration_ms') or 0) / 1000:.1f} s "
        f"({(output.get('duration_api_ms') or 0) / 1000:.1f} s in the API), "
        f"{output.get('num_turns', '?')} turn(s), stop reason {output.get('stop_reason')}, "
        f"~${output.get('total_cost_usd') or 0:.4f} in all; "
        f"{per_model or 'no model usage reported'}"
    )


def _main_model(output: Mapping[str, Any]) -> str:
    """The model that wrote most of the reply. Claude Code may use others for small side tasks."""
    usage: dict[str, Any] = output.get("modelUsage") or {}
    return max(usage, key=lambda name: usage[name].get("outputTokens", 0), default="claude-code")
