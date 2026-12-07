"""The use case every channel drives: fetch a fight, ask an analyzer about it."""

from collections.abc import Mapping

from whowipedus.constants import DEFAULT_ANALYZER
from whowipedus.core.fight_url import parse_fight_url
from whowipedus.core.prompts import build_prompt
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.ports import Analyze, FetchFight


async def run_analysis(
    request: AnalyzeRequest,
    *,
    fetch_fight: FetchFight,
    analyzers: Mapping[AnalyzerName, Analyze],
) -> AnalysisResult:
    """Implements the HandleRequest port once fetch_fight and analyzers are bound.

    Raises RequestRejected, before any IO, for an analyzer that isn't configured or a link that
    isn't a Warcraft Logs report.
    """
    name = request.analyzer or DEFAULT_ANALYZER
    analyze = analyzers.get(name)
    if analyze is None:
        configured = ", ".join(sorted(analyzers)) or "ни одного"
        raise RequestRejected(f"Анализатор '{name}' не настроен; настроены: {configured}")
    ref = parse_fight_url(request.fight_url)
    data = await fetch_fight(ref)
    return await analyze(build_prompt(data, request.question))
