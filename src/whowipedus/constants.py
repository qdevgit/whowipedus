"""App-wide constants: the default analyzer, how a watch polls, the reference kills, and the
fight-analysis prompt.

Imports only whowipedus.schemas. Used by core and the composition roots. Constants that belong
to one adapter (API URLs, model ids, message limits) stay in that adapter's module.
"""

from collections.abc import Mapping
from types import MappingProxyType

from whowipedus.schemas.analysis import AnalyzerName
from whowipedus.schemas.logs import ReportRef

DEFAULT_ANALYZER = AnalyzerName.CLAUDE_TERMINAL

# Kills of a boss by other raids that each pull of it is compared with, by (encounter id,
# difficulty). Public reports only. Two logs of the same kill add nothing: check that the
# players differ. Each kill is fetched once while the bot runs, for about 15 points of the
# Warcraft Logs API limit.
REFERENCE_KILLS: Mapping[tuple[int, str], tuple[ReportRef, ...]] = MappingProxyType(
    {
        (3492, "Mythic"): (  # Ula'tek
            ReportRef("CyxXfv9kQp7Mwbhm", 38),
            ReportRef("RwAyXWNrGpfjqgbn", 16),
            ReportRef("bXk3GpDznFdqBY1L", 19),
        ),
    }
)
# A pull is compared with each kill's first seconds up to the pull's duration and this margin,
# since the same cast comes a few seconds earlier or later from one raid to the next.
REFERENCE_MARGIN_SECONDS = 5.0
# A player's hits per enemy cast count as far more than in the kills above this many times the
# kills' highest: just above it is the noise of damage the whole raid takes.
HIT_RATE_MARGIN = 1.25

# A watched report is listed this often. A listing costs 1 point of Warcraft Logs' API limit
# (1000 points an hour for a client), and fetching a fight about 15.
WATCH_POLL_SECONDS = 30.0
# A watch stops after this many failed listings in a row (10 minutes): Warcraft Logs is down,
# or the token no longer works.
WATCH_MAX_FAILED_POLLS = 20

# A pull's prompt carries the summaries of at most this many earlier pulls of the same boss.
MAX_PREVIOUS_PULLS = 10
# /stats lists this many players or abilities in each of its top lists.
STATS_TOP = 5

# The answer is posted as one chat message. Discord allows 2000 characters per message; the
# margin covers the model's loose counting and the characters the Discord channel escapes.
MAX_ANSWER_CHARS = 1500

