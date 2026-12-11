"""Warcraft Logs data, normalized for the rest of the app.

Produced by whowipedus.warcraftlogs, consumed by whowipedus.core. All of FightData goes into the
prompt as JSON, so it holds compact summaries of a fight, never raw events. Every time is in
seconds from the pull, rounded to 0.1 s.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReportRef:
    """Points at a report, and optionally at one fight in it."""

    code: str
    fight_id: int | None = None  # None: the last fight in the report


@dataclass(frozen=True, slots=True)
class FightListing:
    """A boss pull as its report lists it, before any of its data is fetched."""

    id: int
    encounter_id: int
    name: str
    difficulty: str | None  # "Mythic", "Heroic", ...
    kill: bool | None  # None: no outcome yet
    end: float  # seconds from the report's start


@dataclass(frozen=True, slots=True)
class Phase:
    name: str
    start: float
    intermission: bool


@dataclass(frozen=True, slots=True)
class Fight:
    id: int
    encounter_id: int
    name: str
    zone: str | None
    difficulty: str | None  # "Mythic", "Heroic", ...
    size: int | None  # players in the raid
    kill: bool | None
    duration: float
    boss_hp_left: float | None  # percent of the current boss's health left at the end
    fight_left: float | None  # percent of the whole encounter left, all phases counted
    average_item_level: float | None
    phases: tuple[Phase, ...]  # in the order they started


@dataclass(frozen=True, slots=True)
class NamedAmount:
    name: str
    amount: int


@dataclass(frozen=True, slots=True)
class Cooldown:
    """A tracked cooldown (raid, external, personal or utility) and when a player used it."""

    ability: str
    kind: str  # "raid", "external", "personal", "utility", "potion"
    times: tuple[float, ...]  # one per use: a channel's ticks count once


@dataclass(frozen=True, slots=True)
class Player:
    name: str
    class_name: str
    spec: str | None
    role: str | None  # "tank", "healer", "dps"
    dps: int
    hps: int
    active_percent: int | None  # share of the fight spent casting or attacking
    cooldowns: tuple[Cooldown, ...]  # in the order first used


@dataclass(frozen=True, slots=True)
class Hit:
    time: float
    ability: str
    source: str
    amount: int
    absorbed: int
    overkill: int


@dataclass(frozen=True, slots=True)
class Death:
    player: str
    time: float
    killing_ability: str | None
    overkill: int | None
    damage_taken: tuple[NamedAmount, ...]  # by ability, in Warcraft Logs' death recap window
    healing_received: int  # in the same window
    last_hits: tuple[Hit, ...]


@dataclass(frozen=True, slots=True)
class BriefDeath:
    """Who died, when and from what, without the death recap."""

    player: str
    time: float
    killing_ability: str | None


@dataclass(frozen=True, slots=True)
class PlayerDamage:
    player: str
    amount: int
    hits: int


@dataclass(frozen=True, slots=True)
class AbilityDamage:
    """Damage that players took from one enemy ability."""

    ability: str
    source: str  # the enemy that dealt most of it
    total: int
    hits: int
    players: tuple[PlayerDamage, ...]  # most damage first


@dataclass(frozen=True, slots=True)
class EnemyCasts:
    source: str
    ability: str
    times: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class PlayerTimes:
    player: str
    times: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class Debuff:
    """A debuff that enemies put on players, with who got it and when."""

    ability: str
    targets: tuple[PlayerTimes, ...]


@dataclass(frozen=True, slots=True)
class PlayerInterrupts:
    """When one player interrupted one enemy's casts of a spell."""

    player: str
    enemy: str  # numbered, as "Weakened Doomscale 2", when several enemies share the name
    times: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class UninterruptedCast:
    enemy: str  # numbered as in PlayerInterrupts
    time: float
    marker: str | None = None  # the raid marker on the enemy ("Skull"), if it had one


@dataclass(frozen=True, slots=True)
class Interrupt:
    """An enemy spell that players can interrupt."""

    ability: str
    started: int
    interrupted: int
    completed: int  # casts that went through
    by: tuple[PlayerInterrupts, ...]  # in the order of each one's first interrupt
    missed: tuple[UninterruptedCast, ...]  # the casts that went through, in time order


@dataclass(frozen=True, slots=True)
class Dispel:
    """A debuff on players that can be dispelled."""

    ability: str
    applied: int
    dispelled: int
    by: tuple[NamedAmount, ...]  # dispels per player


@dataclass(frozen=True, slots=True)
class FightData:
    """Everything an analyzer gets to see about one fight."""

    report_code: str
    fight: Fight
    players: tuple[Player, ...]  # tanks, then healers, then dps
    deaths: tuple[Death, ...]  # the first few, in time order
    later_deaths: tuple[BriefDeath, ...]  # every death after those, in time order
    damage_taken: tuple[AbilityDamage, ...]  # from enemies, by ability, most first
    enemy_casts: tuple[EnemyCasts, ...]
    debuffs: tuple[Debuff, ...]
    interrupts: tuple[Interrupt, ...]
    dispels: tuple[Dispel, ...]
    damage_to_enemies: tuple[NamedAmount, ...]  # damage players dealt to each enemy, most first
    # interrupt casts that interrupted nothing, per player: their interrupt was then on cooldown
    wasted_interrupts: tuple[PlayerTimes, ...] = ()
