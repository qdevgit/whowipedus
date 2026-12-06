# whowipedus

A bot that connects to Discord (or other chat channels) to receive commands to analyze Warcraft Logs for problems in fights.

## Layout

Hexagonal, functional and data-oriented. Classes are used only as frozen dataclasses that carry data, and as enums.

```
src/whowipedus/
├── __main__.py      bot entry point and composition root: wires adapters to ports, runs channels
├── config.py        Settings from environment variables
├── constants.py     default analyzer and the fight-analysis prompt
├── schemas/         shared frozen dataclasses, ports (callable types) and RequestRejected
├── core/            pure use-case logic: parse link → fetch fight → build prompt → analyze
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

## Usage

In the Discord channel set by `DISCORD_CHANNEL_ID`, run `/check url:<link to a fight on warcraftlogs.com>`. The bot fetches the fight and replies with Claude's analysis, which everyone in the channel can read. A link without `fight=` means the last fight in the report.

## Setup

Invite the Discord bot to your server with the `bot` and `applications.commands` scopes. The bot registers `/check` on that server when it starts. The default analyzer, `claude_terminal`, runs the Claude Code CLI on the machine that runs the bot, on that person's own Claude Code login:

1. Install Claude Code (`curl -fsSL https://claude.ai/install.sh | bash`) and run `claude` once to log in.
2. A Claude Code login is for its owner's own use, so keep `/check` to yourself in Discord: limit who can use the channel, or under Server Settings → Integrations → the bot → `/check`, allow only yourself.

For other people to run `/check`, the project needs API access from your organization and the `claude` analyzer, which is not implemented yet.

Logs go to the console and to `whowipedus.log` in the directory you start from (rotated at 10 MiB, 5 backups kept). Set `LOG_FILE` and `LOG_LEVEL` to change that.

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
