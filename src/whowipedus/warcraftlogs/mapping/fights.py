"""The fight itself, and a report's boss pulls as a watch lists them."""

from collections.abc import Iterable
from types import MappingProxyType

from whowipedus.schemas.logs import Fight, FightListing, Phase
from whowipedus.warcraftlogs.mapping.common import Json, rounded, seconds

DIFFICULTIES = MappingProxyType({1: "LFR", 3: "Normal", 4: "Heroic", 5: "Mythic", 10: "Mythic+"})


def map_fight(raw: Json, report: Json) -> Fight:
    return Fight(
        id=raw["id"],
        encounter_id=raw["encounterID"],
        name=raw["name"],
        zone=(report.get("zone") or {}).get("name"),
        difficulty=_difficulty_name(raw.get("difficulty")),
        size=raw.get("size"),
        kill=raw.get("kill"),
        duration=round((raw["endTime"] - raw["startTime"]) / 1000, 1),
        boss_hp_left=raw.get("bossPercentage"),
        fight_left=raw.get("fightPercentage"),
        average_item_level=rounded(raw.get("averageItemLevel")),
        phases=_map_phases(raw, report.get("phases") or []),
    )


def map_fight_listing(fights: Iterable[Json]) -> tuple[FightListing, ...]:
    """The report's boss pulls, from FIGHTS_QUERY."""
    return tuple(
        FightListing(
            id=raw["id"],
            encounter_id=raw["encounterID"],
            name=raw["name"],
            difficulty=_difficulty_name(raw.get("difficulty")),
            kill=raw.get("kill"),
            end=raw["endTime"] / 1000,
        )
        for raw in fights
    )


def _difficulty_name(difficulty: int | None) -> str | None:
    return None if difficulty is None else DIFFICULTIES.get(difficulty, str(difficulty))


def _map_phases(raw_fight: Json, encounters: Iterable[Json]) -> tuple[Phase, ...]:
    """The phases the fight went through, named from the report's phase list for its boss."""
    known: list[Json] = next(
        (e["phases"] for e in encounters if e["encounterID"] == raw_fight["encounterID"]), []
    )
    info = {phase["id"]: phase for phase in known}
    start = float(raw_fight["startTime"])
    return tuple(
        Phase(
            name=info.get(change["id"], {}).get("name") or f"Phase {change['id']}",
            start=seconds(change["startTime"], start),
            intermission=bool(info.get(change["id"], {}).get("isIntermission")),
        )
        for change in raw_fight.get("phaseTransitions") or []
    )
