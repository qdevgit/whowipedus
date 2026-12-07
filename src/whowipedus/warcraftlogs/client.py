"""Warcraft Logs v2 API transport: OAuth client-credentials token and GraphQL POST."""

from collections.abc import Mapping
from typing import Any

import httpx

from whowipedus.schemas.errors import RequestRejected

TOKEN_URL = "https://www.warcraftlogs.com/oauth/token"
API_URL = "https://www.warcraftlogs.com/api/v2/client"
# What the GraphQL errors the user can act on say: the report doesn't exist ("This report does
# not exist."), or it is private. Any other GraphQL error is an outage or a bug.
REJECTED_ERRORS = ("does not exist", "private", "permission")


async def fetch_token(http: httpx.AsyncClient, *, client_id: str, client_secret: str) -> str:
    """Get an access token with the OAuth client-credentials flow."""
    response = await http.post(
        TOKEN_URL, data={"grant_type": "client_credentials"}, auth=(client_id, client_secret)
    )
    response.raise_for_status()
    token: str = response.json()["access_token"]
    return token


async def graphql(
    http: httpx.AsyncClient,
    *,
    token: str,
    query: str,
    variables: Mapping[str, object],
) -> dict[str, Any]:
    """POST a GraphQL query and return its `data` object.

    Warcraft Logs answers with GraphQL errors, and HTTP 200, both when the report doesn't
    exist or is private and when something fails on its side. The first raise RequestRejected
    with Warcraft Logs' message. The rest raise RuntimeError, which isn't shown to the user,
    and which a watch tries again.
    """
    response = await http.post(
        API_URL,
        json={"query": query, "variables": dict(variables)},
        headers={"Authorization": f"Bearer {token}"},
    )
    response.raise_for_status()
    payload = response.json()
    if errors := payload.get("errors"):
        messages = [str(error.get("message", error)) for error in errors]
        if all(_rejected(message) for message in messages):
            raise RequestRejected(f"Ошибка Warcraft Logs: {'; '.join(messages)}")
        raise RuntimeError(f"Warcraft Logs GraphQL errors: {'; '.join(messages)}")
    data: dict[str, Any] = payload["data"]
    return data


def _rejected(message: str) -> bool:
    """Whether a GraphQL error is one the user can act on: see REJECTED_ERRORS."""
    return any(phrase in message.lower() for phrase in REJECTED_ERRORS)
