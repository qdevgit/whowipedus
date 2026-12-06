# whowipedus

A bot that connects to Discord (or other chat channels) to receive commands to analyze Warcraft Logs for problems in fights.

## Layout

Hexagonal, functional and data-oriented. Classes are used only as frozen dataclasses that carry data, and as enums.

```
src/whowipedus/
├── __main__.py      bot entry point and composition root: wires adapters to ports, runs channels
├── config.py        Settings from environment variables
├── schemas/         shared frozen dataclasses, and ports (callable types) in ports.py
├── core/            pure use-case logic: request → fetch fight → build prompt → analyze
├── channels/        driving adapters, one module per chat platform: discord, telegram
├── analyzers/       driven adapters, one module per AI provider: claude, gemini, openai
└── warcraftlogs/    Warcraft Logs v2 GraphQL fetcher; also runs on its own as `wcl-fetch`
tests/
```

### Rules

- `schemas` imports nothing else from the project.
- `core` imports only `schemas`. It does IO only through ports passed in as arguments.
- `channels`, `analyzers` and `warcraftlogs` import only `schemas`: never `core`, never each other.
- Only `__main__` modules (composition roots) import across layers. They bind each adapter's dependencies (HTTP client, API key, token) with `functools.partial` so it fits its port.
- A port is a `type` alias for a callable, in `schemas/ports.py`. It is not an interface class.
- Third-party SDK objects such as `discord.Client` are used, never subclassed.
- Each platform SDK and provider SDK is an optional extra. Install only the extras you use.

## Setup

```sh
uv sync --all-extras          # or e.g. --extra discord --extra claude
cp .env.example .env          # then fill it in
uv run --env-file .env whowipedus
uv run --env-file .env wcl-fetch <report-code> [--fight N]
```

## Checks

```sh
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
```
