"""Step 3 of the bot, channel communication: serves HandleRequest on every configured channel.

Composition code, not an adapter: it may import config and this package's channels, and no
channel imports it. Each channel needs an optional extra, so it is imported only when configured.
"""

import asyncio

from whowipedus.config import Settings
from whowipedus.schemas.ports import HandleRequest


async def run_channels(settings: Settings, handle: HandleRequest) -> None:
    """Serve `handle` on every configured chat channel until cancelled."""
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
