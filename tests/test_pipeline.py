import pytest

from whowipedus.constants import DEFAULT_ANALYZER
from whowipedus.core.pipeline import run_analysis
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, Prompt
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import Death, Fight, FightData, ReportRef

URL = "https://www.warcraftlogs.com/reports/abc123?fight=7"

FIGHT_DATA = FightData(
    report_code="abc123",
    fight=Fight(
        id=7,
        encounter_id=1,
        name="Test Boss",
        zone=None,
        difficulty="Mythic",
        size=20,
        kill=False,
        duration=300.0,
        boss_hp_left=12.5,
        fight_left=12.5,
        average_item_level=None,
        phases=(),
    ),
    players=(),
    deaths=(
        Death(
            player="Лунарчак",
            time=120.0,
            killing_ability="Big Swing",
            overkill=None,
            damage_taken=(),
            healing_received=0,
            last_hits=(),
        ),
    ),
    later_deaths=(),
    damage_taken=(),
    enemy_casts=(),
    debuffs=(),
    interrupts=(),
    dispels=(),
    damage_to_enemies=(),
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
    assert "Лунарчак" in result.text  # not escaped to \\u codes, which cost far more tokens


async def test_rejects_unconfigured_analyzer_before_fetching() -> None:
    request = AnalyzeRequest(fight_url=URL, analyzer=AnalyzerName.OPENAI)

    with pytest.raises(RequestRejected, match="'openai' не настроен; настроены: claude"):
        await run_analysis(
            request, fetch_fight=must_not_fetch, analyzers={AnalyzerName.CLAUDE: echo_analyze}
        )


async def test_rejects_bad_link_before_fetching() -> None:
    request = AnalyzeRequest(fight_url="https://example.com/reports/abc123")

    with pytest.raises(RequestRejected):
        await run_analysis(
            request, fetch_fight=must_not_fetch, analyzers={AnalyzerName.CLAUDE: echo_analyze}
        )
