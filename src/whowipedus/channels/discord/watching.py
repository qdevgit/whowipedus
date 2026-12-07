"""/watch, /stop and /stats: follow one report at a time, post each new pull's analysis, and
keep a summary of each for the next pulls and for statistics."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from functools import partial
from typing import Any

from whowipedus.channels.discord.replies import (
    analysis_title,
    discord_text,
    reply,
    title,
)
from whowipedus.channels.discord.turns import Turns, in_turn, quiet
from whowipedus.schemas.commands import AnalyzeRequest, WatchRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import HandleRequest, PullStats, WatchReport
from whowipedus.schemas.pulls import PullSummary
from whowipedus.schemas.watch import NewFight, WatchStarted

WATCH_ERROR = "Не получилось открыть отчёт. Подробности в логе бота."
NOT_WATCHING = "Сейчас ни один отчёт не отслеживается."
NO_STATS = "Статистики пока нет: она копится по пуллам, которые разбирает /watch."

# Posts text in the channel.
type Post = Callable[[str], Awaitable[None]]
# Analyzes and posts each new pull of a watched report, given its code: `follow` with the
# channel's dependencies bound.
type Follow = Callable[[str, AsyncIterator[NewFight]], Coroutine[Any, Any, None]]
# The watched report's code and the task that follows it. It holds one watch at most.
type Watching = dict[str, asyncio.Task[None]]
# The summaries of each watched report's analyzed pulls, by its code, the report watched last
# last. They outlive the watch, so /stats works after /stop and a new /watch of the report goes on.
type Histories = dict[str, list[PullSummary]]

log = logging.getLogger(__name__)


async def start_watch(watch: WatchReport, url: str, watching: Watching, follow: Follow) -> str:
    """Start watching the report at `url`, in a task of its own, and return what to reply.

    Once it has started, the report watched before, if any, is no longer watched.
    """
    try:
        started, fights = await watch(WatchRequest(report_url=url))
    except RequestRejected as error:
        log.info("Rejected /watch %r: %s", url, error)
        return str(error)
    except Exception:
        log.exception("/watch failed for %s", url)
        return WATCH_ERROR
    code = started.report_code
    if code in watching:
        return f"Отчёт {code} уже отслеживается. Остановить: /stop."
    previous = stop_watching(watching)
    task = asyncio.create_task(follow(code, fights), name=f"watch report {code}")
    watching[code] = task
    task.add_done_callback(partial(_forget, watching, code))
    log.info("Watching report %s; skipped the %d boss pulls already in it", code, started.skipped)
    return _watch_notice(started, previous)


def stop_watching(watching: Watching) -> str | None:
    """Cancel the watch, if there is one, and return its report's code."""
    if not watching:
        return None
    code, task = watching.popitem()
    task.cancel()
    log.info("Stopped watching report %s", code)
    return code


def _forget(watching: Watching, code: str, task: asyncio.Task[None]) -> None:
    """Run when a watch's task ends: drop it from `watching`, and log the error it ended on."""
    if watching.get(code) is task:
        del watching[code]
    if not task.cancelled() and (error := task.exception()) is not None:
        log.error("Watching report %s failed", code, exc_info=error)


async def follow(
    code: str,
    fights: AsyncIterator[NewFight],
    *,
    handle: HandleRequest,
    turns: Turns,
    post: Post,
    histories: Histories,
) -> None:
    """Analyze and post each new pull of the watched report, one at a time like a /check,
    until cancelled. A pull that can't be posted is logged, and watching goes on. When watching
    fails, say in the channel that it stopped.

    Each analyzed pull's summary is added to the report's history, and the history goes with
    the next pull's request.
    """
    pulls = histories.pop(code, [])
    histories[code] = pulls  # the report watched last comes last, for /stats
    try:
        async for new in fights:
            log.info(
                "New boss pull in report %s: %s, pull %d (fight %d)",
                code,
                new.fight.name,
                new.pull,
                new.fight.id,
            )
            request = AnalyzeRequest(fight_url=new.url, pull=new.pull, previous=tuple(pulls))
            work = partial(reply, handle, request)
            text, analysis = await in_turn(turns, work, start=quiet, wait=quiet)
            if analysis is None:
                heading = fight_title(new)
            else:
                pulls.append(analysis.pull)
                heading = analysis_title(analysis)
            try:
                await post(f"{heading}\n\n{text}")
            except Exception:
                log.exception(
                    "Could not post fight %d of report %s; still watching", new.fight.id, code
                )
    except RequestRejected as error:
        log.info("Stopped watching report %s: %s", code, error)
        notice = f"{stopped(code)}: {error}"
    except Exception:
        log.exception("Stopped watching report %s after an error", code)
        notice = f"{stopped(code)} из-за ошибки. Подробности в логе бота."
    else:
        notice = f"{stopped(code)}."
    await post(notice)


def stopped(code: str) -> str:
    """That watching the report stopped, without the final period."""
    return f"Отслеживание отчёта {code} остановлено"


def _watch_notice(started: WatchStarted, previous: str | None) -> str:
    """The reply to a /watch that started."""
    skipped = started.skipped
    already = f" Пуллы, которые уже есть в отчёте ({skipped}), пропущены." if skipped else ""
    watching = (
        f"👀 Отслеживаю отчёт {started.report_code}. Каждый новый пулл босса будет разобран "
        f"здесь.{already} Остановить: /stop."
    )
    return watching if previous is None else f"{stopped(previous)}.\n{watching}"


def fight_title(new: NewFight) -> str:
    """The line above a watched pull whose analysis failed: what the report's listing tells."""
    fight = new.fight
    return title(fight.name, fight.difficulty, new.pull, fight.kill, None, new.url)


def stats_text(stats: PullStats, histories: Histories) -> str:
    """The reply to /stats: statistics over the pulls of the report watched last."""
    if not histories:
        return NO_STATS
    code, pulls = next(reversed(histories.items()))
    return discord_text(stats(code, tuple(pulls)))
