"""Discord channel. Needs the `discord` extra.

Use discord.py's Client and app_commands.CommandTree with decorated functions; don't subclass.
Split replies to fit Discord's message length limit.
"""

from whowipedus.schemas.ports import HandleRequest


async def run(handle: HandleRequest, *, token: str) -> None:
    """Connect to Discord and serve commands until cancelled."""
    raise NotImplementedError
