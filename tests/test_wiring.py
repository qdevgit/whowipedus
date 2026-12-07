import logging
from dataclasses import replace
from pathlib import Path

import pytest

from whowipedus.analyzers.wiring import build_analyzers, logged_analyzer
from whowipedus.config import Settings
from whowipedus.schemas.analysis import AnalysisResult, AnalyzerName, Prompt
from whowipedus.schemas.logs import Fight, FightData, FightListing, ReportRef
from whowipedus.warcraftlogs.wiring import kept_kills, logged_fetch, logged_lister

SETTINGS = Settings(wcl_client_id="id", wcl_client_secret="secret")
DATA = FightData(
    report_code="abc",
    fight=Fight(
        id=1,
        encounter_id=2,
        name="Test Boss",
        zone=None,
        difficulty="Mythic",
        size=20,
        kill=False,
        duration=1.0,
        boss_hp_left=50.0,
        fight_left=50.0,
        average_item_level=None,
        phases=(),
    ),
    players=(),
    deaths=(),
    later_deaths=(),
    damage_taken=(),
    enemy_casts=(),
    debuffs=(),
    interrupts=(),
    dispels=(),
    damage_to_enemies=(),
)


async def test_logged_fetch_returns_the_data_and_logs_a_summary(
    caplog: pytest.LogCaptureFixture,
) -> None:
    data = DATA

    async def fetch(ref: ReportRef) -> FightData:
        return data

    with caplog.at_level(logging.INFO):
        assert await logged_fetch(fetch)(ReportRef("abc", 1)) is data

    assert "Fetched report abc fight 1 (Test Boss, wipe) in " in caplog.text
    assert "s: 0 players, 0 deaths" in caplog.text

    trash = replace(data, fight=replace(data.fight, name="Trash", kill=None))

    async def fetch_trash(ref: ReportRef) -> FightData:
        return trash

    with caplog.at_level(logging.INFO):
        await logged_fetch(fetch_trash)(ReportRef("abc", 1))

    assert "Fetched report abc fight 1 (Trash, no outcome) in " in caplog.text


async def test_logged_lister_logs_a_failed_listing_and_raises_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    fights = (
        FightListing(
            id=1, encounter_id=2, name="Test Boss", difficulty="Mythic", kill=False, end=10.0
        ),
    )
    answers: list[tuple[FightListing, ...] | Exception] = [fights, RuntimeError("timed out")]

    async def list_fights(code: str) -> tuple[FightListing, ...]:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    list_and_log = logged_lister(list_fights)
    with caplog.at_level(logging.INFO):
        assert await list_and_log("abc") == fights
        with pytest.raises(RuntimeError, match="timed out"):
            await list_and_log("abc")

    assert caplog.messages == [
        "Could not list the boss pulls of report abc: RuntimeError('timed out')"
    ]


async def test_logged_analyzer_logs_the_full_prompt_and_answer(
    caplog: pytest.LogCaptureFixture,
) -> None:
    result = AnalysisResult(AnalyzerName.CLAUDE_TERMINAL, "model-x", "The tank died.")

    async def analyze(prompt: Prompt) -> AnalysisResult:
        return result

    analyze_and_log = logged_analyzer(AnalyzerName.CLAUDE_TERMINAL, analyze)
    with caplog.at_level(logging.INFO):
        assert await analyze_and_log(Prompt("Be brief.", "Fight JSON")) is result

    assert "--- system ---\nBe brief.\n--- user ---\nFight JSON" in caplog.text
    assert "Answer from claude_terminal (model-x) after " in caplog.text
    assert "14 chars:\nThe tank died." in caplog.text


async def test_logged_analyzer_logs_a_failure_and_raises_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def analyze(prompt: Prompt) -> AnalysisResult:
        raise RuntimeError("claude failed")

    analyze_and_log = logged_analyzer(AnalyzerName.CLAUDE_TERMINAL, analyze)
    with caplog.at_level(logging.INFO), pytest.raises(RuntimeError, match="claude failed"):
        await analyze_and_log(Prompt("s", "u"))

    assert "claude_terminal failed after " in caplog.text


def test_build_analyzers_has_claude_terminal_and_each_analyzer_with_a_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    claude = tmp_path / "claude"
    claude.write_text("#!/bin/sh\n")
    claude.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))

    assert set(build_analyzers(SETTINGS)) == {AnalyzerName.CLAUDE_TERMINAL}
    with_gemini = Settings(wcl_client_id="id", wcl_client_secret="secret", gemini_api_key="key")
    assert set(build_analyzers(with_gemini)) == {
        AnalyzerName.CLAUDE_TERMINAL,
        AnalyzerName.GEMINI,
    }


def test_build_analyzers_needs_claude_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(SystemExit, match="needs Claude Code"):
        build_analyzers(SETTINGS)


async def test_kept_kills_fetches_each_kill_once_and_leaves_out_one_that_fails(
    caplog: pytest.LogCaptureFixture,
) -> None:
    fetched: list[ReportRef] = []

    async def fetch(ref: ReportRef) -> FightData:
        fetched.append(ref)
        if ref.code == "private":
            raise RuntimeError("Warcraft Logs is down")
        return DATA

    fetch_kill = kept_kills(fetch)
    kill, private = ReportRef("abc", 1), ReportRef("private", 2)

    with caplog.at_level(logging.INFO):
        assert await fetch_kill(kill) is DATA
        assert await fetch_kill(kill) is DATA
        assert await fetch_kill(private) is None
        assert await fetch_kill(private) is None

    assert fetched == [kill, private, private]  # a failed kill is tried again
    assert "Fetched reference kill abc fight 1 (Test Boss)" in caplog.text
    assert "Could not fetch reference kill private fight 2" in caplog.text
