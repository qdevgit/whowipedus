import logging
from pathlib import Path

import pytest

from whowipedus.analyzers.wiring import build_analyzers
from whowipedus.config import Settings
from whowipedus.schemas.analysis import AnalyzerName
from whowipedus.schemas.logs import Fight, FightData, ReportRef
from whowipedus.warcraftlogs.wiring import logged_fetch

SETTINGS = Settings(wcl_client_id="id", wcl_client_secret="secret")


async def test_logged_fetch_returns_the_data_and_logs_a_summary(
    caplog: pytest.LogCaptureFixture,
) -> None:
    data = FightData(
        report_code="abc",
        fight=Fight(1, 2, "Test Boss", 5, False, 0, 1000, 50.0),
        actors=(),
        deaths=(),
    )

    async def fetch(ref: ReportRef) -> FightData:
        return data

    with caplog.at_level(logging.INFO):
        assert await logged_fetch(fetch)(ReportRef("abc", 1)) is data

    assert "Fetched report abc fight 1 (Test Boss, wipe): 0 players, 0 deaths" in caplog.text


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
