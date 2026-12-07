import pytest

from whowipedus.core.fight_url import fight_link, parse_fight_url
from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import ReportRef


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.warcraftlogs.com/reports/aBc123?fight=7&type=damage-done", ("aBc123", 7)),
        ("https://www.warcraftlogs.com/reports/aBc123#fight=7&type=summary", ("aBc123", 7)),
        ("https://warcraftlogs.com/reports/aBc123/", ("aBc123", None)),
        ("https://www.warcraftlogs.com/reports/aBc123?fight=last", ("aBc123", None)),
        ("  <https://www.warcraftlogs.com/reports/a:aBc123?fight=3>  ", ("a:aBc123", 3)),
    ],
)
def test_parses_report_links(url: str, expected: tuple[str, int | None]) -> None:
    assert parse_fight_url(url) == ReportRef(*expected)


@pytest.mark.parametrize(
    "url",
    [
        "aBc123",
        "https://example.com/reports/aBc123",
        "https://classic.warcraftlogs.com/reports/aBc123",
        "https://www.warcraftlogs.com/character/eu/realm/name",
        "https://www.warcraftlogs.com/reports/aBc123?fight=boss",
    ],
)
def test_rejects_other_links(url: str) -> None:
    with pytest.raises(RequestRejected, match="Expected a link like"):
        parse_fight_url(url)


def test_fight_link_is_read_back_as_the_same_fight() -> None:
    assert parse_fight_url(fight_link("a:aBc123", 12)) == ReportRef("a:aBc123", 12)
