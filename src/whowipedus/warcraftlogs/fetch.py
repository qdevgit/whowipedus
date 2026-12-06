"""GraphQL queries for report data, and pure functions that map their JSON to schemas."""

import httpx

from whowipedus.schemas.logs import FightData, ReportRef


async def fetch_fight(ref: ReportRef, *, http: httpx.AsyncClient, token: str) -> FightData:
    """Fetch one fight (the last one if ref.fight_id is None) with its actors and deaths."""
    raise NotImplementedError
