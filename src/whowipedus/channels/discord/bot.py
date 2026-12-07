"""The Discord bot: connects, registers /check, /watch, /stop and /stats, and serves them."""

import logging
import time
from collections import deque
from functools import partial

import discord
from discord import app_commands

from whowipedus.channels.discord.replies import (
    Reply,
    analysis_title,
    message_chunks,
    post,
    post_in_channel,
    reply,
)
from whowipedus.channels.discord.turns import Turns, in_turn
from whowipedus.channels.discord.watching import (
    NOT_WATCHING,
    Histories,
    Watching,
    follow,
    start_watch,
    stats_text,
    stop_watching,
    stopped,
)
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.ports import HandleRequest, PullStats, WatchReport

# Discord allows up to 6000 characters in an option; a question needs a sentence or two.
QUESTION_LIMIT = 300
WAIT_NOTICE = "⏳ Сейчас идёт другой разбор. Этот начнётся, как только он закончится."

log = logging.getLogger(__name__)


async def run(
    handle: HandleRequest, watch: WatchReport, stats: PullStats, *, token: str, channel_id: int
) -> None:
    """Connect to Discord and serve /check, /watch, /stop and /stats in the channel until
    cancelled."""
    client = discord.Client(
        intents=discord.Intents.default(),
        allowed_mentions=discord.AllowedMentions.none(),
    )
    tree = app_commands.CommandTree(client)
    turns: Turns = deque()
    watching: Watching = {}
    histories: Histories = {}

    @tree.command(name="check", description="Разобрать, что пошло не так в бою на Warcraft Logs")
    @app_commands.describe(
        url="Ссылка на бой на warcraftlogs.com",
        question="Вопрос про бой, по-русски или по-английски (по умолчанию: что пошло не так)",
    )
    async def check(
        interaction: discord.Interaction,
        url: str,
        question: app_commands.Range[str, 1, QUESTION_LIMIT] | None = None,
    ) -> None:
        user = interaction.user
        log.info(
            "/check from %s (id %d) in channel %s: %r (question: %r)",
            user,
            user.id,
            interaction.channel_id,
            url,
            question,
        )
        if await _elsewhere(interaction, channel_id, "check"):
            return
        asked = time.monotonic()

        async def start() -> None:
            await interaction.response.defer(thinking=True)

        async def wait() -> None:
            await interaction.response.send_message(WAIT_NOTICE)
            log.info("Queued /check from %s behind a running analysis; told the channel", user)

        async def work() -> Reply:
            log.info("Running /check from %s after waiting %.0f s", user, time.monotonic() - asked)
            return await reply(handle, AnalyzeRequest(fight_url=url, question=question))

        text, analysis = await in_turn(turns, work, start=start, wait=wait)
        if analysis is not None:
            text = f"{analysis_title(analysis)}\n\n{text}"
        chunks = message_chunks(text)
        await post(interaction, chunks)
        log.info(
            "Replied to %s in %d message(s), %d chars:\n%s", user, len(chunks), len(text), text
        )

    @tree.command(
        name="watch", description="Разбирать каждый новый пулл босса в отчёте Warcraft Logs"
    )
    @app_commands.describe(url="Ссылка на отчёт на warcraftlogs.com")
    async def watch_command(interaction: discord.Interaction, url: str) -> None:
        user = interaction.user
        log.info(
            "/watch from %s (id %d) in channel %s: %r", user, user.id, interaction.channel_id, url
        )
        if await _elsewhere(interaction, channel_id, "watch"):
            return
        channel = interaction.channel
        if not isinstance(channel, discord.abc.Messageable):
            raise RuntimeError(f"Channel {channel_id} doesn't take messages")
        await interaction.response.defer(thinking=True)
        post_here = partial(post_in_channel, channel)
        follow_here = partial(
            follow, handle=handle, turns=turns, post=post_here, histories=histories
        )
        text = await start_watch(watch, url, watching, follow_here)
        await interaction.followup.send(text)
        log.info("Replied to %s: %s", user, text)

    @tree.command(name="stop", description="Перестать отслеживать отчёт Warcraft Logs")
    async def stop(interaction: discord.Interaction) -> None:
        user = interaction.user
        log.info("/stop from %s (id %d) in channel %s", user, user.id, interaction.channel_id)
        if await _elsewhere(interaction, channel_id, "stop"):
            return
        code = stop_watching(watching)
        text = NOT_WATCHING if code is None else f"{stopped(code)}."
        await interaction.response.send_message(text)
        log.info("Replied to %s: %s", user, text)

    @tree.command(
        name="stats", description="Статистика по разобранным пуллам отслеживаемого отчёта"
    )
    async def stats_command(interaction: discord.Interaction) -> None:
        user = interaction.user
        log.info("/stats from %s (id %d) in channel %s", user, user.id, interaction.channel_id)
        if await _elsewhere(interaction, channel_id, "stats"):
            return
        await interaction.response.defer(thinking=True)
        text = stats_text(stats, histories)
        chunks = message_chunks(text)
        await post(interaction, chunks)
        log.info("Replied to %s in %d message(s):\n%s", user, len(chunks), text)

    try:
        async with client:
            await client.login(token)
            guild = await _channel_guild(client, channel_id)
            tree.copy_global_to(guild=guild)
            synced = await tree.sync(guild=guild)
            log.info(
                "Logged in to Discord as %s; registered %s on server %s (id %d); they work in "
                "channel %d",
                client.user,
                ", ".join(f"/{command.name}" for command in synced),
                guild.name,
                guild.id,
                channel_id,
            )
            await client.connect()
    finally:
        stop_watching(watching)


async def _elsewhere(interaction: discord.Interaction, channel_id: int, command: str) -> bool:
    """Whether the command was sent outside the channel. Then say privately where it works."""
    if interaction.channel_id == channel_id:
        return False
    hint = f"/{command} работает в канале <#{channel_id}>."
    await interaction.response.send_message(hint, ephemeral=True)
    log.info("Told %s privately: %s", interaction.user, hint)
    return True


async def _channel_guild(client: discord.Client, channel_id: int) -> discord.Guild:
    channel = await client.fetch_channel(channel_id)
    if not isinstance(channel, discord.abc.GuildChannel | discord.Thread):
        raise SystemExit("DISCORD_CHANNEL_ID must be a channel on a server, not a DM.")
    return channel.guild
