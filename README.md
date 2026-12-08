# whowipedus

A bot that connects to Discord (or other chat channels) to receive commands to analyze Warcraft Logs for problems in fights.

## Layout

Hexagonal, functional and data-oriented. Classes are used only as frozen dataclasses that carry data, and as enums.

```
src/whowipedus/
├── __main__.py      entry point: the `bot` and `check` commands
├── config.py        Settings from environment variables
├── constants.py     default analyzer, the fight-analysis prompt, boss notes
├── schemas/         shared frozen dataclasses, ports (callable types) and RequestRejected
├── core/            pure use-case logic: parse link → fetch fight → build prompt → analyze;
│                    and watching a report for new boss pulls
├── channels/        driving adapters, one module or package per chat platform: discord, telegram
├── analyzers/       driven adapters, one module per AI provider: claude_terminal, claude, gemini, openai
└── warcraftlogs/    Warcraft Logs v2 GraphQL fetcher; also runs on its own as `wcl-fetch`
tests/
```

The bot runs in three steps, one per package, each in that package's `wiring.py`: `warcraftlogs` fetches the fight, `analyzers` analyzes it, `channels` talks to Discord or Telegram.

### Rules

- `schemas` imports nothing else from the project.
- `core` imports only `schemas` and `constants`. It does IO only through ports passed in as arguments.
- The adapters in `channels`, `analyzers` and `warcraftlogs` import only `schemas`: never `core`, never each other.
- Only the composition root imports across layers: the `__main__` modules, plus each package's `wiring.py`, which may import `config` and its own package's adapters. They bind each adapter's dependencies (HTTP client, API key, token) with `functools.partial` so it fits its port.
- A port is a `type` alias for a callable, in `schemas/ports.py`. It is not an interface class.
- Third-party SDK objects such as `discord.Client` are used, never subclassed.
- Each platform SDK and provider SDK is an optional extra. Install only the extras you use.
- Inside each package, lower modules never import higher ones.
- `uv run lint-imports` checks these import rules, with the contracts in `pyproject.toml`.

## Usage

