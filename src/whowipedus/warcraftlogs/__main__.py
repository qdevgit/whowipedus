"""wcl-fetch: the fetcher's standalone entry point and composition root (may import config)."""

import argparse
import asyncio
import json
from collections.abc import Sequence
from dataclasses import asdict

import httpx

from whowipedus.config import Settings, load_settings
from whowipedus.logging_config import configure_logging
from whowipedus.schemas.logs import FightData, ReportRef
from whowipedus.warcraftlogs.client import fetch_token
from whowipedus.warcraftlogs.fetch import fetch_fight


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="wcl-fetch",
        description="Fetch one fight and print it as JSON, exactly as the analyzers would get it.",
    )
    parser.add_argument("report", help="report code, as in warcraftlogs.com/reports/<code>")
    parser.add_argument("--fight", type=int, help="fight id (default: the last fight)")
    return parser.parse_args(argv)


async def fetch(ref: ReportRef, settings: Settings) -> FightData:
    async with httpx.AsyncClient(timeout=30) as http:
        token = await fetch_token(
            http, client_id=settings.wcl_client_id, client_secret=settings.wcl_client_secret
        )
        return await fetch_fight(ref, http=http, token=token)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    settings = load_settings()
    configure_logging(settings.log_file, settings.log_level)
    data = asyncio.run(fetch(ReportRef(args.report, args.fight), settings))
    print(json.dumps(asdict(data), indent=2))


if __name__ == "__main__":
    main()
