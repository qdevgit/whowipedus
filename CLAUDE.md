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
uv run lint-imports                         # import rules: the contracts in pyproject.toml
uv run --env-file .env whowipedus           # run the bot (copy .env.example to .env first)
uv run --env-file .env whowipedus check <link> [--question Q]   # fetch + analyze one fight, print it
uv run --env-file .env whowipedus prompt <link> [--question Q]  # print the prompt, call no analyzer
uv run --env-file .env wcl-fetch <report-code> [--fight N]   # print a fight's FightData as JSON
```

Before finishing a change, `ruff format`, `ruff check`, `mypy`, `lint-imports` and `pytest` must all pass.

Add dependencies only with uv so `uv.lock` stays in sync: `uv add <pkg>` for the core, `uv add --optional <extra> <pkg>` for an adapter SDK (then add the extra to `all` in pyproject.toml), `uv add --dev <pkg>` for tools.

## Architecture

Hexagonal, functional, data-oriented. One request flows like this:

```
channels/discord.run            `/check url:<link> [question:<text>]` in the channel -> AnalyzeRequest
  HandleRequest port            = core.pipeline.run_analysis, with fetch_fight and analyzers bound
    core.fight_url              link -> ReportRef (code, fight id)
    FetchFight port             = warcraftlogs.fetch.fetch_fight            -> FightData
    core.pulls.same_boss        the request's earlier pulls of this boss -> into the prompt
    FetchReference port         = warcraftlogs.wiring.kept_kills(fetch_fight), each kill kept
                                  -> the boss's kills in constants.REFERENCE_KILLS
    core.reference.compare_with_kills   FightData + kills -> ReferenceComparison -> into the prompt
    core.prompts.build_prompt   constants' prompt + the boss's notes in constants.BOSS_NOTES
                                + FightData (fight_view) + earlier pulls as JSON -> Prompt
    Analyze port                = analyzers/claude_terminal.analyze         -> AnalysisResult
    core.pulls.summarize_pull   FightData -> PullSummary
                                -> FightAnalysis (result, pull summary, fight and deaths links)
  channel converts FightAnalysis.result.text (Markdown) to what the platform shows, puts a line
  with the links above it, then posts it split to fit the message limit
                                   (Discord: channels/discord/markdown, channels/discord/split)
