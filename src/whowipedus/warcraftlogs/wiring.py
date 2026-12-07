"""Step 1 of the bot, data fetching: builds the FetchFight, FetchReference and ListFights ports
from Settings.

Composition code, not an adapter: it may import config and this package's modules, and no
adapter imports it.
"""

import logging
import time
from functools import partial

import httpx

from whowipedus.config import Settings
from whowipedus.schemas.logs import FightData, FightListing, ReportRef
from whowipedus.schemas.ports import FetchFight, FetchReference, ListFights
from whowipedus.warcraftlogs.client import fetch_token
from whowipedus.warcraftlogs.fetch import fetch_fight, list_fights

HTTP_TIMEOUT_SECONDS = 30

log = logging.getLogger(__name__)


def http_client() -> httpx.AsyncClient:
    """The HTTP client for Warcraft Logs. Open it with `async with`."""
    return httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS)


async def wcl_token(http: httpx.AsyncClient, settings: Settings) -> str:
    """A new Warcraft Logs access token, for fight_fetcher and fight_lister."""
    return await fetch_token(
        http, client_id=settings.wcl_client_id, client_secret=settings.wcl_client_secret
    )


def fight_fetcher(http: httpx.AsyncClient, token: str) -> FetchFight:
    """A FetchFight bound to `http` and `token`. Use it while `http` is open."""
    return logged_fetch(partial(fetch_fight, http=http, token=token))


def reference_fetcher(http: httpx.AsyncClient, token: str) -> FetchReference:
    """A FetchReference bound to `http` and `token`. Use it while `http` is open."""
    return kept_kills(partial(fetch_fight, http=http, token=token))


def kept_kills(fetch: FetchFight) -> FetchReference:
    """Wrap a FetchFight for reference kills: each kill is fetched once and kept while the bot
    runs, since it doesn't change. A kill that can't be fetched is logged and left out, and
    fetched again the next time it is asked for."""
    kept: dict[ReportRef, FightData] = {}

    async def fetch_kill(ref: ReportRef) -> FightData | None:
        if ref in kept:
            return kept[ref]
        try:
            data = await fetch(ref)
        except Exception as error:
            log.warning(
                "Could not fetch reference kill %s fight %s: %r", ref.code, ref.fight_id, error
            )
            return None
        log.info("Fetched reference kill %s fight %s (%s)", ref.code, ref.fight_id, data.fight.name)
        kept[ref] = data
        return data

    return fetch_kill


def fight_lister(http: httpx.AsyncClient, token: str) -> ListFights:
    """A ListFights bound to `http` and `token`. Use it while `http` is open."""
    return logged_lister(partial(list_fights, http=http, token=token))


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
            "no outcome" if fight.kill is None else "kill" if fight.kill else "wipe",
            time.monotonic() - started,
            len(data.players),
            len(data.deaths) + len(data.later_deaths),
        )
        return data

    return fetch_and_log


def logged_lister(lister: ListFights) -> ListFights:
    """Wrap a ListFights so each listing is logged: at DEBUG, since a watch lists every 30 s,
    and a failure as a warning, since the watch tries again rather than raise it at once."""

    async def list_and_log(code: str) -> tuple[FightListing, ...]:
        try:
            fights = await lister(code)
        except Exception as error:
            log.warning("Could not list the boss pulls of report %s: %r", code, error)
            raise
        log.debug("Report %s lists %d boss pulls", code, len(fights))
        return fights

    return list_and_log
