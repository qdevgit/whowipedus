# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

whowipedus is a chat bot (Discord, Telegram) that takes a command, fetches a fight from Warcraft Logs and asks an AI analyzer (Claude, Gemini, GPT) what went wrong in it. Python 3.12+, managed with uv.

## Commands

```sh
uv sync --all-extras                        # install every extra and the dev group
uv run pytest                               # all tests
uv run pytest tests/test_pipeline.py::test_rejects_unconfigured_analyzer_before_fetching
uv run ruff format . && uv run ruff check --fix .
uv run mypy                                 # strict, covers src/ and tests/
uv run --env-file .env whowipedus           # run the bot (copy .env.example to .env first)
uv run --env-file .env wcl-fetch <report-code> [--fight N]   # print a fight as analyzers see it
```

Before finishing a change, `ruff format`, `ruff check`, `mypy` and `pytest` must all pass.

Add dependencies only with uv so `uv.lock` stays in sync: `uv add <pkg>` for the core, `uv add --optional <extra> <pkg>` for an adapter SDK (then add the extra to `all` in pyproject.toml), `uv add --dev <pkg>` for tools.

## Architecture

Hexagonal, functional, data-oriented. One request flows like this:

```
channels/<platform>.run         parses a chat command into AnalyzeRequest, calls handle()
  HandleRequest port            = core.pipeline.run_analysis, with fetch_fight and analyzers bound
    FetchFight port             = warcraftlogs.fetch.fetch_fight            -> FightData
    core.prompts.build_prompt   FightData serialized whole as JSON           -> Prompt
    Analyze port                = analyzers/<provider>.analyze              -> AnalysisResult
  channel formats AnalysisResult.text (markdown) for its platform
```

The wiring happens only in the two composition roots: `src/whowipedus/__main__.py` (the bot) and `src/whowipedus/warcraftlogs/__main__.py` (`wcl-fetch`). Ports are defined in `schemas/ports.py`.

## Architecture rules (mandatory)

### Dependency direction

| Module | May import from the project | Third-party |
|---|---|---|
| `schemas/` | nothing | none |
| `config.py` | nothing | none |
| `core/` | `schemas` | none, and no IO |
| `channels/*`, `analyzers/*`, `warcraftlogs/*` | `schemas` | its own SDK (`httpx` for warcraftlogs) |
| `__main__.py`, `warcraftlogs/__main__.py` | anything | anything |

- Adapters never import `core`, `config` or another adapter.
- When code needs something the table forbids, add a schema field or a port. Never add the import.
- No tool enforces this. Check the imports of every file you touch.

### No OOP

- `class` is allowed only for:
  - `@dataclass(frozen=True, slots=True)` records: in `schemas/`, plus `Settings` in `config.py`;
  - `StrEnum`s;
  - exception subclasses with an empty body (prefer raising built-in exceptions).
- Records carry data only: no methods, properties, `__post_init__` or classmethods. Put behaviour in module-level functions that take the record.
- Collections inside records are `tuple[...]`. Derive new records with `dataclasses.replace`; never mutate.
- Ports are `type` aliases of `Callable`. Never use `Protocol`, ABCs or base classes.
- Use third-party SDK classes through their decorator and handler-function APIs. Never subclass them: no `discord.Client` subclasses, no Cogs.
- No module-level mutable state, singletons or global clients. Long-lived resources (the `httpx.AsyncClient`, the WCL token, SDK clients) are created in a composition root and passed in as arguments.

### Adapters

- An adapter is a module of async functions. Each one's dependencies are keyword-only parameters, which the composition root binds with `functools.partial` so the function matches its port. Use no DI framework, and put no registries in adapter packages.
- Signatures:
  - analyzer: `async def analyze(prompt: Prompt, *, api_key: str) -> AnalysisResult`
  - channel: `async def run(handle: HandleRequest, *, token: str) -> None`
  - Warcraft Logs: `async def fetch_fight(ref: ReportRef, *, http: httpx.AsyncClient, token: str) -> FightData`
- Map external data (GraphQL JSON, SDK responses) to schemas with pure functions inside the adapter. Raw dicts and SDK objects never leave it.
- Platform and provider SDKs are optional extras:
  - import an SDK only inside its adapter module;
  - the composition root imports each such adapter lazily, inside `if settings.<key>:`;
  - never import a channel or analyzer at the top of `__main__.py`.
- Some adapter modules share a name with their SDK (`channels/discord.py`, `channels/telegram.py`, `analyzers/openai.py`). Absolute imports keep them apart, since `import discord` resolves to the SDK. Never use relative imports, and never run these files as scripts.

### Schemas

- `schemas/` is the contract between layers. Change it deliberately, and update every producer and consumer in the same change.
- `build_prompt` serializes all of `FightData` into the prompt (`asdict` + `json.dumps`). So every field costs tokens on every request and must be JSON-serializable. Add only what an analysis needs. `wcl-fetch` prints exactly this payload.
- `Prompt` is provider-neutral. Shape provider-specific requests (message format, model, token limits) inside the analyzer.

## Adding an analyzer or a channel

Analyzer:
1. Add a member to `AnalyzerName` in `schemas/analysis.py`.
2. Create `analyzers/<name>.py` with `analyze`.
3. Run `uv add --optional <name> <sdk>`, then add the extra to `all`.
4. Add a `Settings` field, read its env var in `load_settings`, and list it in `.env.example`.
5. Add a lazy-import branch to `build_analyzers` in `__main__.py`.

Channel: create `channels/<name>.py` with `run`, then do steps 3 and 4 for its token. In `__main__.py`, add a branch to the `TaskGroup` in `serve` and to the "no channel configured" check in `main`.

## Warcraft Logs

- warcraftlogs.com does not allow AI access. Never fetch its pages with web tools.
- All data comes through the v2 GraphQL API, using an OAuth client-credentials token from `WCL_CLIENT_ID` and `WCL_CLIENT_SECRET`. `client.py` handles transport (token, GraphQL POST); `fetch.py` holds the queries and the JSON-to-schema mapping.
- To look at real report data, run `wcl-fetch`.

## Testing

- Test `core` through its ports with plain async fake functions (see `tests/test_pipeline.py`). Don't use `unittest.mock` for ports.
- pytest-asyncio runs in auto mode, so async tests need no marker.
- mypy strict covers the tests too: annotate everything, and give tests `-> None`.

## Current state

Schemas, core and config are implemented. The adapters (`channels/*`, `analyzers/*`, `warcraftlogs/client.py` and `fetch.py`) are stubs that raise `NotImplementedError`.
