import json

import httpx
import pytest

from whowipedus.schemas.errors import RequestRejected
from whowipedus.warcraftlogs.client import graphql

QUERY = "query Fights($code: String!) { reportData { report(code: $code) { title } } }"


def answering(payload: object) -> httpx.AsyncClient:
    """An HTTP client to which Warcraft Logs answers every request with `payload`, and HTTP 200."""

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps(payload))

    return httpx.AsyncClient(transport=httpx.MockTransport(respond))


def errors(*messages: str) -> dict[str, object]:
    return {"errors": [{"message": message} for message in messages], "data": None}


async def test_returns_the_data() -> None:
    data = {"reportData": {"report": {"title": "Raid"}}}
    async with answering({"data": data}) as http:
        assert await graphql(http, token="t", query=QUERY, variables={"code": "abc"}) == data


@pytest.mark.parametrize(
    "message",
    ["This report does not exist.", "You do not have permission to view this report."],
)
async def test_rejects_a_report_that_does_not_exist_or_is_private(message: str) -> None:
    async with answering(errors(message)) as http:
        with pytest.raises(RequestRejected, match=f"^Ошибка Warcraft Logs: {message}$"):
            await graphql(http, token="t", query=QUERY, variables={"code": "abc"})


@pytest.mark.parametrize(
    "payload",
    [
        errors("Internal server error"),
        errors("This report does not exist.", "Internal server error"),
    ],
)
async def test_raises_any_other_graphql_error_as_an_outage(payload: object) -> None:
    async with answering(payload) as http:
        with pytest.raises(RuntimeError, match="Internal server error") as raised:
            await graphql(http, token="t", query=QUERY, variables={"code": "abc"})

    assert not isinstance(raised.value, RequestRejected)
