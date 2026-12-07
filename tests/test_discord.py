import asyncio
import logging
from collections import deque
from collections.abc import AsyncIterator, Coroutine, Sequence
from dataclasses import replace
from typing import Any

import pytest

pytest.importorskip("discord")

from whowipedus.channels.discord.replies import GENERIC_ERROR, analysis_title, reply
from whowipedus.channels.discord.split import split_message
from whowipedus.channels.discord.turns import Turns, in_turn, quiet
from whowipedus.channels.discord.watching import (
    NO_STATS,
    NOT_WATCHING,
    WATCH_ERROR,
    Histories,
    Watching,
    fight_title,
    follow,
    start_watch,
    stats_text,
    stop_watching,
)
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, FightAnalysis
from whowipedus.schemas.commands import AnalyzeRequest, WatchRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import FightListing
from whowipedus.schemas.ports import WatchReport
from whowipedus.schemas.pulls import PullSummary
from whowipedus.schemas.watch import NewFight, WatchStarted

LINK = "https://www.warcraftlogs.com/reports/abc123?fight=12"
NEW = NewFight(
    fight=FightListing(
        id=12, encounter_id=1, name="Ula'tek", difficulty="Mythic", kill=False, end=100.0
    ),
    pull=3,
    url=LINK,
)


def analysis(
    text: str, url: str = LINK, pull: int | None = 3, left: float | None = None
) -> FightAnalysis:
    summary = PullSummary(
        fight_id=int(url.rsplit("=", 1)[1]),
        encounter_id=1,
        boss="Ula'tek",
        difficulty="Mythic",
        pull=pull,
        kill=False,
        duration=100.0,
        fight_left=left,
        phase=None,
        first_deaths=(),
        deaths=0,
        dispels=(),
    )
    result = AnalysisResult(AnalyzerName.CLAUDE_TERMINAL, "m", text)
    return FightAnalysis(result, summary, url, f"{url}&type=deaths")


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


def fences(chunk: str) -> int:
    """How many fence lines a chunk has, in a quote or a list item too."""
    return sum(1 for line in chunk.split("\n") if line.lstrip(" >-0123456789.").startswith("```"))


def test_split_cuts_a_code_line_longer_than_a_message_and_ends() -> None:
    text = "intro\n```\n" + "x" * 1995 + "\n```\nend"

    chunks = split_message(text)

    assert chunks == ["intro", "```\n" + "x" * 1992 + "\n```", "```\nxxx\n```\nend"]


def test_split_ends_on_a_fence_line_longer_than_the_limit() -> None:
    chunks = split_message("```" + "x" * 250, limit=100)

    assert all(len(chunk) <= 100 for chunk in chunks)
    assert "".join(chunks) == "```" + "x" * 250


@pytest.mark.parametrize(
    ("opening", "indent"),
    [("  ```text", "  "), ("> ```text", "> "), ("- ```text", "  "), (">   ```text", ">   ")],
)
def test_split_closes_and_reopens_a_code_block_in_a_quote_or_list_item(
    opening: str, indent: str
) -> None:
    code = "\n".join(f"{indent}row {i}" for i in range(60))
    text = f"Deaths:\n{opening}\n{code}\n{indent}```\nDone."

    chunks = split_message(text, limit=100)

    assert len(chunks) > 2
    assert all(len(chunk) <= 100 for chunk in chunks)
    assert all(fences(chunk) % 2 == 0 for chunk in chunks), chunks
    reopened = indent + opening[len(indent) :]
    assert all(chunk.startswith(f"{reopened}\n") for chunk in chunks[1:-1])
    assert all(chunk.endswith(f"\n{indent}```") for chunk in chunks[:-1])


async def test_reply_posts_the_analysis_of_the_question_asked() -> None:
    answer = analysis("ответ")

    async def handle(request: AnalyzeRequest) -> FightAnalysis:
        assert request.question == "почему лёг танк?"
        return answer

    request = AnalyzeRequest(fight_url=LINK, question="почему лёг танк?")

    assert await reply(handle, request) == ("ответ", answer)


