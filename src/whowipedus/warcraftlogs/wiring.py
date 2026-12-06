"""Step 1 of the bot, data fetching: builds the FetchFight port from Settings.

Composition code, not an adapter: it may import config and this package's modules, and no
adapter imports it.
"""

import logging
import time
from functools import partial

import httpx

from whowipedus.config import Settings
from whowipedus.schemas.logs import FightData, ReportRef
from whowipedus.schemas.ports import FetchFight
from whowipedus.warcraftlogs.client import fetch_token
from whowipedus.warcraftlogs.fetch import fetch_fight

HTTP_TIMEOUT_SECONDS = 30

log = logging.getLogger(__name__)


def http_client() -> httpx.AsyncClient:
    """The HTTP client for Warcraft Logs. Open it with `async with`."""
    return httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS)


async def fight_fetcher(http: httpx.AsyncClient, settings: Settings) -> FetchFight:
    """A FetchFight bound to `http` and a new Warcraft Logs token. Use it while `http` is open."""
    token = await fetch_token(
        http, client_id=settings.wcl_client_id, client_secret=settings.wcl_client_secret
    )
    return logged_fetch(partial(fetch_fight, http=http, token=token))


def logged_fetch(fetch: FetchFight) -> FetchFight:
    """Wrap a FetchFight so every fetched fight is summarized in the log."""

    async def fetch_and_log(ref: ReportRef) -> FightData:
        started = time.monotonic()
        data = await fetch(ref)
        fight = data.fight
        log.info(
            "Fetched report %s fight %d (%s, %s) in %.1f s: %d players, %d deaths",
            data.report_code,
            fight.id,
            fight.name,
            "kill" if fight.kill else "wipe",
            time.monotonic() - started,
            len(data.players),
            len(data.deaths),
        )
        return data

    return fetch_and_log
