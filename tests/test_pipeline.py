import pytest

from whowipedus.constants import DEFAULT_ANALYZER
from whowipedus.core.pipeline import run_analysis
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, Prompt
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import Actor, Death, Fight, FightData, ReportRef

URL = "https://www.warcraftlogs.com/reports/abc123?fight=7"

FIGHT_DATA = FightData(
    report_code="abc123",
    fight=Fight(
        id=7,
        encounter_id=1,
        name="Test Boss",
        difficulty=5,
        kill=False,
        start_time=0,
        end_time=300_000,
        boss_percentage=12.5,
    ),
    actors=(Actor(id=1, name="Tankadin", type="Player", sub_type="Paladin"),),
    deaths=(Death(actor_id=1, timestamp=120_000, killing_ability="Big Swing"),),
)


async def fake_fetch(ref: ReportRef) -> FightData:
    assert ref == ReportRef("abc123", 7)
    return FIGHT_DATA


async def must_not_fetch(ref: ReportRef) -> FightData:
    raise AssertionError("fetched")


async def echo_analyze(prompt: Prompt) -> AnalysisResult:
    return AnalysisResult(analyzer=AnalyzerName.CLAUDE, model="none", text=prompt.user)


async def test_sends_question_and_fight_data_to_the_default_analyzer() -> None:
    request = AnalyzeRequest(fight_url=URL, question="Why did Tankadin die?")

    result = await run_analysis(
        request, fetch_fight=fake_fetch, analyzers={DEFAULT_ANALYZER: echo_analyze}
    )

    assert result.text.startswith("Why did Tankadin die?")
    assert "Big Swing" in result.text


async def test_rejects_unconfigured_analyzer_before_fetching() -> None:
    request = AnalyzeRequest(fight_url=URL, analyzer=AnalyzerName.OPENAI)

    with pytest.raises(RequestRejected, match="'openai' is not configured; configured: claude"):
        await run_analysis(
            request, fetch_fight=must_not_fetch, analyzers={AnalyzerName.CLAUDE: echo_analyze}
        )


async def test_rejects_bad_link_before_fetching() -> None:
    request = AnalyzeRequest(fight_url="https://example.com/reports/abc123")

    with pytest.raises(RequestRejected):
        await run_analysis(
            request, fetch_fight=must_not_fetch, analyzers={AnalyzerName.CLAUDE: echo_analyze}
        )