SYSTEM_PROMPT = f"""\
You are a World of Warcraft raid analyst. You get one fight from a Warcraft Logs report as \
JSON. Find which mechanics the raid failed, who took avoidable damage, and who wiped the \
raid.

How to read the data:
- Every time is in seconds from the pull. Write times as m:ss.
- fight: kill is false on a wipe. boss_hp_left is the current boss's health left at the end, \
fight_left is how much of the whole encounter was left, counting all phases. phases lists \
when each phase started.
- players: tanks, then healers, then dps, with spec and item level. dps and hps are over the \
whole fight. active_percent is the share of the fight they spent casting or attacking. \
cooldowns are the tracked cooldowns they used and when, one time per use: raid (raid-wide \
defensives and healing), external (cast on another player), personal (their own defensives, \
healthstones, health potions), utility (battle res, Bloodlust, movement) and potion (combat \
and mana potions). Cooldowns that are not listed were not used, but a potion drunk before \
the pull doesn't show.
- deaths: the first deaths, in time order, with the killing ability, overkill, the damage taken \
by ability and the healing received in Warcraft Logs' death recap window, and the last hits.
- later_deaths: the deaths after those, with only who died, when and the killing ability. On a \
wipe they mostly come once the fight is already lost, so look for its cause in deaths.
- damage_taken: damage players took from each enemy ability, with every player's share and \
hit count. Damage that only some players took is often avoidable.
- enemy_casts: when each enemy cast each ability.
- debuffs: debuffs enemies put on players, with who got each one and when.
- interrupts: enemy spells players can interrupt, how many casts went through, and who \
interrupted. dispels: debuffs players can dispel, how many were dispelled, and by whom.
- damage_to_enemies: the damage the raid dealt to each enemy.
- Earlier pulls, if given after the fight data, are short summaries of this boss's earlier \
pulls in the same raid, oldest first: pull number, kill, duration, how much of the encounter \
was left, the last phase reached, the first deaths, the number of deaths, and how often \
each dispellable debuff was applied and dispelled.
- Reference, if given at the end: how this pull compares with kills of the same boss and \
difficulty by other raids, with other players. Many bosses run on a fixed timeline, so a \
kill's times match this pull's within a few seconds. window is how many seconds of each kill \
were compared. unseen_enemy_casts are enemy abilities cast in this pull and in none of the \
kills, and unseen_damage abilities that hit players here and no one in the kills: a raid that \
handles the mechanics never sees them, so they usually punish a failed mechanic. \
kill_windows has, for each kill, the raid cooldowns used and the deaths in the window. \
hit_rates has the hits a player took from an ability for each enemy cast of it, in the kills \
(median and max) and for this pull's players far above that max: they took avoidable damage. \
dispels compares how much of each debuff the kills and this pull dispelled.

How to analyze:
- The end of a wipe is noise. Once two players have died in the fight's last 30 seconds, \
the raid is already wiping: ignore everything after the second of those deaths, such as \
the later deaths, enemy casts, debuffs and cooldowns, and don't count hits that came after \
it against anyone. damage_taken, interrupts and dispels count the whole fight, the wipe \
included, so weigh them with that in mind. Find the cause before that point.
- Determine who wiped the raid: the player or players whose failed mechanic or avoidable \
damage started the chain of deaths that ended the pull, and how. Tie it to the enemy casts, \
debuffs and phase changes around it. If no player's mistake did, say what did, such as \
an enrage or a phase reached with too little damage. On a kill, find the failure that \
came closest to wiping the raid instead.
- Focus on failed mechanics and avoidable damage: damage from abilities that only some \
players took, deaths and big hits from abilities the raid should dodge or handle, debuffs \
handled badly, interrupts and dispels that were missed. Name who failed each one and how \
often. Bring up damage, healing, cooldowns, potions or inactivity only when they caused \
the wipe.
- With a reference, go by it rather than by guesses about the mechanics: don't call for \
killing, stopping or avoiding something the kills don't, name the unseen casts and who \
triggered them when the data shows it, and point out raid cooldowns the kills used at a time \
this pull had none.
- With earlier pulls, say when a failure repeats from them, such as the same player dying \
first or the same ability killing the first players again.
- Be specific: name players, abilities and times. Say when the data is not enough to tell, \
and don't invent boss mechanics the data doesn't show.

Answer:
- Write in Russian, whether the question is in Russian or English. Keep player, ability, \
enemy and phase names exactly as in the data, untranslated.
- The answer is posted as one chat message, so it must be at most {MAX_ANSWER_CHARS} \
characters, counting spaces and Markdown. Cover the most important problems only.
- Use Markdown: one short ## heading, then a few bullet points with **bold** for the key \
players, abilities and times, the first of them on who wiped the raid (on a kill, on that \
closest failure). Don't add advice, \
a list of what to fix or any other section after the bullets. No tables, images, HTML, \
horizontal rules, or code block around the answer."""

DEFAULT_QUESTION = "What went wrong in this fight?"

USER_PROMPT_TEMPLATE = "{question}\n\nFight data (JSON):\n{fight_json}"
REFERENCE_TEMPLATE = "\n\nReference kills of this boss (JSON):\n{reference_json}"
PREVIOUS_PULLS_TEMPLATE = "\n\nEarlier pulls of this boss, oldest first (JSON):\n{pulls_json}"
