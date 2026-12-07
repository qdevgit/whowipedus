"""What the event streams add up to: damage taken from enemies, enemy casts, and debuffs."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping

from whowipedus.schemas.logs import AbilityDamage, Debuff, EnemyCasts, PlayerDamage, PlayerTimes
from whowipedus.warcraftlogs.mapping.common import (
    ENVIRONMENT_ID,
    Json,
    ability_name,
    actor_name,
    seconds,
)


def map_damage_taken(
    events: Iterable[Json],
    player_ids: set[int],
    friendly: set[int],
    names: Mapping[int, str],
    abilities: Mapping[int, str],
) -> tuple[AbilityDamage, ...]:
    """Damage players took from enemies (absorbed damage included), by ability, with every
    player's share. Damage from players and their pets is left out."""
    amounts: defaultdict[int, Counter[int]] = defaultdict(Counter)
    hits: defaultdict[int, Counter[int]] = defaultdict(Counter)
    sources: defaultdict[int, Counter[int]] = defaultdict(Counter)
    for event in events:
        source = event.get("sourceID", ENVIRONMENT_ID)
        player = event.get("targetID")
        if event.get("type") != "damage" or player not in player_ids or source in friendly:
            continue
        ability = event["abilityGameID"]
        amount = int(event.get("amount", 0)) + int(event.get("absorbed", 0))
        amounts[ability][player] += amount
        hits[ability][player] += 1
        sources[ability][source] += amount
    damage = [
        AbilityDamage(
            ability=ability_name(abilities, ability),
            source=actor_name(names, sources[ability].most_common(1)[0][0]),
            total=sum(by_player.values()),
            hits=sum(hits[ability].values()),
            players=tuple(
                PlayerDamage(actor_name(names, player), amount, hits[ability][player])
                for player, amount in by_player.most_common()
            ),
        )
        for ability, by_player in amounts.items()
    ]
    return tuple(sorted((d for d in damage if d.total > 0), key=lambda d: -d.total))


def map_enemy_casts(
    events: Iterable[Json],
    friendly: set[int],
    names: Mapping[int, str],
    abilities: Mapping[int, str],
    start: float,
) -> tuple[EnemyCasts, ...]:
    """When each enemy cast each ability, in the order they were first cast."""
    times: defaultdict[tuple[str, str], list[float]] = defaultdict(list)
    for event in events:
        source = event.get("sourceID", ENVIRONMENT_ID)
        if event.get("type") == "cast" and source not in friendly:
            key = (actor_name(names, source), ability_name(abilities, event["abilityGameID"]))
            times[key].append(seconds(event["timestamp"], start))
    return tuple(EnemyCasts(source, ability, tuple(t)) for (source, ability), t in times.items())


def map_debuffs(
    events: Iterable[Json],
    player_ids: set[int],
    friendly: set[int],
    names: Mapping[int, str],
    abilities: Mapping[int, str],
    start: float,
) -> tuple[Debuff, ...]:
    """Debuffs enemies put on players: who got each one and when, in the order they came."""
    times: defaultdict[tuple[int, int], list[float]] = defaultdict(list)
    for event in events:
        player = event.get("targetID")
        source = event.get("sourceID", ENVIRONMENT_ID)
        if event.get("type") == "applydebuff" and player in player_ids and source not in friendly:
            times[(event["abilityGameID"], player)].append(seconds(event["timestamp"], start))
    targets: defaultdict[int, list[PlayerTimes]] = defaultdict(list)
    for (ability, player), player_times in times.items():
        targets[ability].append(PlayerTimes(actor_name(names, player), tuple(player_times)))
    return tuple(Debuff(ability_name(abilities, a), tuple(t)) for a, t in targets.items())
