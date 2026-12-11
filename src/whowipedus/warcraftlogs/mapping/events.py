"""What the event streams add up to: damage taken from enemies, enemy casts, debuffs, and who
interrupted what."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping

from whowipedus.schemas.logs import (
    AbilityDamage,
    Debuff,
    EnemyCasts,
    PlayerDamage,
    PlayerInterrupts,
    PlayerTimes,
)
from whowipedus.warcraftlogs.mapping.common import (
    ENVIRONMENT_ID,
    Json,
    ability_name,
    actor_name,
    seconds,
)

# Warcraft Logs' sourceMarker: the raid target icons in the game's order.
RAID_MARKERS = {
    1: "Star",
    2: "Circle",
    3: "Diamond",
    4: "Triangle",
    5: "Moon",
    6: "Square",
    7: "Cross",
    8: "Skull",
}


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


def interrupt_times(
    events: Iterable[Json],
    player_ids: set[int],
    owners: Mapping[int, int],
    names: Mapping[int, str],
    start: float,
) -> dict[int, tuple[PlayerInterrupts, ...]]:
    """By the game id of the spell interrupted: when each player interrupted each enemy casting
    it. A pet's interrupts count for its owner."""
    times: defaultdict[int, defaultdict[tuple[int, str], list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for event in events:
        player = owners.get(event.get("sourceID", ENVIRONMENT_ID), event.get("sourceID"))
        if event.get("type") != "interrupt" or player not in player_ids:
            continue
        enemy = _enemy_name(
            names, event.get("targetID", ENVIRONMENT_ID), event.get("targetInstance")
        )
        spell = times[event["extraAbilityGameID"]]
        spell[(player, enemy)].append(seconds(event["timestamp"], start))
    return {
        spell: tuple(
            PlayerInterrupts(actor_name(names, player), enemy, tuple(player_times))
            for (player, enemy), player_times in by_player.items()
        )
        for spell, by_player in times.items()
    }


def enemy_markers(
    enemy_casts: Iterable[Json], friendly: set[int], names: Mapping[int, str]
) -> dict[str, str]:
    """The raid marker each enemy had when it last cast, by its name numbered as in the
    Interrupts table. Warcraft Logs puts it in a cast's sourceMarker, 1 to 8."""
    markers: dict[str, str] = {}
    for event in enemy_casts:
        source = event.get("sourceID", ENVIRONMENT_ID)
        marker = RAID_MARKERS.get(event.get("sourceMarker") or 0)
        if marker and source not in friendly:
            markers[_enemy_name(names, source, event.get("sourceInstance"))] = marker
    return markers


def _enemy_name(names: Mapping[int, str], actor_id: int, instance: int | None) -> str:
    """Numbered, as "Weakened Doomscale 2", when the report numbers several of the same enemy,
    as Warcraft Logs' own tables name them."""
    name = actor_name(names, actor_id)
    return f"{name} {instance}" if instance else name
