"""How a pull compares with kills of the same boss and difficulty by other raids.

The kills are listed in constants.REFERENCE_KILLS. Every time is in seconds from the pull, as in
logs.
"""

from dataclasses import dataclass

from whowipedus.schemas.logs import EnemyCasts


@dataclass(frozen=True, slots=True)
class TimedAbility:
    time: float
    ability: str


@dataclass(frozen=True, slots=True)
class KillWindow:
    """What one reference kill did in the time the pull lasted."""

    kill: int  # which reference kill, from 1
    raid_cooldowns: tuple[TimedAbility, ...]  # in time order
    deaths: tuple[TimedAbility, ...]  # in time order, with the killing ability


@dataclass(frozen=True, slots=True)
class PlayerRate:
    player: str
    hits_per_cast: float


@dataclass(frozen=True, slots=True)
class HitRate:
    """Hits a player took from an enemy ability for each time an enemy cast it."""

    ability: str
    kills_median: float  # over every player of every kill who was hit
    kills_max: float
    players: tuple[PlayerRate, ...]  # the pull's players well above kills_max, most first


@dataclass(frozen=True, slots=True)
class DispelRate:
    ability: str
    kills_applied: int  # over all the kills, whole fights
    kills_dispelled: int
    applied: int  # in the pull
    dispelled: int


@dataclass(frozen=True, slots=True)
class ReferenceComparison:
    kills: int  # how many reference kills were compared
    window: float  # seconds of each kill compared: the pull's duration and a margin
    unseen_enemy_casts: tuple[EnemyCasts, ...]  # cast in the pull, by no enemy in any kill
    unseen_damage: tuple[str, ...]  # abilities that hit the pull's players, and no one in the kills
    kill_windows: tuple[KillWindow, ...]
    hit_rates: tuple[HitRate, ...]  # only abilities that some player took far more often
    dispels: tuple[DispelRate, ...]
