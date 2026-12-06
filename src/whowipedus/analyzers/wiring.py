"""Step 2 of the bot, analysis: builds the Analyze ports from Settings.

Composition code, not an adapter: it may import config and this package's analyzers, and no
analyzer imports it. An analyzer that needs an optional extra is imported only when configured.
"""

import logging
import time
from functools import partial

from whowipedus.analyzers import claude_terminal
from whowipedus.config import Settings
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, Prompt
from whowipedus.schemas.ports import Analyze

log = logging.getLogger(__name__)


def build_analyzers(settings: Settings) -> dict[AnalyzerName, Analyze]:
    """claude_terminal is always on; the others need their API key. Each one is logged."""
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
    return {name: logged_analyzer(name, analyze) for name, analyze in analyzers.items()}


def logged_analyzer(name: AnalyzerName, analyze: Analyze) -> Analyze:
    """Wrap an Analyze port so the full prompt it gets and the full answer it gives are logged."""

    async def analyze_and_log(prompt: Prompt) -> AnalysisResult:
        log.info(
            "Prompt for %s (system %d chars, user %d chars):\n--- system ---\n%s\n--- user ---\n%s",
            name,
            len(prompt.system),
            len(prompt.user),
            prompt.system,
            prompt.user,
        )
        started = time.monotonic()
        try:
            result = await analyze(prompt)
        except Exception as error:
            log.warning("%s failed after %.1f s: %r", name, time.monotonic() - started, error)
            raise
        log.info(
            "Answer from %s (%s) after %.1f s, %d chars:\n%s",
            name,
            result.model,
            time.monotonic() - started,
            len(result.text),
            result.text,
        )
        return result

    return analyze_and_log
