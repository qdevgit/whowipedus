"""Parse a Warcraft Logs fight link into a ReportRef."""

import re
from urllib.parse import parse_qs, urlsplit

from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import ReportRef

HOSTS = frozenset({"warcraftlogs.com", "www.warcraftlogs.com"})
REPORT_PATH = re.compile(r"/reports/(?P<code>(?:a:)?[A-Za-z0-9]+)/?")
EXPECTED = "Expected a link like https://www.warcraftlogs.com/reports/<code>?fight=<id>."


def parse_fight_url(text: str) -> ReportRef:
    """Parse a report link. `fight=<id>` may be in the query or the fragment.

    No fight, or `fight=last`, means the last fight in the report. Discord's angle brackets
    around a link (which suppress its preview) are accepted.
    """
    url = urlsplit(text.strip().strip("<>"))
    path = REPORT_PATH.fullmatch(url.path)
    if url.scheme not in ("http", "https") or url.hostname not in HOSTS or path is None:
        raise RequestRejected(EXPECTED)
    return ReportRef(code=path["code"], fight_id=_fight_id(url.query, url.fragment))


def _fight_id(query: str, fragment: str) -> int | None:
    value = (parse_qs(query).get("fight") or parse_qs(fragment).get("fight") or ["last"])[0]
    if value == "last":
        return None
    if value.isascii() and value.isdigit():
        return int(value)
    raise RequestRejected(f"Unrecognized fight in the link: fight={value}. {EXPECTED}")
