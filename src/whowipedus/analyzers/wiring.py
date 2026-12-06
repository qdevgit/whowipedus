"""Step 2 of the bot, analysis: builds the Analyze ports from Settings.

Composition code, not an adapter: it may import config and this package's analyzers, and no
analyzer imports it. An analyzer that needs an optional extra is imported only when configured.
"""

from functools import partial

from whowipedus.analyzers import claude_terminal
from whowipedus.config import Settings
from whowipedus.schemas.analysis import AnalyzerName
from whowipedus.schemas.ports import Analyze


def build_analyzers(settings: Settings) -> dict[AnalyzerName, Analyze]:
    """claude_terminal is always on; the others need their API key."""
    executable = claude_terminal.find_executable()
    if executable is None:
        raise SystemExit(
            "The claude_terminal analyzer needs Claude Code: install it, then run `claude` "
            "once to log in."
        )
    analyzers: dict[AnalyzerName, Analyze] = {
        AnalyzerName.CLAUDE_TERMINAL: partial(claude_terminal.analyze, executable=executable)
    }
    if settings.anthropic_api_key:
        from whowipedus.analyzers import claude

        analyzers[AnalyzerName.CLAUDE] = partial(claude.analyze, api_key=settings.anthropic_api_key)
    if settings.gemini_api_key:
        from whowipedus.analyzers import gemini

        analyzers[AnalyzerName.GEMINI] = partial(gemini.analyze, api_key=settings.gemini_api_key)
    if settings.openai_api_key:
        from whowipedus.analyzers import openai

        analyzers[AnalyzerName.OPENAI] = partial(openai.analyze, api_key=settings.openai_api_key)
    return analyzers
