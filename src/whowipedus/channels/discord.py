"""Discord channel. Needs the `discord` extra.

Serves the `/check url:<fight link>` slash command in one configured channel. The command is
registered on that channel's server only, so it is available as soon as the bot starts.
"""

import logging

import discord
from discord import app_commands

from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import HandleRequest

MESSAGE_LIMIT = 2000
GENERIC_ERROR = "Something went wrong while analyzing this fight. The bot's log has details."
EMPTY_REPLY = "The analyzer returned an empty reply."

log = logging.getLogger(__name__)


async def run(handle: HandleRequest, *, token: str, channel_id: int) -> None:
    """Connect to Discord and serve /check in the channel until cancelled."""
    client = discord.Client(
        intents=discord.Intents.default(),
        allowed_mentions=discord.AllowedMentions.none(),
    )
    tree = app_commands.CommandTree(client)

    @tree.command(name="check", description="Find what went wrong in a Warcraft Logs fight")
    @app_commands.describe(url="Link to the fight on warcraftlogs.com")
    async def check(interaction: discord.Interaction, url: str) -> None:
        if interaction.channel_id != channel_id:
            await interaction.response.send_message(
                f"Use /check in <#{channel_id}>.", ephemeral=True
            )
            return
        await interaction.response.defer(thinking=True)
        for chunk in split_message(await reply(handle, url)):
            await interaction.followup.send(chunk)

    async with client:
        await client.login(token)
        guild = await channel_guild(client, channel_id)
        tree.copy_global_to(guild=guild)
        await tree.sync(guild=guild)
        await client.connect()


async def reply(handle: HandleRequest, url: str) -> str:
    """Run the request and turn its outcome into the text to post."""
    try:
        result = await handle(AnalyzeRequest(fight_url=url))
    except RequestRejected as error:
        return str(error)
    except Exception:
        log.exception("/check failed for %s", url)
        return GENERIC_ERROR
    return result.text.strip() or EMPTY_REPLY


async def channel_guild(client: discord.Client, channel_id: int) -> discord.Guild:
    channel = await client.fetch_channel(channel_id)
    if not isinstance(channel, discord.abc.GuildChannel | discord.Thread):
        raise SystemExit("DISCORD_CHANNEL_ID must be a channel on a server, not a DM.")
    return channel.guild


def split_message(text: str, limit: int = MESSAGE_LIMIT) -> list[str]:
    """Split text into chunks of at most `limit` characters, at line breaks where possible."""
    chunks: list[str] = []
    rest = text.strip()
    while len(rest) > limit:
        cut = rest.rfind("\n", 0, limit + 1)
        if cut <= 0:
            cut = limit
        chunks.append(rest[:cut])
        rest = rest[cut:].lstrip("\n")
    return [*chunks, rest] if rest else chunks
