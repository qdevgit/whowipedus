"""Run an analysis request, turn its outcome into Discord's Markdown, and post it under a line
with the fight's links."""

import logging

import discord

from whowipedus.channels.discord.markdown import escape, to_discord
from whowipedus.channels.discord.split import MESSAGE_LIMIT, split_message
from whowipedus.schemas.analysis import FightAnalysis
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import HandleRequest

# Everything the bot posts is in Russian, like the analysis; logs stay in English.
GENERIC_ERROR = "Не получилось разобрать бой. Подробности в логе бота."
EMPTY_REPLY = "Анализатор вернул пустой ответ."

# What `reply` posts, and the analysis when there is one.
type Reply = tuple[str, FightAnalysis | None]

log = logging.getLogger(__name__)


async def reply(handle: HandleRequest, request: AnalyzeRequest) -> Reply:
    """Run the request and turn its outcome into the text to post, and the analysis if any."""
    try:
        analysis = await handle(request)
    except RequestRejected as error:
        log.info("Rejected %r: %s", request.fight_url, error)
        return str(error), None
    except Exception:
        log.exception("Analysis failed for %s", request.fight_url)
        return GENERIC_ERROR, None
    return discord_text(analysis.result.text) or EMPTY_REPLY, analysis


def analysis_title(analysis: FightAnalysis) -> str:
    """The line above an analysis: the boss, the difficulty, the pull if known, the outcome, and
    links to the fight and its deaths, to check the answer by hand."""
    pull = analysis.pull
    fight = title(pull.boss, pull.difficulty, pull.pull, pull.kill, pull.fight_left, analysis.url)
    return f"{fight} · смерти: <{analysis.deaths_url}>"


def title(
    boss: str,
    difficulty: str | None,
    pull: int | None,
    kill: bool | None,
    left: float | None,
    url: str,
) -> str:
    """The boss, the difficulty, the pull, the outcome and the link, each when known. The angle
    brackets keep Discord from showing a preview of the link."""
    name = f"**{escape(boss)}**" + ("" if difficulty is None else f" ({difficulty})")
    parts = [name]
    if pull is not None:
        parts.append(f"пулл {pull}")
    if kill:
        parts.append("кил")
    elif kill is False:
        parts.append("вайп" if left is None else f"вайп на {left:.1f}%")
    return f"{', '.join(parts)}: <{url}>"


def discord_text(markdown: str) -> str:
    """The answer in the Markdown Discord shows, or as it is if that conversion fails."""
    try:
        text, notes = to_discord(markdown)
    except Exception:
        log.exception("Could not convert the answer to Discord's Markdown; posting it as it is")
        return markdown.strip()
    log.info("Markdown check: %s", "; ".join(notes) or "nothing to convert")
    return text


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
