import pytest

from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import ReportRef
from whowipedus.warcraftlogs.fetch import pick_fight, report_or_reject


def test_report_or_reject_rejects_missing_report() -> None:
    with pytest.raises(RequestRejected, match="not found"):
        report_or_reject({"reportData": {"report": None}}, "abc123")


def test_pick_fight_by_id_or_last() -> None:
    fights = [{"id": 1}, {"id": 7}, {"id": 9}]

    assert pick_fight(fights, ReportRef("abc123", 7)) == {"id": 7}
    assert pick_fight(fights, ReportRef("abc123")) == {"id": 9}
    with pytest.raises(RequestRejected, match="Fight 8 was not found"):
        pick_fight(fights, ReportRef("abc123", 8))