In the Discord channel set by `DISCORD_CHANNEL_ID`, type `/check`, a space and a link to a fight on warcraftlogs.com (or a language's site, such as ru.warcraftlogs.com), then press Enter:

```
/check https://www.warcraftlogs.com/reports/AvjhRcfJtkYx27Za?fight=19
```

To ask something specific, add the optional `question` option after the link: press Tab, or pick `question` in the list above the message box, then type the question in Russian or English, up to 300 characters:

```
/check https://www.warcraftlogs.com/reports/AvjhRcfJtkYx27Za?fight=19 question:почему лёг танк на 2:30?
```

You don't type `url:`. Discord puts the link in the command's `url` option and shows that label in the message box by itself. The bot fetches the fight and replies with Claude's analysis, which everyone in the channel can read. Above the analysis is a line with the boss, the difficulty, kill or wipe and how much of the encounter was left, and two links to Warcraft Logs: the fight and its deaths, to check the analysis by hand. Claude gets the whole fight: phases, each player's role, numbers and cooldown use, the first five deaths with their death recap and only who, when and from what for the deaths after them, damage taken from each enemy ability, enemy casts and debuffs, who interrupted which enemy and when, the casts nobody interrupted, and dispels. Damage and debuffs that hit the whole raid come in short, with only the players hit far more often than the rest, since every player's share of them costs tokens and tells nothing. Once a pull is lost, the raid leader almost always calls the wipe and the raid lets itself die: Claude finds that call and doesn't count the deaths after it as mistakes. It answers in Russian, in Markdown, in at most about 1,500 characters, so the answer fits in one Discord message, always in three sections:

- **Причина вайпа**: the root cause of the wipe, what made the raid leader call it: the player who failed a mechanic, took avoidable damage, or made the raid take it, named rather than the raid, with what they did, when, and what it led to. On a kill, **Ближе всего к вайпу**: the failure that came closest to a wipe.
- **Провалы механик**: each mechanic handled wrong, with who handled it wrong and when.
- **Избегаемый урон**: each avoidable ability, with who took it and how many hits, the most first. Before posting, the bot checks the Markdown and converts what Discord can't show: tables become code blocks, and level 4–6 headings become bold lines. If an answer is ever longer than one message, it's split into several.

Everything the bot posts in Discord is in Russian. Questions can be in Russian or English.

Only one `/check` runs at a time. If you run it while another one is running, the bot says so in the channel and starts yours as soon as the earlier one finishes. Several waiting checks run in the order they were sent.

### Watching a report during a raid

To get an analysis of every pull without typing `/check` each time, log the raid with Warcraft Logs' live logging and give the bot the report's link:

```
/watch https://www.warcraftlogs.com/reports/AvjhRcfJtkYx27Za
```

The bot replies that it is watching the report. Boss pulls already in the report are skipped, and trash pulls are never analyzed. Every boss pull added to the report from then on is analyzed and posted in the channel under a line with the boss, the difficulty, the pull number (counted per boss and difficulty), kill or wipe, how much of the encounter was left, and links to the fight and its deaths. Each analyzed pull is summed up in short: how far it got and its first five deaths. The summaries of the last 10 pulls of the same boss on the same difficulty go to Claude with the next pull, so it can say when a problem repeats, such as the same player dying first again. The bot checks the report every 30 seconds, and a pull is analyzed once it has ended and two checks in a row find it unchanged, so that a pull still going or still being uploaded isn't analyzed half-done. If Discord refuses one pull's analysis, the bot logs it and keeps watching. The analysis is posted about a minute after the pull reaches Warcraft Logs, plus the time the analysis takes. A watched pull and a `/check` take turns like two checks. Each analyzed pull costs as much as a `/check`.

Type `/stop` to stop watching. If a pull's analysis is running at that moment, it is cancelled. The bot watches one report at a time: `/watch` with another report stops watching the first. If the report can't be read for 10 minutes, or becomes private, the bot says in the channel that it stopped watching.

Type `/stats` for statistics over the pulls analyzed in the report watched last, during the raid or after `/stop`. They need no AI, so they cost nothing:

- each boss and difficulty: pulls, kills, and the best wipe with how much of the encounter was left and its phase;
- who died first in a pull most often;
- who was most often among a pull's first five deaths;
- which abilities killed those players most often;
- how often each dispellable debuff was dispelled, out of how often it went on players. This counts the whole pull, the wipe included.

The bot keeps the summaries in memory: restarting it loses them. `/watch` of the same report again goes on with the summaries it has.

Claude compares each pull of a boss with kills of it by other raids, listed in `REFERENCE_KILLS` in [`constants.py`](src/whowipedus/constants.py). It sees which enemy abilities only your pull had, which usually punish a failed mechanic, which raid cooldowns the kills used at the time your raid died, who took an ability far more often than anyone in the kills, and how much the kills dispelled. Many bosses run on a fixed timeline, so the times match within a few seconds whatever the players. Add two or three public kills of each boss you progress on.

A boss can also have notes, in `BOSS_NOTES` in [`constants.py`](src/whowipedus/constants.py): what its abilities do, which damage nobody can avoid, which only tanks take, and whom each failure points at. Claude doesn't know a boss newer than its training, and without notes it can't tell an avoidable ability from raid damage, or a failure from something that happens in every kill. Mythic Ula'tek has notes, written from the encounter journal, the Method and LFCarry guides and the three reference kills: who carried which egg and who touched, what hatched a Viper, who snapped Grasping Fangs late, which adds were loose, and the fixed timeline. Notes are added only for their boss and difficulty. Check each line against the reference kills before adding one: a Boiling Venom cast, for example, looks like an enrage, but every kill's Rawlings cast it as they spawn.

The cooldowns Claude checks (raid cooldowns, externals, personal defensives, healthstones and health potions, battle res and Bloodlust, combat and mana potions) are a fixed list of English ability names in [`cooldowns.py`](src/whowipedus/warcraftlogs/cooldowns.py). Add abilities there, and the new potions each expansion. Warcraft Logs' own potion and healthstone counts stay at 0, so they are counted by their casts, and a potion drunk before the pull doesn't show. A channeled cooldown, such as Divine Hymn or Tranquility, counts once, not once per tick. A link without `fight=` means the last fight in the report.

To check fetching and analysis without Discord, run one fight from the terminal. It prints the fight's link and the same analysis the bot would post:

```sh
uv run --env-file .env whowipedus check "https://www.warcraftlogs.com/reports/<code>?fight=<N>"
uv run --env-file .env whowipedus check "<link>" --question "Why did the tanks die?"
```

To see exactly what Claude would get about a fight, without running Claude, print the prompt. It uses only the Warcraft Logs API: 16 points of its limit for the fight, and 16 for each reference kill of its boss:

```sh
uv run --env-file .env whowipedus prompt "<link>"
```

## Setup

```sh
uv sync --all-extras          # or only what you use, e.g. --extra discord
cp .env.example .env          # then fill it in, as below
```

### Warcraft Logs

Create an API client at https://www.warcraftlogs.com/api/clients/ and put its ID and secret in `.env` as `WCL_CLIENT_ID` and `WCL_CLIENT_SECRET`.

### Claude Code

The default analyzer, `claude_terminal`, runs the Claude Code CLI on the machine that runs the bot, on that person's own Claude Code login. Install Claude Code (`curl -fsSL https://claude.ai/install.sh | bash`) and run `claude` once to log in.

Each check uses Claude Opus 5.5 at medium effort, with prompt caching off, whatever model you pick in Claude Code itself. That costs about $0.14 at API prices and takes about 25 seconds. On fights we tested, the answers matched Claude Code's default settings, which cost about $0.37 and took 85 seconds. `MODEL` and `EFFORT` in `src/whowipedus/analyzers/claude_terminal.py` set this.

A Claude Code login is for its owner's own use, so only you should run `/check` and `/watch`: step 7 below sets that up. For other people to run them, the project needs API access from your organization and the `claude` analyzer, which is not implemented yet.

### Discord bot

The bot only uses a slash command, so it needs no privileged intents and only two permissions. To add it to a server, you need the **Manage Server** permission there.

1. **Create the application.** Open the [Discord Developer Portal](https://discord.com/developers/applications) and create a new application. Its name is the bot's name in Discord, for example `whowipedus`. On **General Information**, copy the **Application ID** for step 4.
2. **Get the token.** Open **Bot**, click **Reset Token** and put the token in `.env` as `DISCORD_TOKEN`. Discord shows it only once. If you lose it, reset it again, and the old token stops working. Anyone with the token controls the bot, so never commit or share it (`.env` is git-ignored).
3. **Set the bot's options.**
   - On **Bot**, leave the three **Privileged Gateway Intents** off. The bot doesn't use them.
   - On **Bot**, turn **Public Bot** off, so that only you can add the bot to a server. If the portal won't save that, set **Installation → Install Link** to **None**, save, and try again.
   - On **Installation**, under **Installation Contexts**, keep **Guild Install** and untick **User Install**. The bot only works in a server channel.
4. **Add the bot to your server.** Open this link in a browser where you're logged in to Discord, with your Application ID in place of `<APPLICATION_ID>`:

   ```
   https://discord.com/oauth2/authorize?client_id=<APPLICATION_ID>&scope=bot+applications.commands&permissions=3072
   ```

   Choose your server and authorize. The `bot` and `applications.commands` scopes let the bot join the server and register `/check`. `permissions=3072` gives it **View Channels** and **Send Messages**. The bot appears in the member list, offline until you start it.
5. **Choose the channel.** Pick or create the text channel where `/check` will work, for example `#wipes`.
   - If the channel is private, add the bot to it: **Edit Channel → Permissions**, add the bot, and allow **View Channel** and **Send Messages**.
   - Copy the channel's ID: turn on **User Settings → Advanced → Developer Mode**, then right-click the channel and choose **Copy Channel ID**. Put it in `.env` as `DISCORD_CHANNEL_ID`.
6. **Start the bot** with `uv run --env-file .env whowipedus`. The bot goes online and registers `/check`, `/watch`, `/stop` and `/stats` on the channel's server. The commands are available right away; if you don't see them, restart the Discord app.
7. **Allow only yourself to run the bot's commands.** In Discord, open **Server Settings → Integrations** and click **Manage** next to the bot. Deny `@everyone` and allow yourself: that covers all four commands. You can also deny **All Channels** and allow only the bot's channel. Members with the **Administrator** permission can run every command whatever this page says, so keep them in mind too.
8. **Try it.** In the channel, type `/check`, a space and a fight link, for example `/check https://www.warcraftlogs.com/reports/<code>?fight=<N>`, then press Enter.
   - The bot shows that it is thinking, and posts the analysis after about a minute.
   - A long analysis comes as several messages, because Discord allows 2000 characters per message.
   - `/check`, `/watch`, `/stop` or `/stats` in any other channel gets a private reply that points to the right one.

#### If something goes wrong

| What you see | What to do |
|---|---|
| `No channel configured` at start | `DISCORD_TOKEN` is empty in `.env` (step 2). |
| `Improper token has been passed` at start | The token is wrong or was reset: reset it on **Bot** and copy it again. |
| `DISCORD_CHANNEL_ID must be the numeric ID of the channel where /check works.` | Copy the ID again with Developer Mode (step 5). It's a long number, not the channel's name. |
| `DISCORD_CHANNEL_ID must be a channel on a server, not a DM.` | Use the ID of a channel on your server. |
| `Missing Access` or `Unknown Channel` at start | The bot isn't in the server, or can't see the channel. Redo step 4, check the channel ID, and for a private channel add the bot to it (step 5). |
| `/check`, `/watch`, `/stop` or `/stats` doesn't appear | Check that the bot started without errors and that the link in step 4 had `applications.commands` (open it again if not). Check that **Integrations** allows you (step 7). Then restart the Discord app. |
| "The application did not respond" | The bot isn't running. Check its console or `whowipedus.log`. |
| "Не получилось разобрать бой." | The analysis failed. `whowipedus.log` has the details, and `whowipedus check <link>` in a terminal shows the error directly. |

### Running

Logs go to the console and to `whowipedus.log` in the directory you start from (rotated at 10 MiB, 5 backups kept). Set `LOG_FILE` and `LOG_LEVEL` to change that.

At the default level, `INFO`, the log has everything that passes through Discord and the analyzer:

- every `/check`, `/watch`, `/stop` and `/stats`: who ran it, in which channel, the link and the question;
- every new boss pull a watch finds, and when a watch stops;
- every reply the bot posts, in full, including private hints and rejected links;
- the full prompt sent to the analyzer, including the fight data, and its full answer;
- what each Claude Code run used: time, turns, tokens per model, and its cost estimate. On a Claude Code login, the cost is an API-price estimate, not a bill.

So the log holds Discord user names and fight data. Keep it private, or set `LOG_LEVEL=WARNING` to log only problems.

```sh
uv run --env-file .env whowipedus                 # the bot
uv run --env-file .env whowipedus check <link>    # one fight, printed in the terminal
uv run --env-file .env whowipedus prompt <link>   # the prompt Claude would get, without Claude
uv run --env-file .env wcl-fetch <report-code> [--fight N]   # the fight as fetched, as JSON
```

## Checks

```sh
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run lint-imports
```
