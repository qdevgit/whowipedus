"""What goes to an AI analyzer and what comes back."""

from dataclasses import dataclass
from enum import StrEnum


class AnalyzerName(StrEnum):
    """AI analyzers the bot knows. The value is what users type and what logs show."""

    CLAUDE = "claude"
    CLAUDE_TERMINAL = "claude_terminal"
    GEMINI = "gemini"
    OPENAI = "openai"


@dataclass(frozen=True, slots=True)
class Prompt:
    """Provider-neutral prompt. Each analyzer maps it to its own API."""

    system: str
    user: str


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    analyzer: AnalyzerName
    model: str  # model id the provider actually used
    text: str  # markdown; each channel adapts it to its own format and length limits
