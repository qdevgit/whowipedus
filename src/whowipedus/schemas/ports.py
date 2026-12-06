"""Ports: the function signatures that connect the core to adapters.

In this functional hexagon a port is a callable type, not an interface class. Adapters expose
plain async functions. Their own dependencies (HTTP client, API key, token) are keyword-only
parameters that a composition root binds with functools.partial.
"""

from collections.abc import Awaitable, Callable

from whowipedus.schemas.analysis import AnalysisResult, Prompt
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.logs import FightData, ReportRef

# Driven port, implemented by whowipedus.warcraftlogs.
type FetchFight = Callable[[ReportRef], Awaitable[FightData]]

# Driven port, implemented by each module in whowipedus.analyzers.
type Analyze = Callable[[Prompt], Awaitable[AnalysisResult]]

# Driving port, implemented by whowipedus.core and called by each module in whowipedus.channels.
type HandleRequest = Callable[[AnalyzeRequest], Awaitable[AnalysisResult]]
