"""What a chat channel hands to the core after parsing a user's command."""

from dataclasses import dataclass

from whowipedus.schemas.analysis import AnalyzerName


@dataclass(frozen=True, slots=True)
class AnalyzeRequest:
    fight_url: str  # as the user pasted it; core validates and parses it
    analyzer: AnalyzerName | None = None  # None: constants.DEFAULT_ANALYZER
    question: str | None = None  # what the user wants to know, e.g. "why did we wipe in p2?"


@dataclass(frozen=True, slots=True)
class WatchRequest:
    report_url: str  # as the user pasted it; core validates and parses it
