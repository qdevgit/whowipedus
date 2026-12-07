"""Bot entry point: the `bot` and `check` commands.

A request is wired in three steps, each in its own package's wiring module so it can run
without the next:

1. data fetching: `warcraftlogs.wiring.fight_fetcher` and `fight_lister` give the FetchFight
   and ListFights ports, bound to an HTTP client and a Warcraft Logs token;
2. analysis: `analyzers.wiring.build_analyzers` gives the configured Analyze ports, and
   `analysis_handler` binds them and FetchFight into core's use case, the HandleRequest port.
   `report_watcher` binds ListFights into core's other use case, the WatchReport port;
3. channel communication: `channels.wiring.run_channels` serves both on every configured
   channel.

`whowipedus` (or `whowipedus bot`) runs all three. `whowipedus check <link>` runs steps 1 and 2
for one fight and prints the analysis, with no chat channel involved.
"""

import argparse
import asyncio
import logging
from collections.abc import Sequence
from functools import partial

from whowipedus.analyzers.wiring import build_analyzers
from whowipedus.channels.wiring import run_channels
from whowipedus.config import Settings, load_settings
from whowipedus.constants import DEFAULT_ANALYZER
from whowipedus.core.pipeline import run_analysis
from whowipedus.core.watch import watch_report
from whowipedus.logging_config import configure_logging
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import Analyze, FetchFight, HandleRequest, ListFights, WatchReport
from whowipedus.warcraftlogs.wiring import fight_fetcher, fight_lister, http_client, wcl_token

log = logging.getLogger(__name__)


def analysis_handler(fetch: FetchFight, analyzers: dict[AnalyzerName, Analyze]) -> HandleRequest:
    """The HandleRequest port: core's use case with fetching and the analyzers bound."""
    return partial(run_analysis, fetch_fight=fetch, analyzers=analyzers)


def report_watcher(list_fights: ListFights) -> WatchReport:
    """The WatchReport port: core's watch use case with the fight listing bound."""
    return partial(watch_report, list_fights=list_fights)


async def serve(settings: Settings, analyzers: dict[AnalyzerName, Analyze]) -> None:
    """The bot: steps 1, 2 and 3, until cancelled."""
    async with http_client() as http:
        token = await wcl_token(http, settings)
        await run_channels(
            settings,
            analysis_handler(fight_fetcher(http, token), analyzers),
            report_watcher(fight_lister(http, token)),
        )


async def check(
    settings: Settings, analyzers: dict[AnalyzerName, Analyze], request: AnalyzeRequest
) -> AnalysisResult:
    """One analysis without any chat channel: steps 1 and 2."""
    log.info("check from the terminal: %r (question: %r)", request.fight_url, request.question)
    async with http_client() as http:
        fetch = fight_fetcher(http, await wcl_token(http, settings))
        return await analysis_handler(fetch, analyzers)(request)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="whowipedus", description="Find what went wrong in a Warcraft Logs fight."
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("bot", help="run the chat bot (the default)")
    check_parser = commands.add_parser(
        "check", help="analyze one fight and print the result, without any chat channel"
    )
    check_parser.add_argument("url", help="link to a fight on warcraftlogs.com")
    check_parser.add_argument(
        "--question", help="what to ask about the fight (default: what went wrong)"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    settings = load_settings()
    configure_logging(settings.log_file, settings.log_level)
    if args.command != "check" and not (settings.discord or settings.telegram_token):
        raise SystemExit(
            "No channel configured: set DISCORD_TOKEN and DISCORD_CHANNEL_ID, or TELEGRAM_TOKEN."
        )
    analyzers = build_analyzers(settings)
    if DEFAULT_ANALYZER not in analyzers:
        raise SystemExit(
            f"The default analyzer '{DEFAULT_ANALYZER}' is not configured: see .env.example."
        )
    if args.command == "check":
        request = AnalyzeRequest(fight_url=args.url, question=args.question)
        try:
            result = asyncio.run(check(settings, analyzers, request))
        except RequestRejected as error:
            raise SystemExit(str(error)) from None
        print(result.text)
    else:
        asyncio.run(serve(settings, analyzers))


if __name__ == "__main__":
    main()
