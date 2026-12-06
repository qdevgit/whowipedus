"""Warcraft Logs fetcher: pulls report data from the WCL v2 GraphQL API and maps it to
whowipedus.schemas.

Warcraft Logs does not allow AI tools to read the site, so this package is the only way report
data reaches the analyzers. It runs inside the bot, where fetch.fetch_fight implements the
FetchFight port, and on its own as `wcl-fetch`, which prints exactly what an analyzer would get.

- client: OAuth token and raw GraphQL transport.
- fetch: GraphQL queries, and the requests that run them for one fight.
- mapping: pure functions that turn their JSON into schemas.
- wiring: step 1 of the bot, which binds fetch_fight to an HTTP client and token (composition
  code, may import config).
"""
