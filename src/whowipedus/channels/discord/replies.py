"""Run an analysis request, turn its outcome into Discord's Markdown, and post it."""

import logging

import discord

from whowipedus.channels.discord.markdown import to_discord
from whowipedus.channels.discord.split import MESSAGE_LIMIT, split_message
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import HandleRequest

# Everything the bot posts is in Russian, like the analysis; logs stay in English.
GENERIC_ERROR = "Не получилось разобрать бой. Подробности в логе бота."
EMPTY_REPLY = "Анализатор вернул пустой ответ."

log = logging.getLogger(__name__)


async def reply(handle: HandleRequest, request: AnalyzeRequest) -> str:
    """Run the request and turn its outcome into the text to post."""
    try:
        result = await handle(request)
    except RequestRejected as error:
        log.info("Rejected %r: %s", request.fight_url, error)
        return str(error)
    except Exception:
        log.exception("Analysis failed for %s", request.fight_url)
        return GENERIC_ERROR
    return _discord_text(result.text) or EMPTY_REPLY


def _discord_text(markdown: str) -> str:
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
