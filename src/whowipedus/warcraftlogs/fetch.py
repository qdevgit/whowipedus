"""GraphQL queries for one fight or a report's boss pulls, and the requests that run them.

fetch_fight makes three kinds of request: the report (fights, actors, abilities, phase names),
one query for all the fight's tables (players, deaths, damage and healing, interrupts,
dispels), and four event streams (enemy casts, debuffs on players, player casts, damage taken).
list_fights makes one small request, which a watch repeats. mapping turns the JSON into
schemas.
"""

import asyncio
from collections.abc import Mapping, Sequence

import httpx

from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import FightData, FightListing, ReportRef
from whowipedus.warcraftlogs.client import graphql
from whowipedus.warcraftlogs.mapping import Json, map_fight_data, map_fight_listing

EVENTS_PAGE_LIMIT = 10000

REPORT_QUERY = """
query Report($code: String!) {
  reportData {
    report(code: $code) {
      zone { name }
      phases { encounterID phases { id name isIntermission } }
      fights {
        id encounterID name difficulty size kill startTime endTime
        fightPercentage bossPercentage averageItemLevel friendlyPlayers
        phaseTransitions { id startTime }
      }
      masterData {
        actors { id name type subType petOwner }
        abilities { gameID name }
      }
    }
  }
}
"""

# Boss pulls only (killType: Encounters), so trash pulls are never watched. Costs 1 point.
FIGHTS_QUERY = """
query Fights($code: String!) {
  reportData {
    report(code: $code) {
      fights(killType: Encounters) { id encounterID name difficulty kill endTime }
    }
  }
}
"""

TABLES_QUERY = """
query Tables($code: String!, $fightIds: [Int]!, $startTime: Float!, $endTime: Float!) {
  reportData {
    report(code: $code) {
      playerDetails(fightIDs: $fightIds)
      deaths: table(
        dataType: Deaths, fightIDs: $fightIds, startTime: $startTime, endTime: $endTime
      )
      damageDone: table(
        dataType: DamageDone, fightIDs: $fightIds, startTime: $startTime, endTime: $endTime
      )
      healing: table(
        dataType: Healing, fightIDs: $fightIds, startTime: $startTime, endTime: $endTime
      )
      damageTaken: table(
        dataType: DamageTaken, fightIDs: $fightIds, startTime: $startTime, endTime: $endTime
      )
      enemyDamageTaken: table(
        dataType: DamageTaken, hostilityType: Enemies,
        fightIDs: $fightIds, startTime: $startTime, endTime: $endTime
      )
      interrupts: table(
        dataType: Interrupts, fightIDs: $fightIds, startTime: $startTime, endTime: $endTime
      )
      dispels: table(
        dataType: Dispels, fightIDs: $fightIds, startTime: $startTime, endTime: $endTime
      )
    }
  }
}
"""

EVENTS_QUERY = """
query Events(
  $code: String!, $fightIds: [Int]!, $startTime: Float!, $endTime: Float!,
  $dataType: EventDataType!, $hostilityType: HostilityType!, $limit: Int!
) {
  reportData {
    report(code: $code) {
      events(
        fightIDs: $fightIds, startTime: $startTime, endTime: $endTime,
        dataType: $dataType, hostilityType: $hostilityType, limit: $limit
      ) {
        data
        nextPageTimestamp
      }
    }
  }
}
"""


async def fetch_fight(ref: ReportRef, *, http: httpx.AsyncClient, token: str) -> FightData:
    """Fetch one fight (the last one if ref.fight_id is None) with all an analysis can use."""
    data = await graphql(http, token=token, query=REPORT_QUERY, variables={"code": ref.code})
    report = report_or_reject(data, ref.code)
    raw_fight = pick_fight(report["fights"], ref)
    span = {
        "code": ref.code,
        "fightIds": [raw_fight["id"]],
        "startTime": raw_fight["startTime"],
        "endTime": raw_fight["endTime"],
    }
    tables, enemy_casts, debuffs, casts, damage_taken = await asyncio.gather(
        _fetch_tables(http, token, span),
        _fetch_events(http, token, span, "Casts", "Enemies"),
        _fetch_events(http, token, span, "Debuffs", "Friendlies"),
        _fetch_events(http, token, span, "Casts", "Friendlies"),
        _fetch_events(http, token, span, "DamageTaken", "Friendlies"),
    )
    return map_fight_data(
        ref.code,
        report,
        raw_fight,
        tables,
        enemy_casts=enemy_casts,
        debuffs=debuffs,
        casts=casts,
        damage_taken=damage_taken,
    )


async def list_fights(
    code: str, *, http: httpx.AsyncClient, token: str
) -> tuple[FightListing, ...]:
    """The report's boss pulls, in the order they happened."""
    data = await graphql(http, token=token, query=FIGHTS_QUERY, variables={"code": code})
    return map_fight_listing(report_or_reject(data, code)["fights"] or [])


async def _fetch_tables(http: httpx.AsyncClient, token: str, span: Mapping[str, object]) -> Json:
    """The fight's tables, keyed by their alias in TABLES_QUERY."""
    data = await graphql(http, token=token, query=TABLES_QUERY, variables=span)
    return report_or_reject(data, str(span["code"]))


async def _fetch_events(
    http: httpx.AsyncClient,
    token: str,
    span: Mapping[str, object],
    data_type: str,
    hostility: str,
) -> list[Json]:
    """Every page of one kind of event in the fight."""
    events: list[Json] = []
    start: object = span["startTime"]
    while start is not None:
        variables = {
            **span,
            "startTime": start,
            "dataType": data_type,
            "hostilityType": hostility,
            "limit": EVENTS_PAGE_LIMIT,
        }
        data = await graphql(http, token=token, query=EVENTS_QUERY, variables=variables)
        page = report_or_reject(data, str(span["code"]))["events"]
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