```

Watching a report reuses that request for each new boss pull:

```
channels/discord.run            `/watch url:<report link>` -> WatchRequest
  WatchReport port              = core.watch.watch_report, with list_fights bound
    ListFights port             = warcraftlogs.fetch.list_fights   -> the pulls already there, skipped
                                  -> (WatchStarted, async iterator of NewFight)
  channel replies with WatchStarted, then in a task of its own, for each NewFight:
    HandleRequest(AnalyzeRequest(fight_url=NewFight.url, pull=NewFight.pull,
                                 previous=the report's PullSummary list so far)),
    posted under a title line; the FightAnalysis.pull is added to that list
channels/discord.run            `/stats` -> PullStats port = core.pulls.pull_stats
                                  over the PullSummary list of the report watched last
```

The channel keeps each watched report's pull summaries (`histories` in `run`), by report code. They outlive the watch, so `/stats` works after `/stop`, and a new `/watch` of the same report goes on with them. They live in memory only. Core sends the analyzer the last `MAX_PREVIOUS_PULLS` (10) summaries of the same boss on the same difficulty, without the fields every one of them shares.

`core.watch` lists the report every `WATCH_POLL_SECONDS` (30), boss pulls only, for 1 point of Warcraft Logs' 1000-an-hour API limit. A pull is yielded once it has ended (it has an outcome, or a later pull has started) and two listings in a row show it the same, so a pull that is still going, or that live logging hasn't finished uploading, isn't analyzed. Pulls are numbered per boss and difficulty. `/watch` reads only the report from its link. Polling pauses while the channel handles a pull. A failed listing is retried at the next poll. A `RequestRejected`, or `WATCH_MAX_FAILED_POLLS` failures in a row, end the watch with that error.

`AnalyzeRequest.analyzer` is `None` unless a channel picks one, and core then uses `constants.DEFAULT_ANALYZER` (`claude_terminal`). The prompt text lives in `constants.py`. It asks for an answer in Russian, of at most `MAX_ANSWER_CHARS` (1500) characters so it fits one Discord message (2000), in three fixed sections: the root cause of the wipe, what made the raid leader call it, and who caused it (`### Причина вайпа`, or `### Ближе всего к вайпу` on a kill), failed mechanics with who failed each (`### Провалы механик`), and avoidable damage with who took it (`### Избегаемый урон`). It has no title, since the channel's title line already names the boss, the pull and its outcome. The deaths after the wipe call, when the raid lets itself die, don't count as mistakes. The Discord channel still splits a longer answer, and logs a warning when it does.

The Discord channel runs one analysis at a time, for a `/check` or a watched pull (`in_turn` in `channels/discord/turns.py`). A `/check` sent while another analysis runs waits its turn, in arrival order, and the channel is told at once that it is waiting. A watched pull waits without a notice. If Discord refuses a follow-up because 15 minutes have passed since the command, the answer is posted as a normal channel message.

The channel watches one report at a time (`watching` in `run`). `/watch` on another report stops the first once the new one has started. `/stop` cancels the watch's task, and with it a watched pull's analysis that is running. Cancelling `claude_terminal` kills its `claude` process. A watch that fails says so in the channel. A watched pull whose analysis can't be posted is logged, and the watch goes on.

Ports are defined in `schemas/ports.py`. The wiring happens only in the composition root, which is made of:
- the two entry points: `src/whowipedus/__main__.py` (the bot) and `src/whowipedus/warcraftlogs/__main__.py` (`wcl-fetch`);
- one `wiring.py` per adapter package, which builds that package's ports from `Settings`.

The bot wires a request in three separate steps, so each can run without the next:

1. data fetching: `warcraftlogs/wiring.py` (`http_client`, `wcl_token`, `fight_fetcher`, `reference_fetcher`, `fight_lister`) gives a `FetchFight`, a `FetchReference` and a `ListFights` bound to the HTTP client and a WCL token. `wcl-fetch` uses `fight_fetcher` too;
2. analysis: `analyzers/wiring.py` (`build_analyzers`) gives the configured analyzers, and `_analysis_handler` in `__main__.py` binds them, `FetchFight` and `FetchReference` into `HandleRequest`. `_report_watcher` in `__main__.py` binds `ListFights` into `WatchReport`;
3. channel communication: `channels/wiring.py` (`run_channels`) serves both, and `core.pulls.pull_stats` as the `PullStats` port, on every configured channel.

`__main__.py` holds only the commands. `whowipedus` (or `whowipedus bot`) runs all three steps. `whowipedus check <link>` runs steps 1 and 2 for one fight and prints its link and the analysis, with no chat channel: use it to verify fetching and analysis end to end. `whowipedus prompt <link>` runs step 1 and `core.pipeline.fight_prompt`, and prints the prompt an analyzer would get, with its size: use it to see what a change to the prompt or the data costs, for no analyzer call.

## Architecture rules (mandatory)

### Dependency direction

| Module | May import from the project | Third-party |
|---|---|---|
| `schemas/` | nothing | none |
| `config.py` | nothing | none |
| `logging_config.py` | nothing | none |
| `constants.py` | `schemas` | none |
| `core/` | `schemas`, `constants` | none, and no IO |
| `channels/*`, `analyzers/*`, `warcraftlogs/*` (adapters) | `schemas` | its own SDK (`httpx` for warcraftlogs) |
| `channels/wiring.py`, `analyzers/wiring.py`, `warcraftlogs/wiring.py` | `schemas`, `config`, its own package's adapters | what those adapters use |
| `__main__.py`, `warcraftlogs/__main__.py` | anything | anything |

- Adapters never import `core`, `config`, `constants`, a `wiring` module or another adapter. A `wiring.py` is composition code, not an adapter: it imports only its own package's adapters, and never `core` or `constants` (checks that need `constants`, such as the default analyzer's, stay in `__main__.py`). A constant that only one adapter uses (API URL, model id, message limit) lives in that adapter's module.
- When code needs something the table forbids, add a schema field or a port. Never add the import.
- `uv run lint-imports` enforces this table with the contracts in `pyproject.toml`, and so does every package's layer order (below). A new module, package or SDK goes into those contracts in the same change.

### Modules and packages

- Lower-level modules never know about higher-level ones. Inside each package the modules form layers, each importing only the layers below it, as its contract in `pyproject.toml` lists them.
- A module that grows many functions (about ten or more) becomes a package of the same name, with one module per concern, as `channels/discord/` and `warcraftlogs/mapping/` are. Its `__init__.py` holds the package's docstring and re-exports, in `__all__`, only what code outside the package uses. Its modules import one another by absolute path, never from the package itself.
- A function that no other module uses, tests included, is private: prefix it with `_`. Tests import only public names, from the module that defines them; a helper worth testing on its own is public.

### No OOP

- `class` is allowed only for:
  - `@dataclass(frozen=True, slots=True)` records: in `schemas/`, plus `Settings` in `config.py`;
  - `StrEnum`s;
  - exception subclasses with an empty body, in `schemas/errors.py` (prefer raising built-in exceptions).
- Records carry data only: no methods, properties, `__post_init__` or classmethods. Put behaviour in module-level functions that take the record.
- Collections inside records are `tuple[...]`. Derive new records with `dataclasses.replace`; never mutate.
- Ports are `type` aliases of `Callable`. Never use `Protocol`, ABCs or base classes.
- Use third-party SDK classes through their decorator and handler-function APIs. Never subclass them: no `discord.Client` subclasses, no Cogs.
- No module-level mutable state, singletons or global clients (a module-level `log = logging.getLogger(__name__)` is fine). Long-lived resources (the `httpx.AsyncClient`, the WCL token, SDK clients) are created in a composition root and passed in as arguments.

### Adapters

- An adapter is a module of async functions. Each one's dependencies are keyword-only parameters, which the package's `wiring.py` binds with `functools.partial` so the function matches its port. Use no DI framework and no registries: a wiring module binds its adapters with plain `if settings.<key>:` branches.
- Signatures:
  - analyzer: `async def analyze(prompt: Prompt, *, <dependencies>) -> AnalysisResult`. Dependencies are whatever the composition root creates once: an SDK client, an API key, or for `claude_terminal` the path of the `claude` command. The unimplemented stubs take `api_key`.
  - channel: `async def run(handle: HandleRequest, watch: WatchReport, stats: PullStats, *, token: str, ...) -> None`, plus keyword-only platform settings such as Discord's `channel_id`
  - Warcraft Logs: `async def fetch_fight(ref: ReportRef, *, http: httpx.AsyncClient, token: str) -> FightData`, and `async def list_fights(code: str, *, http: httpx.AsyncClient, token: str) -> tuple[FightListing, ...]`
- An adapter may keep pure helpers in modules of its own package, such as `channels/discord/markdown/`, which re-renders Markdown in the subset Discord shows using `markdown-it-py` from the `discord` extra. Only that adapter imports them, and they follow the adapter's import rules.
- Map external data (GraphQL JSON, SDK responses) to schemas with pure functions inside the adapter. Raw dicts and SDK objects never leave it.
- Platform and provider SDKs are optional extras:
  - import an SDK only inside its adapter module;
  - the package's `wiring.py` imports each such adapter lazily, inside `if settings.<key>:`;
  - never import an SDK-backed channel or analyzer at the top of a `wiring.py` or a `__main__.py`.
- Some adapter modules share a name with their SDK (`channels/discord/`, `channels/telegram.py`, `analyzers/openai.py`). Absolute imports keep them apart, since `import discord` resolves to the SDK. Never use relative imports, and never run these files as scripts.

### Errors

- Raise `RequestRejected` (`schemas/errors.py`) when a request can't be served for a reason the user can act on: a bad link, an unknown or private report, a missing fight, an unconfigured analyzer. Its message is shown to the user as is, so write it for them, in Russian.
- Channels reply with a `RequestRejected` message. Any other exception they log, replying with a generic error that leaks no detail.
- Everything posted in a chat channel is in Russian: replies, notices, errors, command descriptions. Logs, code, docs and the prompt stay in English. The prompt asks for an answer in Russian whatever language the question is in.
- Core rejects bad input before any IO.

### Logging

- Each entry point (`__main__.py`, `warcraftlogs/__main__.py`) calls `configure_logging` (`logging_config.py`) once, right after `load_settings`. The root logger then writes to `LOG_FILE` (default `whowipedus.log` in the working directory, rotated at 10 MiB) and to stderr.
- Every other module only creates `log = logging.getLogger(__name__)`. Never call `basicConfig`, add handlers or set levels anywhere else.
- Log at INFO, in full, everything that passes through a channel or an analyzer:
  - each command: who sent it, where, and its arguments;
  - each reply posted, private hints and rejections included;
  - each prompt and answer. `logged_analyzer` in `analyzers/wiring.py` wraps every analyzer, so an analyzer logs only provider details: tokens, time, cost, stderr.
- Never log secrets: tokens, API keys, or credential fields from an SDK or CLI response.

### Schemas

- `schemas/` is the contract between layers. Change it deliberately, and update every producer and consumer in the same change.
- `build_prompt` serializes `FightData` into the prompt through `core.prompts.fight_view` (`asdict` + `json.dumps(ensure_ascii=False)`, so Cyrillic names stay readable and cheap). Every field costs tokens on every request and must be JSON-serializable. `fight_view` leaves out the report code, and shortens what hit the whole raid, since every player's share of it costs about 1 KB and tells nothing: damage that hit at least `RAID_WIDE_SHARE` (90%) of the players gets `players_hit` and `median_hits`, and lists only the players hit more than `RAID_WIDE_OUTLIER` (1.5) times as often as that median; a debuff whose every application went on at least `DEBUFF_RAID_WIDE_SHARE` (half) of the players within `DEBUFF_AT_ONCE_SECONDS` (2 s) gets `raid_wide`, `[time, players]` each time it went out, instead of its targets. A debuff a few players get at a time (a soak, a carried egg) keeps who got it. `FightData` itself stays whole: `core.reference` compares every player's hits with the kills'.
- `FightData` holds compact summaries of the fight, never raw events. `fight_view` makes about 30 KB, or 16k tokens, of a 6-minute 20-player Mythic wipe. All times are seconds from the pull. Before adding data, run `whowipedus prompt` and check what it adds to the prompt, which it prints exactly. `wcl-fetch` prints `FightData` whole, before `fight_view`.
- Every field of `FightData` is there for the analyzer or for core. Player item level, overhealing and total damage taken were dropped in December 2026: no analysis used them.
- `Prompt` is provider-neutral. Shape provider-specific requests (message format, model, token limits) inside the analyzer.

## Adding an analyzer or a channel

Analyzer:
1. Add a member to `AnalyzerName` in `schemas/analysis.py`.
2. Create `analyzers/<name>.py` with `analyze`.
3. Run `uv add --optional <name> <sdk>`, then add the extra to `all`.
4. Add a `Settings` field, read its env var in `load_settings`, and list it in `.env.example`.
5. Add a lazy-import branch to `build_analyzers` in `analyzers/wiring.py` that binds the analyzer's dependencies with `functools.partial`.
6. Add the analyzer and its SDK to the import-linter contracts in `pyproject.toml`: the `adapters` list, the `analyzers` layers and the SDK contracts.

Channel: create `channels/<name>.py` with `run`, then do steps 3 and 4 for its settings (a sub-record such as `DiscordSettings` when there is more than a token). Add a lazy-import branch to the `TaskGroup` in `run_channels` (`channels/wiring.py`), and add the channel to `check_channels` in `__main__.py`. Add it and its SDK to the import-linter contracts in `pyproject.toml`, as in step 6.

## Warcraft Logs

- warcraftlogs.com does not allow AI access. Never fetch its pages with web tools.
- All data comes through the v2 GraphQL API, using an OAuth client-credentials token from `WCL_CLIENT_ID` and `WCL_CLIENT_SECRET`. `client.py` handles transport (token, GraphQL POST). Warcraft Logs answers with GraphQL errors, and HTTP 200, both for a report that doesn't exist or is private and for its own failures, so `client.py` raises `RequestRejected` only for the first, and `RuntimeError` for the rest, which a watch retries. `fetch.py` holds the queries and runs them: for a fight, the report, one aliased query for all the fight's tables, and five paginated event streams, run concurrently (16 points of the API limit); for a watch, the report's boss pulls (1 point). `mapping/` holds the pure JSON-to-schema functions, one module per part of a fight.
- What a fight includes:
  - phases and fight details;
  - players with role, spec, DPS, HPS and active time, plus their cooldown use. Cooldowns come from the fixed list in `warcraftlogs/cooldowns.py`, matched by English ability name and grouped as raid, external, personal, utility or potion. A pet's casts count for its owner. Casts of one ability by one player less than `SAME_USE_SECONDS` (2 s) after the one before are one use: a channel such as Divine Hymn logs a cast per tick, and some spells log two casts at once. Warcraft Logs' `potionUse` and `healthstoneUse` in `playerDetails` stay 0, so potions and healthstones are tracked by their casts, as cooldowns;
  - the first five deaths (`FULL_RECAP_DEATHS` in `mapping/deaths.py`) with Warcraft Logs' death recap, and the later ones with only who died, when and from what. After five deaths a raid has almost always wiped, and the later recaps would be a large part of the prompt;
  - damage taken from each enemy ability, with every player's share;
  - enemy casts, and enemy debuffs on players;
  - interrupts: for each spell players can interrupt, when each player interrupted each enemy, and each cast that went through, by which enemy and with the raid marker on it. Enemies that share a name are numbered as Warcraft Logs numbers them ("Weakened Doomscale 2"), so a cast that went through shows whose turn it was. A pet's interrupts count for its owner. Interrupt casts that interrupted nothing (`wasted_interrupts`, spells in `cooldowns.INTERRUPTS`), per player: that player's interrupt was on cooldown;
  - dispels;
  - the damage done to each enemy.
- Damage-taken tables list only the top 5 players per ability, so `mapping/events.py` adds up the per-player shares from the damage events itself.
- To look at real report data, run `wcl-fetch`.

### Reference kills

`constants.REFERENCE_KILLS` lists, by (encounter id, difficulty), kills of a boss by other raids. Each pull of that boss is compared with them (`core/reference.py`), and the comparison goes into the prompt after the fight data. The analyzer doesn't know the mechanics of a boss newer than its training, and without a reference it guesses them: what to kill first, what to avoid. A kill shows what a raid that handles the mechanics does. Many bosses run on a fixed timeline, so a kill's times match a pull's within a few seconds, whatever the raid's players.

The comparison covers each kill's first seconds up to the pull's duration and `REFERENCE_MARGIN_SECONDS`:
- enemy casts, and damage to players, that no kill has: they usually punish a failed mechanic;
- each kill's raid cooldowns and deaths in that window;
- hits a player took from an ability per enemy cast of it, not per minute, so a short wipe compares with a whole kill. Only abilities that some player took more than `HIT_RATE_MARGIN` times as often as anyone in the kills are listed;
- dispels, against the kills'.

`kept_kills` in `warcraftlogs/wiring.py` fetches each kill once while the bot runs, for 16 API points. A kill that can't be fetched is logged and left out, and the analysis goes on without it. The comparison adds about 2 KB to the prompt.

To add a boss's references, take two or three public kills on its difficulty. Check with `wcl-fetch` that they are different kills: two logs of the same kill, recorded by two players, have the same players. The encounter id is `fight.encounter_id` in `wcl-fetch` output.

### Boss notes

`constants.BOSS_NOTES` holds, by (encounter id, difficulty), notes on a boss that `build_prompt` adds to the end of the system prompt for its pulls: what its abilities do, which damage nobody avoids, which only tanks take, what each failure looks like in the data and whom it points at, and its timeline. The analyzer doesn't know a boss newer than its training, and without notes it blames players for raid damage and calls normal events failures. Mythic Ula'tek (3492) has notes, about 4 KB, or 1,050 tokens.

Write a boss's notes from its encounter journal and guides, then check every line against its reference kills with `wcl-fetch`: what every kill has is no failure. Guides miss Mythic changes, and some events look like failures and aren't: every Ula'tek kill has Blightscale Clutches at 3:03, Shriekers' Acidic Expulsion at 8:40, Rawlings casting Boiling Venom as they spawn, and uneven Grasping Fangs ticks. When `FightData` can't show how a mechanic plays out (when a debuff ends, which removal caused what), query the kills' raw events through `warcraftlogs.client.graphql` from a scratch script. Name abilities exactly as Warcraft Logs does. Then run `whowipedus check` on three or more real pulls of the boss and read the answers for wrong blame.

## Testing

- Test `core` through its ports with plain async fake functions (see `tests/test_pipeline.py`). Don't use `unittest.mock` for ports.
- pytest-asyncio runs in auto mode, so async tests need no marker.
- mypy strict covers the tests too: annotate everything, and give tests `-> None`.

## Current state

Implemented: schemas, core, config, the Discord channel, the `claude_terminal` analyzer and the Warcraft Logs fetcher. The Telegram channel and the `claude` (Anthropic API), Gemini and OpenAI analyzers are stubs that raise `NotImplementedError`. The bot refuses to start while `TELEGRAM_TOKEN` is set (`check_channels`), since the stub would take Discord down with it.

`claude_terminal` is the default analyzer and handles every request. It runs the Claude Code CLI (`claude -p`) on the login of whoever runs the bot. That login is for its owner's own use: the owner limits who can run `/check` and `/watch` with Discord's channel and command permissions, not with bot settings. When other people need to run them, implement the `claude` analyzer on API access from the organization (a key or a Claude Console sign-in) and make it the default instead.

`claude_terminal` runs `claude` with no tools (`--tools ""`), in an empty temporary directory, and without `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` in its environment. Keep all three: fight data is outside text, and the CLI must use the login.

It also fixes the model and effort (`MODEL`, `EFFORT` in `analyzers/claude_terminal.py`: Opus at `medium`) and turns prompt caching off (`DISABLE_PROMPT_CACHING`). In December 2026 this was measured on three fights to give the same findings as Opus at Claude Code's default effort with caching, for about 40% of the cost ($0.14 against $0.37 a check) and in under a third of the time. `low` gave the same findings for $0.12. Every fight is a new prompt, so a cache write is never read back. Most of what is left is input tokens (about $0.10 for 25k tokens), so the payload size now drives the cost. Before changing the model, effort or prompt, compare answers on real fights. Sonnet at low or medium effort and Haiku at any effort gave worse answers.

The three-section answer, `fight_view` and Ula'tek's notes were compared in December 2026 on four Mythic Ula'tek wipes, against the answers the earlier prompt gave on them. The old answers were prose with numbers, often named no one for a wipe, and called normal events failures. The new ones named a player and a mechanic for every wipe, and each claim checked against the data held. They cost $0.10–0.17 a check and took 18–37 s, for 14–21k input tokens against 16–25k before. The notes add about 900 tokens. `fight_view` and the dropped player fields cut the fight data by about 15%, 3,300 tokens on a 6-minute pull.

The system prompt was then cut from 5.8 KB to 3.3 KB, keeping the three sections and the notes. It tells the analyzer that the raid leader calls a lost pull and the raid then lets itself die, to find what made the raid leader call it, and to name who made the raid take avoidable damage, not the raid. Interrupts give who interrupted which enemy and when, and each cast that went through. On three Mythic Ula'tek wipes every answer named a player as the root cause, and on the two lost to an Anguished Cry nobody interrupted, whose turn it was. They cost $0.12–0.17 a check.
