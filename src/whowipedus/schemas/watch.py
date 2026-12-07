"""What watching a report hands back to a channel: the start, then each new boss pull."""

from dataclasses import dataclass

from whowipedus.schemas.logs import FightListing


@dataclass(frozen=True, slots=True)
class WatchStarted:
    report_code: str
    skipped: int  # boss pulls already in the report when the watch started; not analyzed


@dataclass(frozen=True, slots=True)
class NewFight:
    """A boss pull added to the watched report, complete and ready to analyze."""

    fight: FightListing
    pull: int  # which pull of this boss, at this difficulty, it is in the report, counting from 1
    url: str  # the fight's link: analyze it with HandleRequest(AnalyzeRequest(fight_url=url))
