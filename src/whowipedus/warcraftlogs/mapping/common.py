"""Helpers the mappers share: tables' entries, names of actors and abilities, units."""

from collections.abc import Iterable, Mapping
from typing import Any

type Json = dict[str, Any]

ENVIRONMENT_ID = -1


def table_entries(table: Json) -> list[Json]:
    return list((table.get("data") or {}).get("entries") or [])


def entries_by_id(table: Json) -> dict[int, Json]:
    return {entry["id"]: entry for entry in table_entries(table) if "id" in entry}


def actor_names(actors: Iterable[Json]) -> dict[int, str]:
    return {actor["id"]: actor["name"] for actor in actors}


def ability_names(abilities: Iterable[Json]) -> dict[int, str]:
    return {ability["gameID"]: ability["name"] for ability in abilities}


def pet_owners(actors: Iterable[Json]) -> dict[int, int]:
    return {actor["id"]: actor["petOwner"] for actor in actors if actor.get("petOwner")}


def friendly_ids(actors: Iterable[Json]) -> set[int]:
    """Players and their pets."""
    return {actor["id"] for actor in actors if actor["type"] in ("Player", "Pet")}


def actor_name(names: Mapping[int, str], actor_id: int) -> str:
    return names.get(actor_id) or ("Environment" if actor_id == ENVIRONMENT_ID else f"#{actor_id}")


def ability_name(abilities: Mapping[int, str], game_id: int) -> str:
    return abilities.get(game_id) or f"spell {game_id}"


def seconds(timestamp: float, start: float) -> float:
    """A report timestamp (ms) as seconds from the pull."""
    return round((timestamp - start) / 1000, 1)


def per_second(total: float, duration: float) -> int:
    return round(total / duration) if duration else 0


def percent(part: float, whole: float) -> int:
    return round(100 * part / whole) if whole else 0


def rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 1)
