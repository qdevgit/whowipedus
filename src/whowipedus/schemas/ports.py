"""Ports: the function signatures that connect the core to adapters.

In this functional hexagon a port is a callable type, not an interface class. Adapters expose
plain async functions. Their own dependencies (HTTP client, API key, token) are keyword-only
parameters that a composition root binds with functools.partial.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence

from whowipedus.schemas.analysis import AnalysisResult, FightAnalysis, Prompt
from whowipedus.schemas.commands import AnalyzeRequest, WatchRequest
from whowipedus.schemas.logs import FightData, FightListing, ReportRef
from whowipedus.schemas.pulls import PullSummary
from whowipedus.schemas.watch import NewFight, WatchStarted

# Driven port, implemented by whowipedus.warcraftlogs.
type FetchFight = Callable[[ReportRef], Awaitable[FightData]]

# Driven port, implemented by whowipedus.warcraftlogs: a reference kill, kept once fetched, or
# None when it can't be fetched.
type FetchReference = Callable[[ReportRef], Awaitable[FightData | None]]

# Driven port, implemented by whowipedus.warcraftlogs: a report's boss pulls, given its code.
type ListFights = Callable[[str], Awaitable[tuple[FightListing, ...]]]

# Driven port, implemented by each module in whowipedus.analyzers.
type Analyze = Callable[[Prompt], Awaitable[AnalysisResult]]

# Driving port, implemented by whowipedus.core and called by each module in whowipedus.channels.
type HandleRequest = Callable[[AnalyzeRequest], Awaitable[FightAnalysis]]

# Driving port, implemented by whowipedus.core and called by each module in whowipedus.channels.
# It returns once the watch has started. The iterator then waits for each new boss pull and
# yields it, for as long as the channel iterates: to stop watching, stop iterating.
type WatchReport = Callable[[WatchRequest], Awaitable[tuple[WatchStarted, AsyncIterator[NewFight]]]]

# Driving port, implemented by whowipedus.core and called by each module in whowipedus.channels:
# statistics over a report's analyzed pulls, given the report's code, as Markdown to post.
type PullStats = Callable[[str, Sequence[PullSummary]], str]
