"""wcl-fetch: the fetcher's standalone entry point. It reuses the bot's step 1 (wiring)."""

import argparse
import asyncio
import json
from collections.abc import Sequence
from dataclasses import asdict

from whowipedus.config import Settings, load_settings
from whowipedus.logging_config import configure_logging
from whowipedus.schemas.logs import FightData, ReportRef
from whowipedus.warcraftlogs.wiring import fight_fetcher, http_client, wcl_token


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="wcl-fetch",
        description="Fetch one fight and print it as JSON, exactly as the analyzers would get it.",
    )
    parser.add_argument("report", help="report code, as in warcraftlogs.com/reports/<code>")
    parser.add_argument("--fight", type=int, help="fight id (default: the last fight)")
    return parser.parse_args(argv)


async def _fetch(ref: ReportRef, settings: Settings) -> FightData:
    async with http_client() as http:
        fetch_fight = fight_fetcher(http, await wcl_token(http, settings))
        return await fetch_fight(ref)


def main(argv: Sequence[str] | None = None) -> None:
    args = _parse_args(argv)
    settings = load_settings()
    configure_logging(settings.log_file, settings.log_level)
    data = asyncio.run(_fetch(ReportRef(args.report, args.fight), settings))
    print(json.dumps(asdict(data), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
