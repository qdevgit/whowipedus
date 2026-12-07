"""Schemas shared by every layer: frozen dataclasses and ports (callable types).

This package imports nothing else from the project. Everything here is plain data:
no methods, no IO.

- commands: what a channel hands to the core.
- logs: what the Warcraft Logs fetcher produces.
- analysis: what goes to and comes back from an AI analyzer.
- watch: what watching a report hands back to a channel.
- ports: the function signatures that connect core and adapters.
- errors: RequestRejected, the one exception whose message channels show to users.
"""
