import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

import pytest

pytest.importorskip("discord")

from whowipedus.channels.discord import GENERIC_ERROR, in_turn, reply, split_message
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected


def test_split_keeps_short_text_whole() -> None:
    assert split_message("hello") == ["hello"]


def test_split_breaks_long_text_at_line_breaks() -> None:
    text = "\n".join(f"line {i}" for i in range(500))

    chunks = split_message(text, limit=100)

    assert all(len(chunk) <= 100 for chunk in chunks)
    assert "\n".join(chunks) == text


def test_split_cuts_a_line_longer_than_the_limit() -> None:
    assert split_message("x" * 250, limit=100) == ["x" * 100, "x" * 100, "x" * 50]


def test_split_closes_and_reopens_a_code_block_cut_in_two() -> None:
    code = "\n".join(f"row {i}" for i in range(60))
    text = f"Deaths:\n```text\n{code}\n```\nDone."

    chunks = split_message(text, limit=100)

    assert len(chunks) > 2
    assert all(len(chunk) <= 100 for chunk in chunks)
    for chunk in chunks:
        fences = [line for line in chunk.split("\n") if line.startswith("```")]
        assert len(fences) % 2 == 0, chunk
    assert all(chunk.startswith("```text\n") for chunk in chunks[1:-1])


async def test_reply_posts_the_analysis() -> None:
    async def handle(request: AnalyzeRequest) -> AnalysisResult:
        return AnalysisResult(analyzer=AnalyzerName.CLAUDE, model="m", text=request.fight_url)

    assert await reply(handle, "link") == "link"


async def test_reply_shows_rejection_messages_but_hides_other_errors() -> None:
    async def rejected(request: AnalyzeRequest) -> AnalysisResult:
        raise RequestRejected("Report abc123 was not found, or it is private.")

    async def broken(request: AnalyzeRequest) -> AnalysisResult:
        raise RuntimeError("secret internals")

    assert await reply(rejected, "link") == "Report abc123 was not found, or it is private."
    assert await reply(broken, "link") == GENERIC_ERROR


async def test_reply_logs_a_rejection(caplog: pytest.LogCaptureFixture) -> None:
    async def rejected(request: AnalyzeRequest) -> AnalysisResult:
        raise RequestRejected("Expected a link like ...")

    with caplog.at_level(logging.INFO):
        await reply(rejected, "not a link")

    assert "Rejected 'not a link': Expected a link like ..." in caplog.text


async def test_in_turn_runs_one_command_at_a_time_in_the_order_they_came() -> None:
    busy = asyncio.Lock()
    steps: list[str] = []
    finish_first = asyncio.Event()

    def command(name: str, gate: asyncio.Event | None = None) -> Coroutine[Any, Any, str]:
        async def start() -> None:
            steps.append(f"{name} starts now")

        async def wait() -> None:
            steps.append(f"{name} is told to wait")

        async def work() -> str:
            steps.append(f"{name} runs")
            if gate:
                await gate.wait()
            return name

        return in_turn(busy, work, start=start, wait=wait)

    first = asyncio.create_task(command("A", finish_first))
    await asyncio.sleep(0)  # A takes the lock and blocks on its gate
    second = asyncio.create_task(command("B"))
    third = asyncio.create_task(command("C"))
    await asyncio.sleep(0)
    finish_first.set()

    assert list(await asyncio.gather(first, second, third)) == ["A", "B", "C"]
    assert steps == [
        "A starts now",
        "A runs",
        "B is told to wait",
        "C is told to wait",
        "B runs",
        "C runs",
    ]
