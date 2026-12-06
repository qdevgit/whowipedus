"""Warcraft Logs data, normalized for the rest of the app.

Produced by whowipedus.warcraftlogs, consumed by whowipedus.core. Add fields here as analyses
need more of the report (damage taken, interrupts, dispels, buffs...).
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReportRef:
    """Points at a report, and optionally at one fight in it."""

    code: str
    fight_id: int | None = None  # None: the last fight in the report


@dataclass(frozen=True, slots=True)
class Actor:
    id: int
    name: str
    type: str  # "Player", "NPC", "Pet"
    sub_type: str  # class for players ("Mage"), "Boss" for bosses


@dataclass(frozen=True, slots=True)
class Fight:
    id: int
    encounter_id: int
    name: str
    difficulty: int | None
    kill: bool | None
    start_time: int  # ms from report start
    end_time: int  # ms from report start
    boss_percentage: float | None  # boss HP left on a wipe


@dataclass(frozen=True, slots=True)
class Death:
    actor_id: int
    timestamp: int  # ms from report start
    killing_ability: str | None


@dataclass(frozen=True, slots=True)
class FightData:
    """Everything an analyzer gets to see about one fight."""

    report_code: str
    fight: Fight
    actors: tuple[Actor, ...]
    deaths: tuple[Death, ...]
