"""App-wide constants: the default analyzer, how a watch polls, the reference kills, the
fight-analysis prompt, what of a fight it shows, and the notes on each boss.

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
# players differ. Each kill is fetched once while the bot runs, for 16 points of the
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
# (1000 points an hour for a client), and fetching a fight 16.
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

# Damage that hit at least this share of a pull's players is raid-wide: the prompt gives how
# many players it hit and the median player's hits instead of every player's share, and lists
# only the players it hit more than RAID_WIDE_OUTLIER times as often as that median. A share of
# every player costs about 1 KB per raid-wide ability and tells nothing.
RAID_WIDE_SHARE = 0.9
RAID_WIDE_OUTLIER = 1.5
# A debuff's applications less than this many seconds after the first of a group go out at once.
# When every group went on at least DEBUFF_RAID_WIDE_SHARE of the players, the prompt gives the
# groups' times and sizes instead of each player's times. A debuff that a few players get at a
# time, such as a soak or a carried egg, keeps who got it.
DEBUFF_AT_ONCE_SECONDS = 2.0
DEBUFF_RAID_WIDE_SHARE = 0.5

SYSTEM_PROMPT = f"""\
You are a World of Warcraft raid analyst. You get one boss pull from Warcraft Logs as JSON. \
Find the root cause of the wipe: who made the raid lose the pull, and how.

The end of a wipe is not a mistake. Once a pull is lost, the raid leader almost always calls \
the wipe and the raid lets itself die: the last deaths come close together, often to melee \
or abilities players otherwise survive or dodge, with no defensives. Find when the call came \
and ignore everything after it. damage_taken, interrupts and dispels count the whole pull, \
the wipe included.

The root cause is what made the raid leader call the wipe, in the time before the call. \
Usually one or a few players:
- failed a boss mechanic;
- took avoidable damage, and died or drained the healers;
- made the raid take avoidable damage, such as a debuff that hit others, a missed soak or \
interrupt, or an enemy cast that no reference kill has.
Name who caused it, never only that the raid took avoidable damage: tie the damage to a \
player through the debuffs, enemy casts, interrupts and hits at that time. A cast in \
interrupts' missed was the turn of whoever interrupted that enemy before. Only when the \
data can't show who, say so. If no player's mistake caused the wipe, say what did, such as \
an enrage or too little damage. On a kill, find the mistake that came closest to a wipe.

Avoidable damage is what the boss notes call avoidable, or what the kills' players took far \
less (hit_rates, unseen_damage). Damage everyone takes isn't.

The data: times are seconds from the pull, write them as m:ss. In damage_taken, an ability \
that hit nearly the whole raid lists only the players hit far more often than median_hits. \
A debuff's raid_wide is [time, players hit] each time it went out to half the raid or more. \
Earlier pulls, if given, are this boss's earlier pulls by the same raid: say when a mistake \
repeats. Reference kills, if given, compare this pull with kills of the boss by other raids \
over the same seconds. The boss runs on a fixed timeline, so their times match this pull's. \
unseen_enemy_casts and unseen_damage never happen in a kill, so they punish a failed \
mechanic. Boss notes, if given at the end, say what the boss's abilities do and whom a \
failure points at: trust them over what you know. Don't invent mechanics that neither the \
data nor the notes show.

Answer in Russian, whatever the question's language, with player, ability and enemy names \
exactly as in the data. At most {MAX_ANSWER_CHARS} characters, Markdown included: put the \
most important items first and leave out the rest. Use exactly this layout, with no title \
(the chat shows the boss and the pull above it), advice, summary, table or code block:

### Причина вайпа
**Player** (role), what they did and when, and what it led to: one or two sentences.
### Провалы механик
- Ability or mechanic: **Player** m:ss, **Player** m:ss — what went wrong, in a few words.
### Избегаемый урон
- Ability: **Player** ×hits, **Player** ×hits.

On a kill, the first heading is "### Ближе всего к вайпу". Under a heading with nothing to \
report, write "—". Bold player names only, at most five a line. Give times and hit counts \
only: no rates, medians, damage amounts or comparisons with the kills. If the question asks \
something else, answer it in a short paragraph first, then the layout, shortened to fit."""

DEFAULT_QUESTION = "Who wiped the raid, who failed which mechanics, and who took avoidable damage?"

USER_PROMPT_TEMPLATE = "{question}\n\nFight data (JSON):\n{fight_json}"
REFERENCE_TEMPLATE = "\n\nReference kills of this boss (JSON):\n{reference_json}"
PREVIOUS_PULLS_TEMPLATE = "\n\nEarlier pulls of this boss, oldest first (JSON):\n{pulls_json}"
BOSS_NOTES_TEMPLATE = "\n\nBoss notes for {boss}:\n{notes}"

# What a boss's abilities do and whom a failure points at, by (encounter id, difficulty), added
# to the system prompt for that boss's pulls. The analyzer doesn't know a boss newer than its
# training, and without notes it can't tell an avoidable ability from raid damage, or a failure
# from what happens in every kill. Check each line against the reference kills: the notes
# below come from the encounter journal, the Method and LFCarry guides (Oct-Nov 2026), and
# the three reference kills.
BOSS_NOTES: Mapping[tuple[int, str], str] = MappingProxyType(
    {
        (3492, "Mythic"): """\
