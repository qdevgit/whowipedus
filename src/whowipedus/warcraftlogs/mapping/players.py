"""Players: role, spec, numbers, and when they used each tracked cooldown."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from types import MappingProxyType

from whowipedus.schemas.logs import Cooldown, Player
from whowipedus.warcraftlogs.cooldowns import COOLDOWN_KINDS
from whowipedus.warcraftlogs.mapping.common import (
    ENVIRONMENT_ID,
    Json,
    ability_name,
    entries_by_id,
    per_second,
    percent,
    seconds,
)

ROLES = (("tanks", "tank"), ("healers", "healer"), ("dps", "dps"))
ROLE_ORDER = MappingProxyType({"tank": 0, "healer": 1, "dps": 2})
# Casts of one ability by one player closer than this to the cast before are the same use: a
# channel such as Divine Hymn or Tranquility logs a cast per tick, about 1 s apart, and some
# spells log two casts at once.
SAME_USE_SECONDS = 2.0


def map_players(
    actors: Iterable[Json],
    player_ids: set[int],
    tables: Json,
    duration: float,
    cooldowns: Mapping[int, tuple[Cooldown, ...]],
) -> tuple[Player, ...]:
    """The fight's players with their role and numbers: tanks, then healers, then dps."""
    details = _player_details(tables["playerDetails"])
    damage = entries_by_id(tables["damageDone"])
    healing = entries_by_id(tables["healing"])
    taken = entries_by_id(tables["damageTaken"])
    players = [
        _map_player(
            actor,
            details.get(actor["id"], (None, {})),
            damage.get(actor["id"], {}),
            healing.get(actor["id"], {}),
            taken.get(actor["id"], {}),
            duration,
            cooldowns.get(actor["id"], ()),
        )
        for actor in actors
        if actor["id"] in player_ids
    ]
    return tuple(sorted(players, key=_player_order))


def _map_player(
    actor: Json,
    role_and_details: tuple[str | None, Json],
    damage: Json,
    healing: Json,
    taken: Json,
    duration: float,
    cooldowns: tuple[Cooldown, ...],
) -> Player:
    role, details = role_and_details
    specs = details.get("specs") or []
    healed = healing.get("total", 0)
    overheal = healing.get("overheal", 0)
    active_ms = (healing if role == "healer" else damage).get("activeTime")
    return Player(
        name=actor["name"],
        class_name=actor["subType"],
        spec=specs[0].get("spec") if specs else None,
        role=role,
        item_level=details.get("maxItemLevel"),
        dps=per_second(damage.get("total", 0), duration),
        hps=per_second(healed, duration),
        overheal_percent=percent(overheal, healed + overheal),
        damage_taken=int(taken.get("total", 0)),
        active_percent=None if active_ms is None else percent(active_ms, duration * 1000),
        cooldowns=cooldowns,
    )


def _player_order(player: Player) -> tuple[int, int]:
    output = player.hps if player.role == "healer" else player.dps
    return ROLE_ORDER.get(player.role or "", len(ROLE_ORDER)), -output


def _player_details(raw: Json) -> dict[int, tuple[str | None, Json]]:
    """Each player's role and details, from the playerDetails JSON."""
    groups = (raw.get("data") or {}).get("playerDetails") or {}
    return {player["id"]: (role, player) for key, role in ROLES for player in groups.get(key) or []}


def cooldown_casts(
    events: Iterable[Json],
    player_ids: set[int],
    owners: Mapping[int, int],
    abilities: Mapping[int, str],
    start: float,
) -> dict[int, tuple[Cooldown, ...]]:
    """Per player, when they used each cooldown on the fixed list. A pet's casts count for its
    owner. Casts less than SAME_USE_SECONDS after the one before are the same use."""
    times: defaultdict[tuple[int, str], list[float]] = defaultdict(list)
    for event in events:
        caster = owners.get(event.get("sourceID", ENVIRONMENT_ID), event.get("sourceID"))
        name = ability_name(abilities, event.get("abilityGameID", 0))
        if event.get("type") == "cast" and caster in player_ids and name in COOLDOWN_KINDS:
            times[(caster, name)].append(seconds(event["timestamp"], start))
    by_player: defaultdict[int, list[Cooldown]] = defaultdict(list)
    for (player, name), cast_times in times.items():
        uses = tuple(_uses(cast_times))
        by_player[player].append(Cooldown(name, COOLDOWN_KINDS[name], uses))
    return {player: tuple(cooldowns) for player, cooldowns in by_player.items()}


def _uses(cast_times: list[float]) -> list[float]:
    """The time of each use: casts closer than SAME_USE_SECONDS to the cast before join its use."""
    uses: list[float] = []
    previous: float | None = None
    for time in cast_times:
        if previous is None or time - previous >= SAME_USE_SECONDS:
            uses.append(time)
        previous = time
    return uses
