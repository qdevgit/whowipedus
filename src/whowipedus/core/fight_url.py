"""Parse a Warcraft Logs link into a ReportRef or a report code, and build a fight's links."""

import re
from urllib.parse import SplitResult, parse_qs, urlsplit

from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import ReportRef

# warcraftlogs.com, www., or a language's two letters (ru., de., fr., cn., ...), which serve the
# same reports. The Classic sites (classic., fresh., sod., vanilla.) use another API.
HOST = re.compile(r"(?:(?:www|[a-z]{2})\.)?warcraftlogs\.com")
REPORTS = "https://www.warcraftlogs.com/reports/"
REPORT_PATH = re.compile(r"/reports/(?P<code>(?:a:)?[A-Za-z0-9]+)/?")
EXPECTED = f"Нужна ссылка вида {REPORTS}<код>?fight=<номер>."
EXPECTED_REPORT = f"Нужна ссылка вида {REPORTS}<код>."


def parse_fight_url(text: str) -> ReportRef:
    """Parse a fight link. `fight=<id>` may be in the query or the fragment.

    No fight, or `fight=last`, means the last fight in the report. Discord's angle brackets
    around a link (which suppress its preview) are accepted.
    """
    url = _split(text)
    return ReportRef(code=_report_code(url, EXPECTED), fight_id=_fight_id(url.query, url.fragment))


def parse_report_url(text: str) -> str:
    """The code of the report a link points at. A fight in the link is ignored."""
    return _report_code(_split(text), EXPECTED_REPORT)


def fight_link(code: str, fight_id: int) -> str:
    """The link to one fight of a report, as parse_fight_url reads it."""
    return f"{REPORTS}{code}?fight={fight_id}"


def deaths_link(code: str, fight_id: int) -> str:
    """The link to the deaths of one fight of a report."""
    return f"{fight_link(code, fight_id)}&type=deaths"


def _split(text: str) -> SplitResult:
    return urlsplit(text.strip().strip("<>"))


def _report_code(url: SplitResult, expected: str) -> str:
    path = REPORT_PATH.fullmatch(url.path)
    if (
        url.scheme not in ("http", "https")
        or not HOST.fullmatch(url.hostname or "")
        or path is None
    ):
        raise RequestRejected(expected)
    return path["code"]


def _fight_id(query: str, fragment: str) -> int | None:
    value = (parse_qs(query).get("fight") or parse_qs(fragment).get("fight") or ["last"])[0]
    if value == "last":
        return None
    if value.isascii() and value.isdigit():
        return int(value)
    raise RequestRejected(f"Не понял номер боя в ссылке: fight={value}. {EXPECTED}")
