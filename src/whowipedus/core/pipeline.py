"""The use case every channel drives: fetch a fight, ask an analyzer about it."""

from collections.abc import Mapping

from whowipedus.core.prompts import build_prompt
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.ports import Analyze, FetchFight


async def run_analysis(
    request: AnalyzeRequest,
    *,
    fetch_fight: FetchFight,
    analyzers: Mapping[AnalyzerName, Analyze],
) -> AnalysisResult:
    """Implements the HandleRequest port once fetch_fight and analyzers are bound."""
    analyze = analyzers.get(request.analyzer)
    if analyze is None:
        configured = ", ".join(sorted(analyzers)) or "none"
        raise ValueError(
            f"Analyzer '{request.analyzer}' is not configured; configured: {configured}"
        )
    data = await fetch_fight(request.report)
    return await analyze(build_prompt(data, request.question))
