"""One analysis at a time: a /check or a watched pull waits its turn, in the order they came."""

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable

# The analyses running or waiting to run, in the order they came, one event each. The first one
# runs, its event set; when it is done, the next one's event is set.
type Turns = deque[asyncio.Event]


async def in_turn(
    turns: Turns,
    work: Callable[[], Awaitable[str]],
    *,
    start: Callable[[], Awaitable[None]],
    wait: Callable[[], Awaitable[None]],
) -> str:
    """Run `work` once the analyses that came before it are done. First answer the command:
    with `start` when it can run now, or with `wait` when it has to wait.

    It joins `turns` before its first await, so an analysis that comes later, while this one
    still answers its command, waits behind it and is told so.
    """
    turn = asyncio.Event()
    if not turns:
        turn.set()
    turns.append(turn)
    try:
        await (start() if turn.is_set() else wait())
        await turn.wait()
        return await work()
    finally:
        turns.remove(turn)
        if turns:
            turns[0].set()


async def quiet() -> None:
    """Start, or wait a turn, without a notice: what a watched pull does."""
