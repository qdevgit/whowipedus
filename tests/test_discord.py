import pytest

pytest.importorskip("discord")

from whowipedus.channels.discord import GENERIC_ERROR, reply, split_message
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
