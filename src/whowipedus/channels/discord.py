"""Discord channel. Needs the `discord` extra.

Serves three slash commands in one configured channel. They are registered on that channel's
server only, so they are available as soon as the bot starts.

- `/check url:<fight link>` analyzes one fight.
- `/watch url:<report link>` watches a report: each boss pull added to it from then on is
  analyzed and posted in the channel. Pulls already in the report are skipped. One report is
  watched at a time, so watching another one stops the first.
- `/stop` stops watching, and cancels the analysis of a watched pull if one is running.

Only one analysis runs at a time, for a /check or a watched pull. A /check sent while another
analysis runs waits its turn, in the order they came, and the channel is told right away that it
is waiting. A watched pull waits its turn without a notice.

The analyzer answers in Markdown. Before posting, the answer is checked and converted to the
Markdown Discord shows (channels/discord_markdown.py), then split to fit Discord's message limit
without breaking a code block.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from functools import partial
from typing import Any

import discord
from discord import app_commands

from whowipedus.channels.discord_markdown import escape, to_discord
from whowipedus.schemas.commands import AnalyzeRequest, WatchRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import HandleRequest, WatchReport
from whowipedus.schemas.watch import NewFight, WatchStarted

MESSAGE_LIMIT = 2000
FENCE = "```"
CLOSE_FENCE = "\n" + FENCE
GENERIC_ERROR = "Something went wrong while analyzing this fight. The bot's log has details."
WATCH_ERROR = "Something went wrong while opening this report. The bot's log has details."
EMPTY_REPLY = "The analyzer returned an empty reply."
WAIT_NOTICE = "⏳ Another analysis is running. This one will start as soon as it finishes."
NOT_WATCHING = "No report is being watched."

# Posts text in the channel.
type Post = Callable[[str], Awaitable[None]]
# Analyzes and posts each new pull of a watched report, given its code: `follow` with the
# channel's dependencies bound.
type Follow = Callable[[str, AsyncIterator[NewFight]], Coroutine[Any, Any, None]]
# The watched report's code and the task that follows it. It holds one watch at most.
type Watching = dict[str, asyncio.Task[None]]

log = logging.getLogger(__name__)


async def run(handle: HandleRequest, watch: WatchReport, *, token: str, channel_id: int) -> None:
    """Connect to Discord and serve /check, /watch and /stop in the channel until cancelled."""
    client = discord.Client(
        intents=discord.Intents.default(),
        allowed_mentions=discord.AllowedMentions.none(),
    )
    tree = app_commands.CommandTree(client)
    busy = asyncio.Lock()  # held while an analysis runs; waiters get it in the order they came
    watching: Watching = {}

    @tree.command(name="check", description="Find what went wrong in a Warcraft Logs fight")
    @app_commands.describe(url="Link to the fight on warcraftlogs.com")
    async def check(interaction: discord.Interaction, url: str) -> None:
        user = interaction.user
        log.info(
            "/check from %s (id %d) in channel %s: %r", user, user.id, interaction.channel_id, url
        )
        if await elsewhere(interaction, channel_id, "check"):
            return
        asked = time.monotonic()

        async def start() -> None:
            await interaction.response.defer(thinking=True)

        async def wait() -> None:
            await interaction.response.send_message(WAIT_NOTICE)
            log.info("Queued /check from %s behind a running analysis; told the channel", user)

        async def work() -> str:
            log.info("Running /check from %s after waiting %.0f s", user, time.monotonic() - asked)
            return await reply(handle, url)

        text = await in_turn(busy, work, start=start, wait=wait)
        chunks = message_chunks(text)
        await post(interaction, chunks)
        log.info(
            "Replied to %s in %d message(s), %d chars:\n%s", user, len(chunks), len(text), text
        )

    @tree.command(name="watch", description="Analyze each new boss pull in a Warcraft Logs report")
    @app_commands.describe(url="Link to the report on warcraftlogs.com")
    async def watch_command(interaction: discord.Interaction, url: str) -> None:
        user = interaction.user
        log.info(
            "/watch from %s (id %d) in channel %s: %r", user, user.id, interaction.channel_id, url
        )
        if await elsewhere(interaction, channel_id, "watch"):
            return
        channel = interaction.channel
        if not isinstance(channel, discord.abc.Messageable):
            raise RuntimeError(f"Channel {channel_id} doesn't take messages")
        await interaction.response.defer(thinking=True)
        post_here = partial(post_in_channel, channel)
        follow_here = partial(follow, handle=handle, busy=busy, post=post_here)
        text = await start_watch(watch, url, watching, follow_here)
        await interaction.followup.send(text)
        log.info("Replied to %s: %s", user, text)

    @tree.command(name="stop", description="Stop watching the Warcraft Logs report")
    async def stop(interaction: discord.Interaction) -> None:
        user = interaction.user
        log.info("/stop from %s (id %d) in channel %s", user, user.id, interaction.channel_id)
        if await elsewhere(interaction, channel_id, "stop"):
            return
        code = stop_watching(watching)
        text = NOT_WATCHING if code is None else f"Stopped watching report {code}."
        await interaction.response.send_message(text)
        log.info("Replied to %s: %s", user, text)

    try:
        async with client:
            await client.login(token)
            guild = await channel_guild(client, channel_id)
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


async def elsewhere(interaction: discord.Interaction, channel_id: int, command: str) -> bool:
    """Whether the command was sent outside the channel. Then say privately where it works."""
    if interaction.channel_id == channel_id:
        return False
    hint = f"Use /{command} in <#{channel_id}>."
    await interaction.response.send_message(hint, ephemeral=True)
    log.info("Told %s privately: %s", interaction.user, hint)
    return True


async def start_watch(watch: WatchReport, url: str, watching: Watching, follow: Follow) -> str:
    """Start watching the report at `url`, in a task of its own, and return what to reply.

    Once it has started, the report watched before, if any, is no longer watched.
    """
    try:
        started, fights = await watch(WatchRequest(report_url=url))
    except RequestRejected as error:
        log.info("Rejected /watch %r: %s", url, error)
        return str(error)
    except Exception:
        log.exception("/watch failed for %s", url)
        return WATCH_ERROR
    code = started.report_code
    if code in watching:
        return f"Already watching report {code}. Use /stop to stop."
    stopped = stop_watching(watching)
    task = asyncio.create_task(follow(code, fights), name=f"watch report {code}")
    watching[code] = task
    task.add_done_callback(partial(forget, watching, code))
    log.info("Watching report %s; skipped the %d boss pulls already in it", code, started.skipped)
    return watch_notice(started, stopped)


def stop_watching(watching: Watching) -> str | None:
    """Cancel the watch, if there is one, and return its report's code."""
    if not watching:
        return None
    code, task = watching.popitem()
    task.cancel()
    log.info("Stopped watching report %s", code)
    return code


