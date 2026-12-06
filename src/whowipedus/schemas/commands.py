"""What a chat channel hands to the core after parsing a user's command."""

from dataclasses import dataclass

from whowipedus.schemas.analysis import AnalyzerName
from whowipedus.schemas.logs import ReportRef


@dataclass(frozen=True, slots=True)
class AnalyzeRequest:
    report: ReportRef
    analyzer: AnalyzerName
    question: str | None = None  # what the user wants to know, e.g. "why did we wipe in p2?"