async def test_reply_shows_rejection_messages_but_hides_other_errors() -> None:
    async def rejected(request: AnalyzeRequest) -> FightAnalysis:
        raise RequestRejected("Отчёт abc123 не найден, или он приватный.")

    async def broken(request: AnalyzeRequest) -> FightAnalysis:
        raise RuntimeError("secret internals")

    request = AnalyzeRequest(fight_url="link")

    assert await reply(rejected, request) == ("Отчёт abc123 не найден, или он приватный.", None)
    assert await reply(broken, request) == (GENERIC_ERROR, None)


async def test_reply_logs_a_rejection(caplog: pytest.LogCaptureFixture) -> None:
    async def rejected(request: AnalyzeRequest) -> FightAnalysis:
        raise RequestRejected("Expected a link like ...")

    with caplog.at_level(logging.INFO):
        await reply(rejected, AnalyzeRequest(fight_url="not a link"))

    assert "Rejected 'not a link': Expected a link like ..." in caplog.text


async def test_in_turn_runs_one_command_at_a_time_in_the_order_they_came() -> None:
    turns: Turns = deque()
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

        return in_turn(turns, work, start=start, wait=wait)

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


async def test_in_turn_makes_a_command_wait_behind_one_that_is_still_answering() -> None:
    turns: Turns = deque()
    steps: list[str] = []
    answered = asyncio.Event()

    async def answer_slowly() -> None:
        steps.append("A starts now")
        await answered.wait()  # Discord hasn't confirmed the deferred reply yet

    async def run_a() -> str:
        steps.append("A runs")
        return "A"

    async def told_to_wait() -> None:
        steps.append("B is told to wait")

    async def run_b() -> str:
        steps.append("B runs")
        return "B"

    first = asyncio.create_task(in_turn(turns, run_a, start=answer_slowly, wait=quiet))
    await asyncio.sleep(0)
    second = asyncio.create_task(in_turn(turns, run_b, start=quiet, wait=told_to_wait))
    await asyncio.sleep(0)
    answered.set()

    assert list(await asyncio.gather(first, second)) == ["A", "B"]
    assert steps == ["A starts now", "B is told to wait", "A runs", "B runs"]
    assert not turns


async def test_in_turn_lets_the_next_one_run_when_one_is_cancelled() -> None:
    turns: Turns = deque()
    never = asyncio.Event()

    async def blocked() -> str:
        await never.wait()
        return "never"

    async def done() -> str:
        return "done"

    first = asyncio.create_task(in_turn(turns, blocked, start=quiet, wait=quiet))
    await asyncio.sleep(0)
    second = asyncio.create_task(in_turn(turns, done, start=quiet, wait=quiet))
    await asyncio.sleep(0)
    first.cancel()

    assert await second == "done"
    assert first.cancelled()
    assert not turns


def watcher(code: str, skipped: int = 0) -> WatchReport:
    """A WatchReport whose watch starts at once and never finds a pull."""

    async def watch(request: WatchRequest) -> tuple[WatchStarted, AsyncIterator[NewFight]]:
        return WatchStarted(report_code=code, skipped=skipped), fights_then(RuntimeError("unused"))

    return watch


async def fights_then(error: Exception, *fights: NewFight) -> AsyncIterator[NewFight]:
    for fight in fights:
        yield fight
    raise error


async def follow_until_stopped(code: str, fights: AsyncIterator[NewFight]) -> None:
    await asyncio.Event().wait()


async def stop_all(watching: Watching) -> None:
    tasks = list(watching.values())
    stop_watching(watching)
    await asyncio.gather(*tasks, return_exceptions=True)


async def test_watch_says_which_report_it_watches_and_how_many_pulls_it_skips() -> None:
    watching: Watching = {}

    text = await start_watch(watcher("abc123", skipped=5), "link", watching, follow_until_stopped)

    assert text == (
        "👀 Отслеживаю отчёт abc123. Каждый новый пулл босса будет разобран здесь. "
        "Пуллы, которые уже есть в отчёте (5), пропущены. Остановить: /stop."
    )
    assert list(watching) == ["abc123"]
    await stop_all(watching)


async def test_watching_another_report_stops_the_first_and_the_same_one_is_kept() -> None:
    watching: Watching = {}
    await start_watch(watcher("abc123"), "link", watching, follow_until_stopped)
    first = watching["abc123"]

    again = await start_watch(watcher("abc123"), "link", watching, follow_until_stopped)
    other = await start_watch(watcher("xyz789", skipped=1), "link", watching, follow_until_stopped)
    await asyncio.gather(first, return_exceptions=True)

    assert again == "Отчёт abc123 уже отслеживается. Остановить: /stop."
    assert other == (
        "Отслеживание отчёта abc123 остановлено.\n👀 Отслеживаю отчёт xyz789. Каждый новый пулл "
        "босса будет разобран здесь. Пуллы, которые уже есть в отчёте (1), пропущены. "
        "Остановить: /stop."
    )
    assert first.cancelled()
    assert list(watching) == ["xyz789"]
    await stop_all(watching)


