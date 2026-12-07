"""The use case every channel drives: fetch a fight, ask an analyzer about it."""

import asyncio
from collections.abc import Mapping, Sequence

from whowipedus.constants import DEFAULT_ANALYZER, REFERENCE_KILLS
from whowipedus.core.fight_url import deaths_link, fight_link, parse_fight_url
from whowipedus.core.prompts import build_prompt
from whowipedus.core.pulls import same_boss, summarize_pull
from whowipedus.core.reference import compare_with_kills, reference_refs
from whowipedus.schemas.analysis import AnalyzerName, FightAnalysis, Prompt
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import FightData, ReportRef
from whowipedus.schemas.ports import Analyze, FetchFight, FetchReference
from whowipedus.schemas.reference import ReferenceComparison


async def run_analysis(
    request: AnalyzeRequest,
    *,
    fetch_fight: FetchFight,
    fetch_reference: FetchReference,
    analyzers: Mapping[AnalyzerName, Analyze],
    references: Mapping[tuple[int, str], Sequence[ReportRef]] = REFERENCE_KILLS,
) -> FightAnalysis:
    """Implements the HandleRequest port once fetch_fight, fetch_reference and analyzers are
    bound.

    The earlier pulls of the same boss in the request go into the prompt, and so does the
    comparison with the boss's reference kills, if it has any. Raises
    RequestRejected, before any IO, for an analyzer that isn't configured or a link that isn't a
    Warcraft Logs report.
    """
    name = request.analyzer or DEFAULT_ANALYZER
    analyze = analyzers.get(name)
    if analyze is None:
        configured = ", ".join(sorted(analyzers)) or "ни одного"
        raise RequestRejected(f"Анализатор '{name}' не настроен; настроены: {configured}")
    data, prompt = await fight_prompt(
        request, fetch_fight=fetch_fight, fetch_reference=fetch_reference, references=references
    )
    result = await analyze(prompt)
    return FightAnalysis(
        result=result,
        pull=summarize_pull(data, request.pull),
        url=fight_link(data.report_code, data.fight.id),
        deaths_url=deaths_link(data.report_code, data.fight.id),
    )


async def fight_prompt(
    request: AnalyzeRequest,
    *,
    fetch_fight: FetchFight,
    fetch_reference: FetchReference,
    references: Mapping[tuple[int, str], Sequence[ReportRef]] = REFERENCE_KILLS,
) -> tuple[FightData, Prompt]:
    """The request's fight, and the prompt an analyzer gets about it. Raises RequestRejected,
    before any IO, for a link that isn't a Warcraft Logs report."""
    ref = parse_fight_url(request.fight_url)
    data = await fetch_fight(ref)
    previous = same_boss(request.previous, data.fight)
    reference = await _reference(data, fetch_reference, references)
    return data, build_prompt(data, request.question, previous, reference)


async def _reference(
    data: FightData,
    fetch_reference: FetchReference,
    references: Mapping[tuple[int, str], Sequence[ReportRef]],
) -> ReferenceComparison | None:
    """The fight compared with its boss's reference kills that could be fetched, if any."""
    refs = reference_refs(data, references)
    kills = [kill for kill in await asyncio.gather(*map(fetch_reference, refs)) if kill]
    return compare_with_kills(data, kills) if kills else None
