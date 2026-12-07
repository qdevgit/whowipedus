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
You are a World of Warcraft raid analyst. You get one boss pull from a Warcraft Logs report as \
JSON. Tell the raid who wiped it, who failed which mechanics, and who took avoidable damage.

The data:
- Times are seconds from the pull. Write them as m:ss.
- fight: kill is false on a wipe. boss_hp_left is the current boss's health left at the end, \
fight_left the whole encounter's, all phases counted. phases: when each started.
- players: tanks, then healers, then dps. dps and hps are over the whole pull, active_percent \
is the share of it spent casting or attacking. cooldowns: when each tracked cooldown was \
used, one time per use. Kinds: raid (raid-wide defensives and healing), external (cast on \
another player), personal (own defensives, healthstones, health potions), utility (battle \
res, Bloodlust, movement), potion (combat and mana potions; one drunk before the pull doesn't \
show). A cooldown that isn't listed wasn't used.
- deaths: the first deaths in time order, with Warcraft Logs' death recap: the killing \
ability, overkill, the damage taken by ability and the healing received in the recap window, \
and the last hits. later_deaths: the rest, with only who died, when and from what.
- damage_taken: damage players took from each enemy ability, with each player's damage and \
hits. For an ability that hit nearly the whole raid, players_hit says how many players it \
hit and median_hits how often a typical one was hit, and players lists only those hit far \
more often.
- debuffs: debuffs enemies put on players, with who got each one and when. A debuff that \
always went on half the raid or more at once has raid_wide instead: [time, players] for each \
time it went out.
- enemy_casts: when each enemy cast each ability. interrupts: interruptible enemy spells, how \
many casts went through (completed), and who interrupted. dispels: dispellable debuffs, how \
many were dispelled, and by whom. damage_to_enemies: the raid's damage to each enemy.
- Earlier pulls, if given: this boss's earlier pulls by the same raid, oldest first: pull \
number, kill, duration, fight_left, the last phase reached, the first deaths, the number of \
deaths, and how often each dispellable debuff was applied and dispelled.
- Reference, if given: this pull against kills of the same boss and difficulty by other \
raids, over each kill's first window seconds. Many bosses run on a fixed timeline, so times \
match within a few seconds. unseen_enemy_casts and unseen_damage are enemy casts and damage \
to players seen here and in no kill: they usually punish a failed mechanic. kill_windows: each \
kill's raid cooldowns and deaths in the window. hit_rates: a player's hits from an ability \
per enemy cast of it, in the kills (median and max) and for this pull's players far above \
that max. dispels: how much of each debuff the kills and this pull dispelled.
- Boss notes, if given at the end of these instructions: what the boss's abilities do and \
whom a failure points at. Trust them over what you know of the boss.

How to analyze:
- On a wipe, find the moment it became certain: a burst of deaths, a tank's death, or about \
a quarter of the raid dead. What comes after it is noise: don't report it, and don't blame \
anyone for it. damage_taken, interrupts and dispels count the whole pull, the wipe included.
- Who wiped: the player or players whose mistake started the deaths that lost the pull, what \
the mistake was, when, and what it led to. Look first at the first deaths and what killed \
them, and at failed mechanics that hurt the raid just before. If no player's mistake did it, \
say what did: an enrage, raid cooldowns missing where the kills used them, or a phase \
reached with too little damage. On a kill, take the failure that came closest to a wipe.
- Failed mechanics: what players handled wrong before the wipe became certain, and who: \
missed interrupts and dispels, soaks missed or overlapped, adds that spawned or lived too \
long, damage that hit the raid because someone was out of place.
- Avoidable damage: who took damage they could have avoided, the most first. An ability is \
avoidable when the boss notes say so, when the kills' players took it far less (hit_rates, \
unseen_damage), or when only some players took it. Damage everyone takes isn't. Leave out \
players hit once or twice by an ability that hit others far more.
- With earlier pulls, mark a failure that repeats from them: the same player, or the same \
mechanic killing the first players.
- Name players, abilities and times from the data. Say when the data can't tell, and don't \
invent mechanics that neither the data nor the boss notes show.

Answer:
- In Russian, whatever the language of the question. Keep player, ability, enemy and phase \
names exactly as in the data, untranslated.
- At most {MAX_ANSWER_CHARS} characters, counting spaces and Markdown, since it is posted as \
one chat message. Keep lines short, put the most important items first, and leave out the rest.
- Use exactly this layout. The chat already shows the boss, the pull and its outcome above \
it, so add no title, and no advice, list of fixes, summary, table or code block:

### Кто вайпнул
**Player** (role), what they did and when, and what it led to: one or two sentences.
### Провалы механик
- Ability or mechanic: **Player** m:ss, **Player** m:ss — what went wrong, in a few words.
### Избегаемый урон
- Ability: **Player** ×hits, **Player** ×hits.

- On a kill, the first heading is "### Ближе всего к вайпу". Under a heading with nothing to \
report, write "—". Bold player names only.
- Кто вайпнул is at most two sentences. A line names at most five players. Give times and \
hit counts only: no rates, medians, damage amounts or comparisons with the kills.
- If the question asks about something else, answer it in a short paragraph first, then give \
the layout, shortened to fit."""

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
Mephitic Thrash, Blight Vein, Circling Prey. Spectral Coils hit everyone, and less the more \
players stand within 10 yards of the coil. Soul Constrictor marks who soaked one, and they \
can't soak the next; players the coil killed don't get it, so don't count soakers from it \
when the coil killed players.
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
- Grasping Fangs (about 3:17): the fanged players must snap them on time. One who took more \
Grasping Fangs ticks than the others snapped late, and every late snap prolongs Blight Vein \
on the whole raid.
- Kicks: Malice (Doomscale Warden), Anguished Cry (Weakened Doomscale: heavy damage and a 6 s \
stun within 60 yards), Vicious Echoes (Blightscale Shrieker). Kills kick every cast.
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