async def test_watch_shows_rejections_hides_other_errors_and_keeps_the_watched_report() -> None:
    async def rejected(request: WatchRequest) -> tuple[WatchStarted, AsyncIterator[NewFight]]:
        raise RequestRejected("Отчёт nope не найден, или он приватный.")

    async def broken(request: WatchRequest) -> tuple[WatchStarted, AsyncIterator[NewFight]]:
        raise RuntimeError("secret internals")

    watching: Watching = {}
    await start_watch(watcher("abc123"), "link", watching, follow_until_stopped)

    rejection = await start_watch(rejected, "link", watching, follow_until_stopped)
    error = await start_watch(broken, "link", watching, follow_until_stopped)

    assert rejection == "Отчёт nope не найден, или он приватный."
    assert error == WATCH_ERROR
    assert list(watching) == ["abc123"]
    await stop_all(watching)


async def test_stop_cancels_the_watch() -> None:
    watching: Watching = {}
    assert stop_watching(watching) is None
    await start_watch(watcher("abc123"), "link", watching, follow_until_stopped)
    task = watching["abc123"]

    assert stop_watching(watching) == "abc123"
    await asyncio.gather(task, return_exceptions=True)

    assert task.cancelled()
    assert watching == {}
    assert NOT_WATCHING == "Сейчас ни один отчёт не отслеживается."


async def test_a_watch_that_fails_is_dropped_and_its_error_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def follow_and_fail(code: str, fights: AsyncIterator[NewFight]) -> None:
        raise RuntimeError("Discord refused the message")

    watching: Watching = {}
    with caplog.at_level(logging.ERROR):
        await start_watch(watcher("abc123"), "link", watching, follow_and_fail)
        await asyncio.gather(watching["abc123"], return_exceptions=True)
        await asyncio.sleep(0)

    assert watching == {}
    assert "Watching report abc123 failed" in caplog.text


async def analysis_of(request: AnalyzeRequest) -> FightAnalysis:
    url = request.fight_url
    return analysis(f"Analysis of fight {url[-2:]}", url, request.pull)


SECOND_LINK = LINK[:-2] + "13"
SECOND = replace(NEW, fight=replace(NEW.fight, id=13), pull=4, url=SECOND_LINK)


def heading(url: str, pull: int) -> str:
    return f"**Ula'tek** (Mythic), пулл {pull}, вайп: <{url}> · смерти: <{url}&type=deaths>"


async def test_follow_posts_each_new_pull_under_its_links_then_why_it_stopped() -> None:
    posted: list[str] = []
    seen: list[AnalyzeRequest] = []

    async def post(text: str) -> None:
        posted.append(text)

    async def handle(request: AnalyzeRequest) -> FightAnalysis:
        seen.append(request)
        return await analysis_of(request)

    fights = fights_then(RequestRejected("Отчёт abc123 не найден, или он приватный."), NEW, SECOND)
    histories: Histories = {}

    await follow("abc123", fights, handle=handle, turns=deque(), post=post, histories=histories)

    assert posted == [
        f"{heading(LINK, 3)}\n\nAnalysis of fight 12",
        f"{heading(SECOND_LINK, 4)}\n\nAnalysis of fight 13",
        "Отслеживание отчёта abc123 остановлено: Отчёт abc123 не найден, или он приватный.",
    ]
    assert [request.pull for request in seen] == [3, 4]
    assert [len(request.previous) for request in seen] == [0, 1]
    assert [pull.fight_id for pull in histories["abc123"]] == [12, 13]


async def test_follow_keeps_no_summary_of_a_pull_whose_analysis_failed() -> None:
    posted: list[str] = []

    async def post(text: str) -> None:
        posted.append(text)

    async def broken(request: AnalyzeRequest) -> FightAnalysis:
        raise RuntimeError("Warcraft Logs is down")

    histories: Histories = {"abc123": []}
    fights = fights_then(RequestRejected("gone"), NEW)

    await follow("abc123", fights, handle=broken, turns=deque(), post=post, histories=histories)

    assert posted[0] == f"**Ula'tek** (Mythic), пулл 3, вайп: <{LINK}>\n\n{GENERIC_ERROR}"
    assert histories == {"abc123": []}


