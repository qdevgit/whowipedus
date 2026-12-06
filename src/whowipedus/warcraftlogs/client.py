"""Warcraft Logs v2 API transport: OAuth client-credentials token and GraphQL POST."""

from collections.abc import Mapping
from typing import Any

import httpx

TOKEN_URL = "https://www.warcraftlogs.com/oauth/token"
API_URL = "https://www.warcraftlogs.com/api/v2/client"


async def fetch_token(http: httpx.AsyncClient, *, client_id: str, client_secret: str) -> str:
    """Get an access token with the OAuth client-credentials flow."""
    raise NotImplementedError


async def graphql(
    http: httpx.AsyncClient,
    *,
    token: str,
    query: str,
    variables: Mapping[str, object],
) -> dict[str, Any]:
    """POST a GraphQL query and return its `data` object. Raise on GraphQL errors."""
    raise NotImplementedError
