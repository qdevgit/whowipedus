"""Bot entry point: the `bot` and `check` commands.

A request is wired in three steps, each in its own package's wiring module so it can run
without the next:

1. data fetching: `warcraftlogs.wiring.fight_fetcher` and `fight_lister` give the FetchFight
   and ListFights ports, bound to an HTTP client and a Warcraft Logs token;
2. analysis: `analyzers.wiring.build_analyzers` gives the configured Analyze ports, and
   `_analysis_handler` binds them and FetchFight into core's use case, the HandleRequest port.
   `_report_watcher` binds ListFights into core's other use case, the WatchReport port;
3. channel communication: `channels.wiring.run_channels` serves both, and core's pull
   statistics (the PullStats port), on every configured channel.

`whowipedus` (or `whowipedus bot`) runs all three. `whowipedus check <link>` runs steps 1 and 2
for one fight and prints the analysis, with no chat channel involved. `whowipedus prompt <link>`
runs step 1 and prints the prompt an analyzer would get, without calling one.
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
from whowipedus.core.pipeline import fight_prompt, run_analysis
from whowipedus.core.pulls import pull_stats
from whowipedus.core.watch import watch_report
from whowipedus.logging_config import configure_logging
from whowipedus.schemas.analysis import AnalyzerName, FightAnalysis, Prompt
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import (
    Analyze,
    FetchFight,
    FetchReference,
    HandleRequest,
    ListFights,
    WatchReport,
)
from whowipedus.warcraftlogs.wiring import (
    fight_fetcher,
    fight_lister,
    http_client,
    reference_fetcher,
    wcl_token,
)

log = logging.getLogger(__name__)


def _analysis_handler(
    fetch: FetchFight, fetch_reference: FetchReference, analyzers: dict[AnalyzerName, Analyze]
) -> HandleRequest:
    """The HandleRequest port: core's use case with fetching and the analyzers bound."""
    return partial(
        run_analysis, fetch_fight=fetch, fetch_reference=fetch_reference, analyzers=analyzers
    )


def _report_watcher(list_fights: ListFights) -> WatchReport:
    """The WatchReport port: core's watch use case with the fight listing bound."""
    return partial(watch_report, list_fights=list_fights)


async def _serve(settings: Settings, analyzers: dict[AnalyzerName, Analyze]) -> None:
    """The bot: steps 1, 2 and 3, until cancelled."""
    async with http_client() as http:
        token = await wcl_token(http, settings)
        await run_channels(
            settings,
            _analysis_handler(
                fight_fetcher(http, token), reference_fetcher(http, token), analyzers
            ),
            _report_watcher(fight_lister(http, token)),
            pull_stats,
        )


async def _check(
    settings: Settings, analyzers: dict[AnalyzerName, Analyze], request: AnalyzeRequest
) -> FightAnalysis:
    """One analysis without any chat channel: steps 1 and 2."""
    log.info("check from the terminal: %r (question: %r)", request.fight_url, request.question)
    async with http_client() as http:
        token = await wcl_token(http, settings)
        handle = _analysis_handler(
            fight_fetcher(http, token), reference_fetcher(http, token), analyzers
        )
        return await handle(request)


async def _prompt(settings: Settings, request: AnalyzeRequest) -> Prompt:
    """The prompt an analyzer would get about one fight: step 1, and no analyzer."""
    async with http_client() as http:
        token = await wcl_token(http, settings)
        _, prompt = await fight_prompt(
            request,
            fetch_fight=fight_fetcher(http, token),
            fetch_reference=reference_fetcher(http, token),
        )
        return prompt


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
    prompt_parser = commands.add_parser(
        "prompt", help="print the prompt an analyzer would get about one fight, without one"
    )
    prompt_parser.add_argument("url", help="link to a fight on warcraftlogs.com")
    prompt_parser.add_argument("--question", help="what to ask about the fight")
    return parser.parse_args(argv)


def check_channels(settings: Settings) -> None:
    """Exit unless the bot has a chat channel to serve and can serve every one configured.

    The Telegram channel is a stub: started with Discord, it would stop Discord too.
    """
    if settings.telegram_token:
        raise SystemExit("The Telegram channel isn't implemented yet: unset TELEGRAM_TOKEN.")
    if not settings.discord:
        raise SystemExit("No channel configured: set DISCORD_TOKEN and DISCORD_CHANNEL_ID.")


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    settings = load_settings()
    configure_logging(settings.log_file, settings.log_level)
    if args.command == "prompt":
        _print_prompt(settings, AnalyzeRequest(fight_url=args.url, question=args.question))
        return
    if args.command != "check":
        check_channels(settings)
    analyzers = build_analyzers(settings)
    if DEFAULT_ANALYZER not in analyzers:
        raise SystemExit(
            f"The default analyzer '{DEFAULT_ANALYZER}' is not configured: see .env.example."
        )
    if args.command == "check":
        request = AnalyzeRequest(fight_url=args.url, question=args.question)
        try:
            analysis = asyncio.run(_check(settings, analyzers, request))
        except RequestRejected as error:
            raise SystemExit(str(error)) from None
        print(f"{analysis.url}\n\n{analysis.result.text}")
    else:
        asyncio.run(_serve(settings, analyzers))


def _print_prompt(settings: Settings, request: AnalyzeRequest) -> None:
    try:
        prompt = asyncio.run(_prompt(settings, request))
    except RequestRejected as error:
        raise SystemExit(str(error)) from None
    print(f"--- system ({len(prompt.system)} chars) ---\n{prompt.system}\n")
    print(f"--- user ({len(prompt.user)} chars) ---\n{prompt.user}")


if __name__ == "__main__":
    main()
