"""Turn fetched fight data into a provider-neutral prompt. The prompt text is in constants.

The prompt shows FightData as `fight_view` makes it: damage and debuffs that hit the whole raid
come in short, since every player's share of them costs tokens and tells nothing. FightData
itself stays whole, for the comparison with reference kills.
"""

import json
import statistics
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict
from typing import Any

from whowipedus.constants import (
    BOSS_NOTES,
    BOSS_NOTES_TEMPLATE,
    DEBUFF_AT_ONCE_SECONDS,
    DEBUFF_RAID_WIDE_SHARE,
    DEFAULT_QUESTION,
    PREVIOUS_PULLS_TEMPLATE,
    RAID_WIDE_OUTLIER,
    RAID_WIDE_SHARE,
    REFERENCE_TEMPLATE,
    SYSTEM_PROMPT,
    USER_PROMPT_TEMPLATE,
)
from whowipedus.schemas.analysis import Prompt
from whowipedus.schemas.logs import AbilityDamage, Debuff, FightData
from whowipedus.schemas.pulls import PullSummary
from whowipedus.schemas.reference import ReferenceComparison

# Earlier pulls are of the fight's own boss and difficulty, so these would only repeat it.
SAME_FOR_EVERY_PULL = frozenset({"fight_id", "encounter_id", "boss", "difficulty"})


def build_prompt(
    data: FightData,
    question: str | None = None,
    previous: Sequence[PullSummary] = (),
    reference: ReferenceComparison | None = None,
    notes: Mapping[tuple[int, str], str] = BOSS_NOTES,
) -> Prompt:
    """The prompt for one fight: the boss's notes, if it has any, end the system prompt."""
    user = USER_PROMPT_TEMPLATE.format(
        question=question or DEFAULT_QUESTION, fight_json=compact_json(fight_view(data))
    )
    if previous:
        pulls = [
            {key: value for key, value in asdict(pull).items() if key not in SAME_FOR_EVERY_PULL}
            for pull in previous
        ]
        user += PREVIOUS_PULLS_TEMPLATE.format(pulls_json=compact_json(pulls))
    if reference is not None:
        user += REFERENCE_TEMPLATE.format(reference_json=compact_json(asdict(reference)))
    system = SYSTEM_PROMPT
    fight = data.fight
    if boss_notes := notes.get((fight.encounter_id, fight.difficulty or "")):
        system += BOSS_NOTES_TEMPLATE.format(boss=fight.name, notes=boss_notes)
    return Prompt(system=system, user=user)


def fight_view(data: FightData) -> dict[str, Any]:
    """FightData as the prompt shows it, without the report code, which only links use.

    Damage that hit at least RAID_WIDE_SHARE of the players gets players_hit and median_hits,
    and lists only the players hit more than RAID_WIDE_OUTLIER times as often as that median. A
    debuff whose every application went on at least DEBUFF_RAID_WIDE_SHARE of the players at
    once gets raid_wide, [time, players] each time it went out, instead of its targets.
    """
    view = asdict(data)
    del view["report_code"]
    players = len(data.players)
    view["damage_taken"] = [_damage_view(damage, players) for damage in data.damage_taken]
    view["debuffs"] = [_debuff_view(debuff, players) for debuff in data.debuffs]
    return view


def compact_json(value: Any) -> str:
    """JSON with no spaces, and Cyrillic names as they are: \\u codes cost far more tokens."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _damage_view(damage: AbilityDamage, players: int) -> dict[str, Any]:
    view = asdict(damage)
    hit = len(damage.players)
    if not players or hit < RAID_WIDE_SHARE * players:
        return view
    median = statistics.median(player.hits for player in damage.players)
    view["players_hit"] = hit
    view["median_hits"] = round(median)
    view["players"] = [
        asdict(player) for player in damage.players if player.hits > RAID_WIDE_OUTLIER * median
    ]
    return view


def _debuff_view(debuff: Debuff, players: int) -> dict[str, Any]:
    applications = sorted(
        (time, target.player) for target in debuff.targets for time in target.times
    )
    groups = list(_at_once(applications))
    if not groups or any(len(names) < DEBUFF_RAID_WIDE_SHARE * players for _, names in groups):
        return asdict(debuff)
    return {"ability": debuff.ability, "raid_wide": [[time, len(names)] for time, names in groups]}


def _at_once(applications: Sequence[tuple[float, str]]) -> Iterator[tuple[float, set[str]]]:
    """Applications in time order, grouped with those less than DEBUFF_AT_ONCE_SECONDS after the
    group's first: each group's time and the players it went on."""
    start: float | None = None
    names: set[str] = set()
    for time, player in applications:
        if start is not None and time - start >= DEBUFF_AT_ONCE_SECONDS:
            yield start, names
            start, names = None, set()
        if start is None:
            start = time
        names.add(player)
    if start is not None:
        yield start, names