def forget(watching: Watching, code: str, task: asyncio.Task[None]) -> None:
    """Run when a watch's task ends: drop it from `watching`, and log the error it ended on."""
    if watching.get(code) is task:
        del watching[code]
    if not task.cancelled() and (error := task.exception()) is not None:
        log.error("Watching report %s failed", code, exc_info=error)


async def follow(
    code: str,
    fights: AsyncIterator[NewFight],
    *,
    handle: HandleRequest,
    busy: asyncio.Lock,
    post: Post,
) -> None:
    """Analyze and post each new pull of the watched report, one at a time like a /check,
    until cancelled. When watching fails, say in the channel that it stopped."""
    try:
        async for new in fights:
            log.info(
                "New boss pull in report %s: %s, pull %d (fight %d)",
                code,
                new.fight.name,
                new.pull,
                new.fight.id,
            )
            text = await in_turn(busy, partial(reply, handle, new.url), start=quiet, wait=quiet)
            await post(f"{fight_title(new)}\n\n{text}")
    except RequestRejected as error:
        log.info("Stopped watching report %s: %s", code, error)
        notice = f"Stopped watching report {code}: {error}"
    except Exception:
        log.exception("Stopped watching report %s after an error", code)
        notice = f"Stopped watching report {code} after an error. The bot's log has details."
    else:
        notice = f"Stopped watching report {code}."
    await post(notice)


async def quiet() -> None:
    """A watched pull starts, or waits its turn, without a notice."""


def watch_notice(started: WatchStarted, stopped: str | None) -> str:
    """The reply to a /watch that started."""
    skipped = started.skipped
    already = (
        f" The {skipped} pull{'' if skipped == 1 else 's'} already in it "
        f"{'is' if skipped == 1 else 'are'} skipped."
        if skipped
        else ""
    )
    watching = (
        f"👀 Watching report {started.report_code}. Each boss pull added to it from now on is "
        f"analyzed here.{already} Use /stop to stop watching."
    )
    return watching if stopped is None else f"Stopped watching report {stopped}.\n{watching}"


def fight_title(new: NewFight) -> str:
    """The line above a watched pull's analysis: the boss, the pull, the outcome and the link.
    The angle brackets keep Discord from showing a preview of the link."""
    kill = new.fight.kill
    outcome = "" if kill is None else ", kill" if kill else ", wipe"
    name = escape(new.fight.name)
    return f"**{name}**, pull {new.pull}{outcome}: <{new.url}>"


async def in_turn(
    busy: asyncio.Lock,
    work: Callable[[], Awaitable[str]],
    *,
    start: Callable[[], Awaitable[None]],
    wait: Callable[[], Awaitable[None]],
) -> str:
    """Run `work` once no other analysis holds `busy`, in the order they came. First answer the
    command: with `start` when it can run now, or with `wait` when it has to wait."""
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


async def post_in_channel(channel: discord.abc.Messageable, text: str) -> None:
    """Post text in the channel, in as many messages as it takes."""
    chunks = message_chunks(text)
    for chunk in chunks:
        await channel.send(chunk)
    log.info("Posted in the channel in %d message(s), %d chars:\n%s", len(chunks), len(text), text)


async def reply(handle: HandleRequest, url: str) -> str:
    """Run the request and turn its outcome into the text to post."""
    try:
        result = await handle(AnalyzeRequest(fight_url=url))
    except RequestRejected as error:
        log.info("Rejected %r: %s", url, error)
        return str(error)
    except Exception:
        log.exception("Analysis failed for %s", url)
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


def message_chunks(text: str) -> list[str]:
    """The text split to fit Discord's message limit, with a warning when it doesn't fit one."""
    chunks = split_message(text)
    if len(chunks) > 1:
        log.warning(
            "The answer has %d chars, over one message (%d): posting it in %d messages",
            len(text),
            MESSAGE_LIMIT,
            len(chunks),
        )
    return chunks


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
