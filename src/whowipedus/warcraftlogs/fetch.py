"""GraphQL queries for report data, and pure functions that map their JSON to schemas."""

from collections.abc import Iterable, Sequence
from typing import Any

import httpx

from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import Actor, Death, Fight, FightData, ReportRef
from whowipedus.warcraftlogs.client import graphql

type Json = dict[str, Any]

REPORT_QUERY = """
query Report($code: String!) {
  reportData {
    report(code: $code) {
      fights {
        id encounterID name difficulty kill startTime endTime fightPercentage friendlyPlayers
      }
      masterData {
        actors { id name type subType }
        abilities { gameID name }
      }
    }
  }
}
"""

DEATHS_QUERY = """
query Deaths($code: String!, $fightId: Int!, $startTime: Float!, $endTime: Float!) {
  reportData {
    report(code: $code) {
      events(fightIDs: [$fightId], dataType: Deaths, startTime: $startTime, endTime: $endTime) {
        data
        nextPageTimestamp
      }
    }
  }
}
"""


async def fetch_fight(ref: ReportRef, *, http: httpx.AsyncClient, token: str) -> FightData:
    """Fetch one fight (the last one if ref.fight_id is None) with its players and their deaths."""
    data = await graphql(http, token=token, query=REPORT_QUERY, variables={"code": ref.code})
    report = report_or_reject(data, ref.code)
    raw_fight = pick_fight(report["fights"], ref)
    fight = map_fight(raw_fight)
    players = map_players(report["masterData"]["actors"], raw_fight.get("friendlyPlayers") or [])
    events = await fetch_death_events(http, token, ref.code, fight)
    return FightData(
        report_code=ref.code,
        fight=fight,
        actors=players,
        deaths=map_deaths(
            events, report["masterData"]["abilities"], {player.id for player in players}
        ),
    )


async def fetch_death_events(
    http: httpx.AsyncClient, token: str, code: str, fight: Fight
) -> list[Json]:
    """Fetch every page of the fight's death events."""
    events: list[Json] = []
    start: float | None = fight.start_time
    while start is not None:
        variables = {
            "code": code,
            "fightId": fight.id,
            "startTime": start,
            "endTime": fight.end_time,
        }
        data = await graphql(http, token=token, query=DEATHS_QUERY, variables=variables)
        page = report_or_reject(data, code)["events"]
        events.extend(page["data"])
        start = page["nextPageTimestamp"]
    return events


def report_or_reject(data: Json, code: str) -> Json:
    report: Json | None = data["reportData"]["report"]
    if report is None:
        raise RequestRejected(f"Report {code} was not found, or it is private.")
    return report


def pick_fight(fights: Sequence[Json], ref: ReportRef) -> Json:
    if not fights:
        raise RequestRejected(f"Report {ref.code} has no fights.")
    if ref.fight_id is None:
        return fights[-1]
    found = next((fight for fight in fights if fight["id"] == ref.fight_id), None)
    if found is None:
        raise RequestRejected(f"Fight {ref.fight_id} was not found in report {ref.code}.")
    return found


def map_fight(raw: Json) -> Fight:
    return Fight(
        id=raw["id"],
        encounter_id=raw["encounterID"],
        name=raw["name"],
        difficulty=raw.get("difficulty"),
        kill=raw.get("kill"),
        start_time=int(raw["startTime"]),
        end_time=int(raw["endTime"]),
        boss_percentage=raw.get("fightPercentage"),
    )


def map_players(actors: Iterable[Json], player_ids: Iterable[int]) -> tuple[Actor, ...]:
    """Keep only the actors that were players in the fight."""
    wanted = set(player_ids)
    return tuple(
        Actor(id=actor["id"], name=actor["name"], type=actor["type"], sub_type=actor["subType"])
        for actor in actors
        if actor["id"] in wanted
    )


def map_deaths(
    events: Iterable[Json], abilities: Iterable[Json], actor_ids: set[int]
) -> tuple[Death, ...]:
    """Keep the death events of the given actors, naming the ability that killed each one."""
    names = {ability["gameID"]: ability["name"] for ability in abilities}
    return tuple(
        Death(
            actor_id=event["targetID"],
            timestamp=int(event["timestamp"]),
            killing_ability=names.get(
                event.get("killingAbilityGameID") or event.get("abilityGameID")
            ),
        )
        for event in events
        if event.get("type") == "death" and event.get("targetID") in actor_ids
    )