async def test_follow_goes_on_with_the_history_of_a_report_watched_again() -> None:
    old = analysis("", LINK).pull
    histories: Histories = {"abc123": [old], "xyz789": []}
    seen: list[AnalyzeRequest] = []

    async def handle(request: AnalyzeRequest) -> FightAnalysis:
        seen.append(request)
        return await analysis_of(request)

    async def post(text: str) -> None:
        pass

    fights = fights_then(RequestRejected("gone"), SECOND)

    await follow("abc123", fights, handle=handle, turns=deque(), post=post, histories=histories)

    assert seen[0].previous == (old,)
    assert list(histories) == ["xyz789", "abc123"]  # watched last, so /stats shows it


async def test_follow_hides_the_details_of_an_unexpected_error() -> None:
    posted: list[str] = []

    async def post(text: str) -> None:
        posted.append(text)

    fights = fights_then(RuntimeError("secret internals"))
    await follow("abc123", fights, handle=analysis_of, turns=deque(), post=post, histories={})

    assert posted == [
        "Отслеживание отчёта abc123 остановлено из-за ошибки. Подробности в логе бота."
    ]


async def test_follow_keeps_watching_after_a_pull_it_could_not_post(
    caplog: pytest.LogCaptureFixture,
) -> None:
    posted: list[str] = []

    async def post(text: str) -> None:
        if "fight 12" in text:
            raise RuntimeError("Discord answered 503")
        posted.append(text)

    fights = fights_then(RequestRejected("gone"), NEW, SECOND)
    with caplog.at_level(logging.ERROR):
        await follow("abc123", fights, handle=analysis_of, turns=deque(), post=post, histories={})

    assert posted == [
        f"{heading(SECOND_LINK, 4)}\n\nAnalysis of fight 13",
        "Отслеживание отчёта abc123 остановлено: gone",
    ]
    assert "Could not post fight 12 of report abc123; still watching" in caplog.text


async def test_follow_waits_for_the_analysis_that_is_running() -> None:
    turns: Turns = deque()
    posted: list[str] = []
    finish = asyncio.Event()

    async def post(text: str) -> None:
        posted.append(text)

    async def running() -> str:
        await finish.wait()
        return "done"

    check = asyncio.create_task(in_turn(turns, running, start=quiet, wait=quiet))
    await asyncio.sleep(0)
    fights = fights_then(RequestRejected("gone"), NEW)
    task = asyncio.create_task(
        follow("abc123", fights, handle=analysis_of, turns=turns, post=post, histories={})
    )
    for _ in range(5):
        await asyncio.sleep(0)
    assert posted == []
    finish.set()
    await asyncio.gather(check, task)

    assert len(posted) == 2


def test_fight_title_shows_the_difficulty_and_outcome_only_when_known_and_escapes_markdown() -> (
    None
):
    unknown = replace(
        NEW, fight=replace(NEW.fight, name="Boss_of_*Doom*", difficulty=None, kill=None)
    )
    kill = replace(NEW, fight=replace(NEW.fight, kill=True))

    assert fight_title(unknown) == f"**Boss\\_of\\_\\*Doom\\***, пулл 3: <{LINK}>"
    assert fight_title(kill) == f"**Ula'tek** (Mythic), пулл 3, кил: <{LINK}>"


def test_analysis_title_shows_how_far_a_wipe_got_and_links_the_deaths() -> None:
    check = analysis("text", pull=None, left=12.5)

    assert analysis_title(check) == (
        f"**Ula'tek** (Mythic), вайп на 12.5%: <{LINK}> · смерти: <{LINK}&type=deaths>"
    )


def test_stats_shows_the_report_watched_last() -> None:
    def stats(code: str, pulls: Sequence[PullSummary]) -> str:
        return f"{code}: {len(pulls)}"

    pull = analysis("").pull

    assert stats_text(stats, {}) == NO_STATS
    assert stats_text(stats, {"abc123": [pull], "xyz789": [pull, pull]}) == "xyz789: 2"
