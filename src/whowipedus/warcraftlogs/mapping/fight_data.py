"""Everything about one fight, put together from the other mappers."""

from collections.abc import Iterable, Sequence

from whowipedus.schemas.logs import FightData
from whowipedus.warcraftlogs.mapping.common import (
    Json,
    ability_names,
    actor_names,
    friendly_ids,
    pet_owners,
)
from whowipedus.warcraftlogs.mapping.deaths import map_deaths
from whowipedus.warcraftlogs.mapping.events import (
    enemy_markers,
    interrupt_times,
    map_damage_taken,
    map_debuffs,
    map_enemy_casts,
)
from whowipedus.warcraftlogs.mapping.fights import map_fight
from whowipedus.warcraftlogs.mapping.players import cooldown_casts, map_players, wasted_interrupts
from whowipedus.warcraftlogs.mapping.tables import (
    map_damage_to_enemies,
    map_dispels,
    map_interrupts,
)


def map_fight_data(
    code: str,
    report: Json,
    raw_fight: Json,
    tables: Json,
    *,
    enemy_casts: Sequence[Json],  # read twice, as are casts and interrupts
    debuffs: Iterable[Json],
    casts: Sequence[Json],
    damage_taken: Iterable[Json],
    interrupts: Sequence[Json],
) -> FightData:
    """Everything about one fight. `tables` holds the fight query's tables, by alias."""
    start = float(raw_fight["startTime"])
    fight = map_fight(raw_fight, report)
    actors = report["masterData"]["actors"]
    names = actor_names(actors)
    abilities = ability_names(report["masterData"]["abilities"])
    friendly = friendly_ids(actors)
    owners = pet_owners(actors)
    player_ids = set(raw_fight.get("friendlyPlayers") or [])
    cooldowns = cooldown_casts(casts, player_ids, owners, abilities, start)
    interrupted = interrupt_times(interrupts, player_ids, owners, names, start)
    deaths, later_deaths = map_deaths(tables["deaths"], player_ids, names, start)
    return FightData(
        report_code=code,
        fight=fight,
        players=map_players(actors, player_ids, tables, fight.duration, cooldowns),
        deaths=deaths,
        later_deaths=later_deaths,
        damage_taken=map_damage_taken(damage_taken, player_ids, friendly, names, abilities),
        enemy_casts=map_enemy_casts(enemy_casts, friendly, names, abilities, start),
        debuffs=map_debuffs(debuffs, player_ids, friendly, names, abilities, start),
        interrupts=map_interrupts(
            tables["interrupts"], interrupted, enemy_markers(enemy_casts, friendly, names)
        ),
        dispels=map_dispels(tables["dispels"]),
        damage_to_enemies=map_damage_to_enemies(tables["enemyDamageTaken"]),
        wasted_interrupts=wasted_interrupts(
            casts, interrupts, player_ids, owners, names, abilities, start
        ),
    )
