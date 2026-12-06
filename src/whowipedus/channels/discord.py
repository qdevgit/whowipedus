"""Discord channel. Needs the `discord` extra.

Serves the `/check url:<fight link>` slash command in one configured channel. The command is
registered on that channel's server only, so it is available as soon as the bot starts.

Only one /check runs at a time. One sent while another runs waits its turn, in the order they
came, and the channel is told right away that it is waiting.

The analyzer answers in Markdown. Before posting, the answer is checked and converted to the
Markdown Discord shows (channels/discord_markdown.py), then split to fit Discord's message limit
without breaking a code block.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

import discord
from discord import app_commands

from whowipedus.channels.discord_markdown import to_discord
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import HandleRequest

MESSAGE_LIMIT = 2000
FENCE = "```"
CLOSE_FENCE = "\n" + FENCE
GENERIC_ERROR = "Something went wrong while analyzing this fight. The bot's log has details."
EMPTY_REPLY = "The analyzer returned an empty reply."
WAIT_NOTICE = "⏳ Another /check is running. This one will start as soon as it finishes."

log = logging.getLogger(__name__)


async def run(handle: HandleRequest, *, token: str, channel_id: int) -> None:
    """Connect to Discord and serve /check in the channel until cancelled."""
    client = discord.Client(
        intents=discord.Intents.default(),
        allowed_mentions=discord.AllowedMentions.none(),
    )
    tree = app_commands.CommandTree(client)
    busy = asyncio.Lock()  # held while a /check runs; waiters get it in the order they came

    @tree.command(name="check", description="Find what went wrong in a Warcraft Logs fight")
    @app_commands.describe(url="Link to the fight on warcraftlogs.com")
    async def check(interaction: discord.Interaction, url: str) -> None:
        user = interaction.user
        log.info(
            "/check from %s (id %d) in channel %s: %r", user, user.id, interaction.channel_id, url
        )
        if interaction.channel_id != channel_id:
            hint = f"Use /check in <#{channel_id}>."
            await interaction.response.send_message(hint, ephemeral=True)
            log.info("Told %s privately: %s", user, hint)
            return
        asked = time.monotonic()

        async def start() -> None:
            await interaction.response.defer(thinking=True)

        async def wait() -> None:
            await interaction.response.send_message(WAIT_NOTICE)
            log.info("Queued /check from %s behind a running one; told the channel", user)

        async def work() -> str:
            log.info("Running /check from %s after waiting %.0f s", user, time.monotonic() - asked)
            return await reply(handle, url)

        text = await in_turn(busy, work, start=start, wait=wait)
        chunks = split_message(text)
        if len(chunks) > 1:
            log.warning(
                "The answer has %d chars, over one message (%d): posting it in %d messages",
                len(text),
                MESSAGE_LIMIT,
                len(chunks),
            )
        await post(interaction, chunks)
        log.info(
            "Replied to %s in %d message(s), %d chars:\n%s", user, len(chunks), len(text), text
        )

    async with client:
        await client.login(token)
        guild = await channel_guild(client, channel_id)
        tree.copy_global_to(guild=guild)
        synced = await tree.sync(guild=guild)
        log.info(
            "Logged in to Discord as %s; registered %s on server %s (id %d); /check works in "
            "channel %d",
            client.user,
            ", ".join(f"/{command.name}" for command in synced),
            guild.name,
            guild.id,
            channel_id,
        )
        await client.connect()


async def in_turn(
    busy: asyncio.Lock,
    work: Callable[[], Awaitable[str]],
    *,
    start: Callable[[], Awaitable[None]],
    wait: Callable[[], Awaitable[None]],
) -> str:
    """Run `work` once no other command holds `busy`, in the order commands came. First answer
    the command: with `start` when it can run now, or with `wait` when it has to wait."""
    await (wait() if busy.locked() else start())
    async with busy:
        return await work()


async def post(interaction: discord.Interaction, chunks: list[str]) -> None:
    """Post the chunks as follow-ups to the command. Discord refuses follow-ups 15 minutes after
    the command, which a long wait in the queue can pass, so then post in the channel instead."""
    for chunk in chunks:
        try:
            await interaction.followup.send(chunk)
        except discord.HTTPException as error:
            channel = interaction.channel
            if not isinstance(channel, discord.abc.Messageable):
                raise
            log.warning("Follow-up refused (%s); posting in the channel instead", error)
            await channel.send(chunk)


async def reply(handle: HandleRequest, url: str) -> str:
    """Run the request and turn its outcome into the text to post."""
    try:
        result = await handle(AnalyzeRequest(fight_url=url))
    except RequestRejected as error:
        log.info("Rejected %r: %s", url, error)
        return str(error)
    except Exception:
        log.exception("/check failed for %s", url)
        return GENERIC_ERROR
    return discord_text(result.text) or EMPTY_REPLY


def discord_text(markdown: str) -> str:
    """The answer in the Markdown Discord shows, or as it is if that conversion fails."""
    try:
        text, notes = to_discord(markdown)
    except Exception:
        log.exception("Could not convert the answer to Discord's Markdown; posting it as it is")
        return markdown.strip()
    log.info("Markdown check: %s", "; ".join(notes) or "nothing to convert")
    return text


async def channel_guild(client: discord.Client, channel_id: int) -> discord.Guild:
    channel = await client.fetch_channel(channel_id)
    if not isinstance(channel, discord.abc.GuildChannel | discord.Thread):
        raise SystemExit("DISCORD_CHANNEL_ID must be a channel on a server, not a DM.")
    return channel.guild


def split_message(text: str, limit: int = MESSAGE_LIMIT) -> list[str]:
    """Split text into chunks of at most `limit` characters, at line breaks where possible.

    A code block cut in two is closed at the end of one chunk and reopened in the next, so both
    halves still show as code.
    """
    chunks: list[str] = []
    rest = text.strip()
    while len(rest) > limit:
        cut = cut_point(rest, limit)
        if open_fence(rest[:cut]) is not None:
            cut = cut_point(rest, limit - len(CLOSE_FENCE))
        fence = open_fence(rest[:cut])
        chunk, rest = rest[:cut], rest[cut:].lstrip("\n")
        if fence is not None:
            chunk, rest = chunk + CLOSE_FENCE, f"{fence}\n{rest}"
        chunks.append(chunk)
    return [*chunks, rest] if rest else chunks


def cut_point(text: str, limit: int) -> int:
    """Where to cut: the last line break within `limit`, or `limit` if there is none."""
    cut = text.rfind("\n", 0, limit + 1)
    return cut if cut > 0 else limit


def open_fence(text: str) -> str | None:
    """The opening line of a code block that `text` leaves open, if any."""
    opening: str | None = None
    for line in text.split("\n"):
        if line.startswith(FENCE):
            opening = None if opening else line
    return opening
