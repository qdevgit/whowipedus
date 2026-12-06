"""Telegram channel. Needs the `telegram` extra.

Use python-telegram-bot's Application with handler functions; don't subclass.
"""

from whowipedus.schemas.ports import HandleRequest


async def run(handle: HandleRequest, *, token: str) -> None:
    """Connect to Telegram and serve commands until cancelled."""
    raise NotImplementedError
