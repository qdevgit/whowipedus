from dataclasses import replace

import pytest

from whowipedus.constants import DEFAULT_ANALYZER
from whowipedus.core.pipeline import run_analysis
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, Prompt
from whowipedus.schemas.commands import AnalyzeRequest
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import BriefDeath, Death, Fight, FightData, ReportRef
from whowipedus.schemas.pulls import PullSummary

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


async def no_kills(ref: ReportRef) -> FightData | None:
    raise AssertionError("a fight with no reference kills fetched one")


async def echo_analyze(prompt: Prompt) -> AnalysisResult:
    return AnalysisResult(analyzer=AnalyzerName.CLAUDE, model="none", text=prompt.user)


async def test_sends_question_and_fight_data_to_the_default_analyzer() -> None:
    request = AnalyzeRequest(fight_url=URL, question="Why did Tankadin die?")

    analysis = await run_analysis(
        request,
        fetch_fight=fake_fetch,
        fetch_reference=no_kills,
        analyzers={DEFAULT_ANALYZER: echo_analyze},
    )

    text = analysis.result.text
    assert text.startswith("Why did Tankadin die?")
    assert "Big Swing" in text
    assert "Лунарчак" in text  # not escaped to \\u codes, which cost far more tokens
    assert "Earlier pulls" not in text


async def test_returns_the_fight_links_and_its_summary() -> None:
    request = AnalyzeRequest(fight_url=URL, pull=4)

    analysis = await run_analysis(
        request,
        fetch_fight=fake_fetch,
        fetch_reference=no_kills,
        analyzers={DEFAULT_ANALYZER: echo_analyze},
    )

    assert analysis.url == URL
    assert analysis.deaths_url == URL + "&type=deaths"
    assert (analysis.pull.fight_id, analysis.pull.pull, analysis.pull.deaths) == (7, 4, 1)
    assert analysis.pull.first_deaths == (BriefDeath("Лунарчак", 120.0, "Big Swing"),)


def earlier(fight_id: int, encounter_id: int, player: str) -> PullSummary:
    return PullSummary(
        fight_id=fight_id,
        encounter_id=encounter_id,
        boss="Some Boss",
        difficulty="Mythic",
        pull=fight_id,
        kill=False,
        duration=90.0,
        fight_left=55.0,
        phase=None,
        first_deaths=(BriefDeath(player, 30.0, "Fire Pool"),),
        deaths=1,
        dispels=(),
    )


async def test_sends_the_earlier_pulls_of_the_same_boss_only() -> None:
    previous = (earlier(3, 1, "Первыйумер"), earlier(5, 2, "Другойбосс"))
    request = AnalyzeRequest(fight_url=URL, previous=previous)

    analysis = await run_analysis(
        request,
        fetch_fight=fake_fetch,
        fetch_reference=no_kills,
        analyzers={DEFAULT_ANALYZER: echo_analyze},
    )

    _, pulls = analysis.result.text.split("Earlier pulls of this boss, oldest first (JSON):\n")
    assert pulls == (
        '[{"pull":3,"kill":false,"duration":90.0,"fight_left":55.0,"phase":null,'
        '"first_deaths":[{"player":"Первыйумер","time":30.0,"killing_ability":"Fire Pool"}],'
        '"deaths":1,"dispels":[]}]'
    )


async def test_rejects_unconfigured_analyzer_before_fetching() -> None:
    request = AnalyzeRequest(fight_url=URL, analyzer=AnalyzerName.OPENAI)

    with pytest.raises(RequestRejected, match="'openai' не настроен; настроены: claude"):
        await run_analysis(
            request,
            fetch_fight=must_not_fetch,
            fetch_reference=no_kills,
            analyzers={AnalyzerName.CLAUDE: echo_analyze},
        )


async def test_rejects_bad_link_before_fetching() -> None:
    request = AnalyzeRequest(fight_url="https://example.com/reports/abc123")

    with pytest.raises(RequestRejected):
        await run_analysis(
            request,
            fetch_fight=must_not_fetch,
            fetch_reference=no_kills,
            analyzers={AnalyzerName.CLAUDE: echo_analyze},
        )


async def test_compares_with_the_reference_kills_that_can_be_fetched() -> None:
    kill = replace(
        FIGHT_DATA, report_code="kill1", fight=replace(FIGHT_DATA.fight, id=5, kill=True)
    )
    asked: list[ReportRef] = []

    async def fetch_reference(ref: ReportRef) -> FightData | None:
        asked.append(ref)
        return kill if ref.code == "kill1" else None

    references = {
        (1, "Mythic"): (ReportRef("kill1", 5), ReportRef("abc123", 7), ReportRef("gone", 2)),
        (1, "Heroic"): (ReportRef("heroic", 1),),
    }

    analysis = await run_analysis(
        AnalyzeRequest(fight_url=URL),
        fetch_fight=fake_fetch,
        fetch_reference=fetch_reference,
        analyzers={DEFAULT_ANALYZER: echo_analyze},
        references=references,
    )

    assert asked == [ReportRef("kill1", 5), ReportRef("gone", 2)]  # not the fight itself
    _, reference = analysis.result.text.split("Reference kills of this boss (JSON):\n")
    assert reference.startswith('{"kills":1,"window":305.0,')


async def test_leaves_the_reference_out_when_no_kill_can_be_fetched() -> None:
    async def fetch_reference(ref: ReportRef) -> FightData | None:
        return None

    analysis = await run_analysis(
        AnalyzeRequest(fight_url=URL),
        fetch_fight=fake_fetch,
        fetch_reference=fetch_reference,
        analyzers={DEFAULT_ANALYZER: echo_analyze},
        references={(1, "Mythic"): (ReportRef("gone", 2),)},
    )

    assert "Reference kills" not in analysis.result.text
