"""What a pull came to, in short: sent along with the next pulls of its boss, and counted up by
/stats."""

from dataclasses import dataclass

from whowipedus.schemas.logs import BriefDeath


@dataclass(frozen=True, slots=True)
class DispelCount:
    """How often a dispellable debuff went on players in a pull, and how often it was dispelled."""

    ability: str
    applied: int
    dispelled: int


@dataclass(frozen=True, slots=True)
class PullSummary:
    fight_id: int
    encounter_id: int
    boss: str
    difficulty: str | None
    pull: int | None  # which pull of this boss, at this difficulty, from 1; None when not known
    kill: bool | None
    duration: float
    fight_left: float | None  # percent of the whole encounter left, all phases counted
    phase: str | None  # the last phase the pull reached
    first_deaths: tuple[BriefDeath, ...]  # the deaths that came with their recap, in time order
    deaths: int  # every death in the pull
    dispels: tuple[DispelCount, ...]  # over the whole pull, the wipe included
