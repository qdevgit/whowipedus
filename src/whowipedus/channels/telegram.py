"""Telegram channel. Needs the `telegram` extra.

Use python-telegram-bot's Application with handler functions; don't subclass.
"""

from whowipedus.schemas.ports import HandleRequest, PullStats, WatchReport


async def run(handle: HandleRequest, watch: WatchReport, stats: PullStats, *, token: str) -> None:
    """Connect to Telegram and serve commands until cancelled."""
    raise NotImplementedError
