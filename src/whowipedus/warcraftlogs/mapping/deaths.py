"""Deaths: the first ones with Warcraft Logs' death recap, the later ones in brief."""

from collections.abc import Mapping

from whowipedus.schemas.logs import BriefDeath, Death, Hit, NamedAmount
from whowipedus.warcraftlogs.mapping.common import (
    ENVIRONMENT_ID,
    Json,
    actor_name,
    seconds,
    table_entries,
)

# Deaths that keep their death recap. After five deaths a raid has almost always wiped, so the
# later ones say little about why, and their recaps would make up much of the prompt.
FULL_RECAP_DEATHS = 5


def map_deaths(
    table: Json, player_ids: set[int], names: Mapping[int, str], start: float
) -> tuple[tuple[Death, ...], tuple[BriefDeath, ...]]:
    """Players' deaths in time order: the first FULL_RECAP_DEATHS with their death recap, and the
    rest with only who died, when and from what."""
    entries = sorted(
        (entry for entry in table_entries(table) if entry.get("id") in player_ids),
        key=lambda entry: float(entry["timestamp"]),
    )
    return (
        tuple(_map_death(entry, names, start) for entry in entries[:FULL_RECAP_DEATHS]),
        tuple(
            BriefDeath(entry["name"], seconds(entry["timestamp"], start), _killing_ability(entry))
            for entry in entries[FULL_RECAP_DEATHS:]
        ),
    )


def _map_death(entry: Json, names: Mapping[int, str], start: float) -> Death:
    damage = sorted(
        (entry.get("damage") or {}).get("abilities") or [], key=lambda a: -a.get("total", 0)
    )
    return Death(
        player=entry["name"],
        time=seconds(entry["timestamp"], start),
        killing_ability=_killing_ability(entry),
        overkill=entry.get("overkill"),
        damage_taken=tuple(NamedAmount(a["name"], int(a.get("total", 0))) for a in damage),
        healing_received=int((entry.get("healing") or {}).get("total", 0)),
        last_hits=tuple(
            _map_hit(event, names, start)
            for event in entry.get("events") or []
            if event.get("type") == "damage"
        ),
    )


def _killing_ability(entry: Json) -> str | None:
    name: str | None = (entry.get("killingBlow") or {}).get("name")
    return name


def _map_hit(event: Json, names: Mapping[int, str], start: float) -> Hit:
    return Hit(
        time=seconds(event["timestamp"], start),
        ability=(event.get("ability") or {}).get("name") or "?",
        source=actor_name(names, event.get("sourceID", ENVIRONMENT_ID)),
        amount=int(event.get("amount", 0)),
        absorbed=int(event.get("absorbed", 0)),
        overkill=int(event.get("overkill", 0)),
    )
