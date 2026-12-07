"""Pull summaries: what a pull came to, which earlier pulls go with the next one, and /stats.

A watch keeps a summary of each pull it analyzed. The summaries of the same boss go into the
next pull's prompt, so the analyzer can tell a problem that repeats. /stats counts them all up
with no analyzer: who died first, who was among the first deaths, what killed them.
"""

from collections import Counter
from collections.abc import Iterable, Sequence

from whowipedus.constants import MAX_PREVIOUS_PULLS, STATS_TOP
from whowipedus.schemas.logs import BriefDeath, Fight, FightData
from whowipedus.schemas.pulls import PullSummary


def summarize_pull(data: FightData, pull: int | None) -> PullSummary:
    fight = data.fight
    return PullSummary(
        fight_id=fight.id,
        encounter_id=fight.encounter_id,
        boss=fight.name,
        difficulty=fight.difficulty,
        pull=pull,
        kill=fight.kill,
        duration=fight.duration,
        fight_left=fight.boss_hp_left if fight.fight_left is None else fight.fight_left,
        phase=fight.phases[-1].name if fight.phases else None,
        first_deaths=tuple(
            BriefDeath(death.player, death.time, death.killing_ability) for death in data.deaths
        ),
        deaths=len(data.deaths) + len(data.later_deaths),
    )


def same_boss(pulls: Iterable[PullSummary], fight: Fight) -> tuple[PullSummary, ...]:
    """The last MAX_PREVIOUS_PULLS pulls of the fight's boss on its difficulty, oldest first."""
    same = [
        pull
        for pull in pulls
        if pull.encounter_id == fight.encounter_id
        and pull.difficulty == fight.difficulty
        and pull.fight_id != fight.id
    ]
    return tuple(same[-MAX_PREVIOUS_PULLS:])


def pull_stats(code: str, pulls: Sequence[PullSummary]) -> str:
    """Statistics over a report's analyzed pulls, as Markdown in Russian. Implements PullStats."""
    title = f"## Статистика по отчёту {code}"
    if not pulls:
        return f"{title}\n\nПока нет разобранных пуллов."
    first = Counter(pull.first_deaths[0].player for pull in pulls if pull.first_deaths)
    among_first = Counter(death.player for pull in pulls for death in pull.first_deaths)
    killers = Counter(
        death.killing_ability or "неизвестно" for pull in pulls for death in pull.first_deaths
    )
    sections = [
        f"{title}\n\nРазобрано пуллов: {len(pulls)}.",
        "**Боссы**\n" + "\n".join(_boss_lines(pulls)),
    ]
    if first:
        with_deaths = sum(1 for pull in pulls if pull.first_deaths)
        sections += [
            f"**Умирали первыми** (пуллов со смертями: {with_deaths})\n" + _top_lines(first),
            "**Чаще всех среди первых смертей пулла**\n" + _top_lines(among_first),
            "**Чаще всего убивало первых**\n" + _top_lines(killers),
        ]
    return "\n\n".join(sections)


def _boss_lines(pulls: Sequence[PullSummary]) -> list[str]:
    """One line per boss and difficulty, in the order they were first pulled."""
    by_boss: dict[tuple[str, str | None], list[PullSummary]] = {}
    for pull in pulls:
        by_boss.setdefault((pull.boss, pull.difficulty), []).append(pull)
    return [_boss_line(boss, difficulty, same) for (boss, difficulty), same in by_boss.items()]


def _boss_line(boss: str, difficulty: str | None, pulls: Sequence[PullSummary]) -> str:
    name = boss if difficulty is None else f"{boss} ({difficulty})"
    kills = sum(1 for pull in pulls if pull.kill)
    line = f"- {name}: пуллов {len(pulls)}, килов {kills}"
    wipes = [pull for pull in pulls if not pull.kill and pull.fight_left is not None]
    if wipes:
        best = min(wipes, key=lambda pull: pull.fight_left or 0.0)
        phase = "" if best.phase is None else f", {best.phase}"
        line += f", лучший вайп на {best.fight_left:.1f}%{phase}"
    return line


def _top_lines(counts: Counter[str]) -> str:
    return "\n".join(f"- {name}: {count}" for name, count in counts.most_common(STATS_TOP))
