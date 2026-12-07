"""Compare a pull with reference kills of its boss: what the kills did in the time the pull lasted.

The analyzer doesn't know the mechanics of a boss newer than its training, and guesses them. A
kill by another raid shows them: which enemy abilities a raid that handles the mechanics never
sees, which raid cooldowns it uses when, and how often its players get hit by each ability.
Many bosses run on a fixed timeline, so a kill's times match a pull's within a few seconds.

Rates are hits per enemy cast, not per minute, so a short wipe compares fairly with a whole
kill.
"""

import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence

from whowipedus.constants import HIT_RATE_MARGIN, REFERENCE_MARGIN_SECONDS, STATS_TOP
from whowipedus.schemas.logs import BriefDeath, Death, FightData, ReportRef
from whowipedus.schemas.reference import (
    DispelRate,
    HitRate,
    KillWindow,
    PlayerRate,
    ReferenceComparison,
    TimedAbility,
)


def reference_refs(
    data: FightData, references: Mapping[tuple[int, str], Sequence[ReportRef]]
) -> tuple[ReportRef, ...]:
    """The reference kills of the fight's boss and difficulty, the fight itself left out."""
    fight = data.fight
    refs = references.get((fight.encounter_id, fight.difficulty or ""), ())
    itself = ReportRef(data.report_code, fight.id)
    return tuple(ref for ref in refs if ref != itself)


def compare_with_kills(data: FightData, kills: Sequence[FightData]) -> ReferenceComparison:
    window = data.fight.duration + REFERENCE_MARGIN_SECONDS
    kill_casts = {(casts.source, casts.ability) for kill in kills for casts in kill.enemy_casts}
    kill_damage = {damage.ability for kill in kills for damage in kill.damage_taken}
    return ReferenceComparison(
        kills=len(kills),
        window=window,
        unseen_enemy_casts=tuple(
            casts for casts in data.enemy_casts if (casts.source, casts.ability) not in kill_casts
        ),
        unseen_damage=tuple(
            damage.ability for damage in data.damage_taken if damage.ability not in kill_damage
        ),
        kill_windows=tuple(
            _kill_window(number, kill, window) for number, kill in enumerate(kills, start=1)
        ),
        hit_rates=_hit_rates(data, kills),
        dispels=_dispel_rates(data, kills),
    )


def _kill_window(number: int, kill: FightData, window: float) -> KillWindow:
    cooldowns = [
        TimedAbility(time, cooldown.ability)
        for player in kill.players
        for cooldown in player.cooldowns
        if cooldown.kind == "raid"
        for time in cooldown.times
        if time <= window
    ]
    every_death: list[Death | BriefDeath] = [*kill.deaths, *kill.later_deaths]
    deaths = [
        TimedAbility(death.time, death.killing_ability or "?")
        for death in every_death
        if death.time <= window
    ]
    return KillWindow(
        kill=number,
        raid_cooldowns=tuple(sorted(cooldowns, key=lambda use: use.time)),
        deaths=tuple(sorted(deaths, key=lambda death: death.time)),
    )


def _hit_rates(data: FightData, kills: Sequence[FightData]) -> tuple[HitRate, ...]:
    """Abilities some of the pull's players took more than HIT_RATE_MARGIN times as often per
    cast as anyone in the kills."""
    in_kills: dict[str, list[float]] = {}
    for kill in kills:
        for ability, rates in _rates(kill).items():
            in_kills.setdefault(ability, []).extend(rate for _, rate in rates)
    hit_rates = []
    for ability, rates in _rates(data).items():
        kill_rates = in_kills.get(ability)
        if not kill_rates:
            continue
        worst = max(kill_rates)
        over = sorted(
            (
                PlayerRate(player, round(rate, 2))
                for player, rate in rates
                if rate > worst * HIT_RATE_MARGIN
            ),
            key=lambda player: -player.hits_per_cast,
        )
        if over:
            hit_rates.append(
                HitRate(
                    ability=ability,
                    kills_median=round(statistics.median(kill_rates), 2),
                    kills_max=round(worst, 2),
                    players=tuple(over[:STATS_TOP]),
                )
            )
    return tuple(hit_rates)


def _rates(data: FightData) -> dict[str, list[tuple[str, float]]]:
    """For each ability enemies cast, each player's hits from it per cast."""
    casts: Counter[str] = Counter()
    for enemy in data.enemy_casts:
        casts[enemy.ability] += len(enemy.times)
    return {
        damage.ability: [
            (player.player, player.hits / casts[damage.ability]) for player in damage.players
        ]
        for damage in data.damage_taken
        if casts[damage.ability]
    }


def _dispel_rates(data: FightData, kills: Iterable[FightData]) -> tuple[DispelRate, ...]:
    applied: Counter[str] = Counter()
    dispelled: Counter[str] = Counter()
    for kill in kills:
        for dispel in kill.dispels:
            applied[dispel.ability] += dispel.applied
            dispelled[dispel.ability] += dispel.dispelled
    return tuple(
        DispelRate(
            ability=dispel.ability,
            kills_applied=applied[dispel.ability],
            kills_dispelled=dispelled[dispel.ability],
            applied=dispel.applied,
            dispelled=dispel.dispelled,
        )
        for dispel in data.dispels
        if dispel.applied and applied[dispel.ability]
    )
