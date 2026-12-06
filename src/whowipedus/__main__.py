"""Bot entry point and composition root: the only module that imports every layer.

It reads settings, binds each adapter's dependencies with functools.partial so the adapter fits
its port, and runs every configured channel. Adapters for optional extras are imported only
when configured, so you install only the extras you use.
"""

import asyncio
from functools import partial

import httpx

from whowipedus.config import Settings, load_settings
from whowipedus.constants import DEFAULT_ANALYZER
from whowipedus.core.pipeline import run_analysis
from whowipedus.logging_config import configure_logging
from whowipedus.schemas.analysis import AnalyzerName
from whowipedus.schemas.ports import Analyze, HandleRequest
from whowipedus.warcraftlogs.client import fetch_token
from whowipedus.warcraftlogs.fetch import fetch_fight


def build_analyzers(settings: Settings) -> dict[AnalyzerName, Analyze]:
    """claude_terminal, the default analyzer, is always on; the others need their API key."""
    from whowipedus.analyzers import claude_terminal

    executable = claude_terminal.find_executable()
    if executable is None:
        raise SystemExit(
            "The claude_terminal analyzer needs Claude Code: install it, then run `claude` "
            "once to log in."
        )
    analyzers: dict[AnalyzerName, Analyze] = {
        AnalyzerName.CLAUDE_TERMINAL: partial(claude_terminal.analyze, executable=executable)
    }
    if settings.anthropic_api_key:
        from whowipedus.analyzers import claude

        analyzers[AnalyzerName.CLAUDE] = partial(claude.analyze, api_key=settings.anthropic_api_key)
    if settings.gemini_api_key:
        from whowipedus.analyzers import gemini

        analyzers[AnalyzerName.GEMINI] = partial(gemini.analyze, api_key=settings.gemini_api_key)
    if settings.openai_api_key:
        from whowipedus.analyzers import openai

        analyzers[AnalyzerName.OPENAI] = partial(openai.analyze, api_key=settings.openai_api_key)
    return analyzers


async def serve(settings: Settings, analyzers: dict[AnalyzerName, Analyze]) -> None:
    async with httpx.AsyncClient(timeout=30) as http:
        token = await fetch_token(
            http, client_id=settings.wcl_client_id, client_secret=settings.wcl_client_secret
        )
        handle: HandleRequest = partial(
            run_analysis,
            fetch_fight=partial(fetch_fight, http=http, token=token),
            analyzers=analyzers,
        )
        async with asyncio.TaskGroup() as tasks:
            if settings.discord:
                from whowipedus.channels import discord

                tasks.create_task(
                    discord.run(
                        handle,
                        token=settings.discord.token,
                        channel_id=settings.discord.channel_id,
                    )
                )
            if settings.telegram_token:
                from whowipedus.channels import telegram

                tasks.create_task(telegram.run(handle, token=settings.telegram_token))


def main() -> None:
    settings = load_settings()
    configure_logging(settings.log_file, settings.log_level)
    if not (settings.discord or settings.telegram_token):
        raise SystemExit(
            "No channel configured: set DISCORD_TOKEN and DISCORD_CHANNEL_ID, or TELEGRAM_TOKEN."
        )
    analyzers = build_analyzers(settings)
    if DEFAULT_ANALYZER not in analyzers:
        raise SystemExit(
            f"The default analyzer '{DEFAULT_ANALYZER}' is not configured: see .env.example."
        )
    asyncio.run(serve(settings, analyzers))


if __name__ == "__main__":
    main()
