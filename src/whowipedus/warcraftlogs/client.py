"""Warcraft Logs v2 API transport: OAuth client-credentials token and GraphQL POST."""

from collections.abc import Mapping
from typing import Any

import httpx

from whowipedus.schemas.errors import RequestRejected

TOKEN_URL = "https://www.warcraftlogs.com/oauth/token"
API_URL = "https://www.warcraftlogs.com/api/v2/client"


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

    Warcraft Logs reports problems with the request itself (unknown or private report, bad
    arguments) as GraphQL errors, so those raise RequestRejected with Warcraft Logs' message.
    """
    response = await http.post(
        API_URL,
        json={"query": query, "variables": dict(variables)},
        headers={"Authorization": f"Bearer {token}"},
    )
    response.raise_for_status()
    payload = response.json()
    if errors := payload.get("errors"):
        messages = "; ".join(str(error.get("message", error)) for error in errors)
        raise RequestRejected(f"Warcraft Logs: {messages}")
    data: dict[str, Any] = payload["data"]
    return data