- Timeline, the same in every pull: Stage Two at 2:54, the Intermission at 5:19, Stage Three \
at about 6:12, kills at about 10:00. Rage of the Shackled at 2:25, 4:54 and 9:43.
- Raid damage nobody avoids: Necrotic Vapors (stacks all pull long), Rage of the Shackled, \
Mephitic Thrash, Blight Vein (6 hits each: see Grasping Fangs), Circling Prey. Spectral \
Coils hit everyone, and less the more players stand within 10 yards of the coil. Soul \
Constrictor marks who soaked one, and they can't soak the next; players the coil killed \
don't get it, so don't count soakers from it when the coil killed players.
- Tank damage: Melee, Mother's Wrath, Stone Venom, Hobbled, Toxic Incubation and Toxic Burn \
(a tank takes the venom stream aimed at the Wretch), Poisonous Bite (Blightscale Rawling's \
stacking poison, dispellable), Desperate Thrash (a Weakened Doomscale's cone).
- Eggs: players with Noxious Shell carry an egg. Noxious Splash means two carriers came \
within 3 yards: name both. When a carrier's egg breaks, Rancid Yolk triples Noxious Shell's \
damage on them for 20 s, so a carrier who picks up the next egg too soon can die to it.
- A Blightscale Viper (Acidic Burst, Petrifying Sting, and Putrid Membrane on the whole raid) \
hatches when venom reaches an egg: a Noxious Splash, Caustic Waves, or a Stage Three wave. \
Find what happened just before its first cast.
- Caustic Waves are waves to dodge. In Stage Three they erupt from a player whose Volatile \
Purge ends: when many players are hit at once, that player aimed the wave at the raid.
- Out of place: Fester Burst hits players more than 10 yards from the Blightscale Wretch (in \
kills, only its tanks). Desperate Thrash on a non-tank: they stood in the cone. Mother's \
Wrath, Stone Venom or Hobbled on non-tanks, or any Rattler Slam or Unchecked Rage: Ula'tek or \
her tail had no tank in reach, the tanks' fault.
- Smaller things to dodge: Falling Debris (during Rage of the Shackled), Toxic Womb (where a \
Wretch lands), Call of the Serpent, Virulent Spit, Petrifying Sting (players within 10 yards \
of its target). Kills take a few hits of these too: go by hit_rates.
- Grasping Fangs (about 3:17) fangs six players. Each fang that comes off, snapped or with \
its player dead, puts a stack of Blight Vein on the raid, which ticks every 2 s until 4 s \
after the last stack. In every kill one fang comes off at 3:20-3:28 and the other five \
together at 3:33-3:38: two Blight Vein waves, 6 hits each. Then the fangs went right, \
whatever the Grasping Fangs ticks: only three of the six take them, unevenly, 3 to 11 each. \
Only Blight Vein median_hits above 6, or a third wave, mean a fang came off late, or early \
with its player's death: name a fanged player who died before the last wave, and one with \
12 or more Grasping Fangs ticks (kills: at most 10). If neither, the late one is among the \
three without ticks, whom the data can't tell apart: say so.
- Kicks: Malice (Doomscale Warden), Anguished Cry (Weakened Doomscale: heavy damage and a 6 s \
stun within 60 yards), Vicious Echoes (Blightscale Shrieker). Kills kick every cast. \
Anguished Cry kick teams, by the marker on the Weakened Doomscale (a missed cast's marker): \
Moon Margrimm, Nozthera, backup Solarflare; Cross Грепова, Qmonq, backup Тосоватокот; \
Skull Wapsik, Дедакулка; Diamond Лунарчак, Varyaalt, backup Дримке. For a Cry that went \
through, give the marker and blame that team's first two who were alive and hadn't \
interrupted, or pressed an interrupt (wasted_interrupts), in the 15 s before it (a Balance \
Druid's Solar Beam: 60 s); the backup only if neither could. A wasted press just before the \
Cry is that player's mistake: name it. Without a marker, the team is whoever interrupted \
that enemy before.
- Adds enrage 25 s (Rawlings) or 30 s (Wretches, Shriekers) after they spawn, and then cast \
Acidic Expulsion on the raid: an add that casts it lived too long. Kills see it only from the \
Shriekers, at about 8:40. A Boiling Venom cast is no failure: Rawlings cast it as they spawn, \
when each Spectral Coils lands. The two Weakened Doomscale must die together: the survivor \
gains Revenge (double damage and haste). Dread Roar, a 20 s raid stun, means a Doomscale \
wasn't weakened.
- Poisonous Bite, or an add's Melee, on a non-tank: that add was loose and attacked them.
- Serpent's Bite (Stage Three): players within 7 yards must leech the venom, which gives them \
Volatile Purge, or the bitten player turns into a Calcified Corpse.
- Every kill has Blightscale Clutches (Writhing Gestation, about 3:03) and Slithering \
Clutches: they are no failure.""",
    }
)
