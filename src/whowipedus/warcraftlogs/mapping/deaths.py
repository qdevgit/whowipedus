"""Deaths, with Warcraft Logs' death recap."""

from collections.abc import Mapping

from whowipedus.schemas.logs import Death, Hit, NamedAmount
from whowipedus.warcraftlogs.mapping.common import (
    ENVIRONMENT_ID,
    Json,
    actor_name,
    seconds,
    table_entries,
)


def map_deaths(
    table: Json, player_ids: set[int], names: Mapping[int, str], start: float
) -> tuple[Death, ...]:
    deaths = [
        _map_death(entry, names, start)
        for entry in table_entries(table)
        if entry.get("id") in player_ids
    ]
    return tuple(sorted(deaths, key=lambda death: death.time))


def _map_death(entry: Json, names: Mapping[int, str], start: float) -> Death:
    damage = sorted(
        (entry.get("damage") or {}).get("abilities") or [], key=lambda a: -a.get("total", 0)
    )
    return Death(
        player=entry["name"],
        time=seconds(entry["timestamp"], start),
        killing_ability=(entry.get("killingBlow") or {}).get("name"),
        overkill=entry.get("overkill"),
        damage_taken=tuple(NamedAmount(a["name"], int(a.get("total", 0))) for a in damage),
        healing_received=int((entry.get("healing") or {}).get("total", 0)),
        last_hits=tuple(
            _map_hit(event, names, start)
            for event in entry.get("events") or []
            if event.get("type") == "damage"
        ),
    )


def _map_hit(event: Json, names: Mapping[int, str], start: float) -> Hit:
    return Hit(
        time=seconds(event["timestamp"], start),
        ability=(event.get("ability") or {}).get("name") or "?",
        source=actor_name(names, event.get("sourceID", ENVIRONMENT_ID)),
        amount=int(event.get("amount", 0)),
        absorbed=int(event.get("absorbed", 0)),
        overkill=int(event.get("overkill", 0)),
    )
