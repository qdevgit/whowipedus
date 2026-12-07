from collections.abc import AsyncIterator

import pytest

from whowipedus.core.watch import watch_report
from whowipedus.schemas.commands import WatchRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import FightListing
from whowipedus.schemas.ports import ListFights
from whowipedus.schemas.watch import NewFight

URL = "https://www.warcraftlogs.com/reports/abc123?fight=3"

type Listing = tuple[FightListing, ...]


def pull(
    fight_id: int,
    end: float,
    *,
    boss: int = 1,
    difficulty: str = "Mythic",
    kill: bool | None = False,
) -> FightListing:
    return FightListing(
        id=fight_id,
        encounter_id=boss,
        name=f"Boss {boss}",
        difficulty=difficulty,
        kill=kill,
        end=end,
    )


def lister(*polls: Listing | Exception) -> ListFights:
    """A ListFights that answers each call with the next of `polls`: a listing, or an error."""
    answers = list(polls)

    async def list_fights(code: str) -> Listing:
        assert code == "abc123"
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return list_fights


async def must_not_list(code: str) -> Listing:
    raise AssertionError("listed")


async def take(fights: AsyncIterator[NewFight], count: int) -> list[NewFight]:
    return [await anext(fights) for _ in range(count)]


async def test_skips_pulls_already_in_the_report_and_yields_a_new_one_once_complete() -> None:
    old, new = pull(1, 100.0), pull(2, 400.0)
    list_fights = lister(
        (old,),
        (old, pull(2, 380.0)),  # live logging may list a pull before all of it is uploaded
        (old, new),
        (old, new),
    )

    started, fights = await watch_report(WatchRequest(URL), list_fights=list_fights, poll_seconds=0)

    assert (started.report_code, started.skipped) == ("abc123", 1)
    assert await take(fights, 1) == [
        NewFight(fight=new, pull=2, url="https://www.warcraftlogs.com/reports/abc123?fight=2")
    ]


async def test_yields_each_pull_once_numbered_per_boss() -> None:
    a1, b2, a3 = pull(1, 10.0), pull(2, 20.0, boss=2), pull(3, 30.0)
    list_fights = lister((), (a1, b2), (a1, b2, a3), (a1, b2, a3), (a1, b2, a3), (a1, b2, a3))

    _, fights = await watch_report(WatchRequest(URL), list_fights=list_fights, poll_seconds=0)

    found = await take(fights, 3)
    assert [(new.fight.id, new.pull) for new in found] == [(1, 1), (2, 1), (3, 2)]


async def test_waits_for_a_pull_to_end_even_when_its_upload_stalls() -> None:
    going, ended = pull(1, 200.0, kill=None), pull(1, 300.0, kill=False)
    list_fights = lister((), (going,), (going,), (going,), (ended,), (ended,))

    _, fights = await watch_report(WatchRequest(URL), list_fights=list_fights, poll_seconds=0)

    assert [new.fight for new in await take(fights, 1)] == [ended]


async def test_counts_a_pull_without_an_outcome_as_ended_once_a_later_one_starts() -> None:
    lost, later = pull(1, 100.0, kill=None), pull(2, 150.0, kill=None)
    list_fights = lister((), (lost,), (lost,), (lost, later), (lost, later))

    _, fights = await watch_report(WatchRequest(URL), list_fights=list_fights, poll_seconds=0)

    assert [new.fight for new in await take(fights, 1)] == [lost]


async def test_numbers_pulls_per_boss_and_difficulty() -> None:
    heroic = tuple(pull(i, 10.0 * i, difficulty="Heroic") for i in (1, 2, 3))
    mythic = pull(4, 40.0)
    list_fights = lister(heroic, (*heroic, mythic), (*heroic, mythic))

    _, fights = await watch_report(WatchRequest(URL), list_fights=list_fights, poll_seconds=0)

    assert [(new.fight.id, new.pull) for new in await take(fights, 1)] == [(4, 1)]


async def test_ignores_the_fight_in_the_link() -> None:
    list_fights = lister(())

    started, _ = await watch_report(
        WatchRequest("https://ru.warcraftlogs.com/reports/abc123?fight=foo"),
        list_fights=list_fights,
    )

    assert started.report_code == "abc123"


async def test_tries_a_failed_listing_again_at_the_next_poll() -> None:
    p1 = pull(1, 10.0)
    list_fights = lister((), (p1,), RuntimeError("timeout"), (p1,), RuntimeError("timeout"), (p1,))

    _, fights = await watch_report(
        WatchRequest(URL), list_fights=list_fights, poll_seconds=0, max_failed_polls=2
    )

    assert [new.fight for new in await take(fights, 1)] == [p1]


async def test_stops_after_too_many_failed_listings_in_a_row() -> None:
    list_fights = lister((), RuntimeError("timeout"), RuntimeError("Warcraft Logs is down"))

    _, fights = await watch_report(
        WatchRequest(URL), list_fights=list_fights, poll_seconds=0, max_failed_polls=2
    )

    with pytest.raises(RuntimeError, match="Warcraft Logs is down"):
        await anext(fights)


async def test_stops_when_the_report_becomes_unreadable() -> None:
    list_fights = lister((), RequestRejected("Report abc123 was not found, or it is private."))

    _, fights = await watch_report(WatchRequest(URL), list_fights=list_fights, poll_seconds=0)

    with pytest.raises(RequestRejected, match="not found"):
        await anext(fights)


async def test_rejects_a_report_it_cannot_read() -> None:
    list_fights = lister(RequestRejected("Report abc123 was not found, or it is private."))

    with pytest.raises(RequestRejected, match="not found"):
        await watch_report(WatchRequest(URL), list_fights=list_fights, poll_seconds=0)


async def test_rejects_a_bad_link_before_listing() -> None:
    with pytest.raises(RequestRejected, match="Expected a link"):
        await watch_report(
            WatchRequest("https://example.com/reports/abc123"), list_fights=must_not_list
        )
