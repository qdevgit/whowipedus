"""The use case behind /watch: find each boss pull added to a report, for a channel to analyze.

Watching starts by listing the report's boss pulls: they are skipped. Then the report is listed
every WATCH_POLL_SECONDS, and each new pull is yielded once it is complete. Live logging lists
a pull while it is still going, and may list it before all of it is uploaded. So a pull counts
as complete once it has ended, which it has when it has an outcome (a kill or a wipe) or when a
later pull has started, and two listings in a row show it the same.
"""

import asyncio
from collections.abc import AsyncIterator, Container, Iterable, Sequence

from whowipedus.constants import WATCH_MAX_FAILED_POLLS, WATCH_POLL_SECONDS
from whowipedus.core.fight_url import fight_link, parse_report_url
from whowipedus.schemas.commands import WatchRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import FightListing
from whowipedus.schemas.ports import ListFights
from whowipedus.schemas.watch import NewFight, WatchStarted


async def watch_report(
    request: WatchRequest,
    *,
    list_fights: ListFights,
    poll_seconds: float = WATCH_POLL_SECONDS,
    max_failed_polls: int = WATCH_MAX_FAILED_POLLS,
) -> tuple[WatchStarted, AsyncIterator[NewFight]]:
    """Implements the WatchReport port once list_fights is bound.

    Raises RequestRejected for a link that isn't a Warcraft Logs report, before any IO, and for
    a report that can't be read. A fight in the link is ignored.
    """
    code = parse_report_url(request.report_url)
    fights = await list_fights(code)
    new = _new_fights(
        code,
        fights,
        list_fights=list_fights,
        poll_seconds=poll_seconds,
        max_failed_polls=max_failed_polls,
    )
    return WatchStarted(report_code=code, skipped=len(fights)), new


async def _new_fights(
    code: str,
    skipped: Sequence[FightListing],
    *,
    list_fights: ListFights,
    poll_seconds: float,
    max_failed_polls: int,
) -> AsyncIterator[NewFight]:
    """List the report every `poll_seconds` and yield each complete pull not in `skipped`.

    Polling pauses while the caller handles a pull, and resumes when it asks for the next one.
    A failed listing is tried again at the next poll. A RequestRejected (the report was deleted
    or made private), or `max_failed_polls` failures in a row, end the watch with that error.
    """
    done = {fight.id for fight in skipped}
    previous: Sequence[FightListing] = skipped
    failures = 0
    while True:
        await asyncio.sleep(poll_seconds)
        try:
            current = await list_fights(code)
        except RequestRejected:
            raise
        except Exception:
            failures += 1
            if failures >= max_failed_polls:
                raise
            continue
        failures = 0
        for fight in _ready_fights(current, previous, done):
            done.add(fight.id)
            yield NewFight(
                fight=fight, pull=_pull_number(fight, current), url=fight_link(code, fight.id)
            )
        previous = current


def _ready_fights(
    current: Sequence[FightListing], previous: Iterable[FightListing], done: Container[int]
) -> tuple[FightListing, ...]:
    """Pulls not in `done` that have ended and that `current` lists just as `previous` did, in
    the report's order. A pull has ended once it has an outcome, or once a later pull has
    started: the last pull in the report without one may still be going."""
    unchanged = set(previous)
    latest = current[-1] if current else None
    return tuple(
        fight
        for fight in current
        if fight.id not in done
        and fight in unchanged
        and (fight.kill is not None or fight is not latest)
    )


def _pull_number(fight: FightListing, fights: Iterable[FightListing]) -> int:
    """Which pull of its boss, at its difficulty, `fight` is among `fights`, counting from 1."""
    return sum(
        1
        for other in fights
        if (other.encounter_id, other.difficulty) == (fight.encounter_id, fight.difficulty)
        and other.id <= fight.id
    )
