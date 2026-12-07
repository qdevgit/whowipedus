"""What a chat channel hands to the core after parsing a user's command."""

from dataclasses import dataclass

from whowipedus.schemas.analysis import AnalyzerName
from whowipedus.schemas.pulls import PullSummary


@dataclass(frozen=True, slots=True)
class AnalyzeRequest:
    fight_url: str  # as the user pasted it; core validates and parses it
    analyzer: AnalyzerName | None = None  # None: constants.DEFAULT_ANALYZER
    question: str | None = None  # what the user wants to know, e.g. "why did we wipe in p2?"
    pull: int | None = None  # which pull of its boss the fight is, when the channel knows it
    # Earlier pulls of the raid, oldest first. Core sends those of the same boss to the analyzer.
    previous: tuple[PullSummary, ...] = ()


@dataclass(frozen=True, slots=True)
class WatchRequest:
    report_url: str  # as the user pasted it; core validates and parses it
