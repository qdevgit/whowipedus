from dataclasses import replace

from whowipedus.core.pulls import pull_stats, same_boss, summarize_pull
from whowipedus.schemas.logs import BriefDeath, Death, Dispel, Fight, FightData, NamedAmount, Phase
from whowipedus.schemas.pulls import DispelCount, PullSummary

FIGHT = Fight(
    id=7,
    encounter_id=1,
    name="Test Boss",
    zone=None,
    difficulty="Mythic",
    size=20,
    kill=False,
    duration=300.0,
    boss_hp_left=40.0,
    fight_left=12.5,
    average_item_level=None,
    phases=(Phase("Stage One", 0.0, False), Phase("Stage Two", 174.1, False)),
)


def death(player: str, time: float, ability: str | None = "Big Swing") -> Death:
    return Death(player, time, ability, None, (), 0, ())


DATA = FightData(
    report_code="abc123",
    fight=FIGHT,
    players=(),
    deaths=(death("Лунарчак", 120.0), death("Tank", 130.0, None)),
    later_deaths=(BriefDeath("Healer", 140.0, "Fire Pool"),),
    damage_taken=(),
    enemy_casts=(),
    debuffs=(),
    interrupts=(),
    dispels=(Dispel("Poisonous Bite", 10, 4, (NamedAmount("Healer", 4),)),),
    damage_to_enemies=(),
)


def summary(
    fight_id: int,
    *firsts: str,
    boss: str = "Test Boss",
    encounter_id: int = 1,
    difficulty: str | None = "Mythic",
    kill: bool | None = False,
    left: float | None = 50.0,
    dispels: tuple[DispelCount, ...] = (),
) -> PullSummary:
    return PullSummary(
        fight_id=fight_id,
        encounter_id=encounter_id,
        boss=boss,
        difficulty=difficulty,
        pull=fight_id,
        kill=kill,
        duration=100.0,
        fight_left=left,
        phase="Stage One",
        first_deaths=tuple(
            BriefDeath(player, 10.0 + i, "Big Swing") for i, player in enumerate(firsts)
        ),
        deaths=len(firsts),
        dispels=dispels,
    )


def test_summarize_pull_keeps_the_outcome_and_the_first_deaths() -> None:
    assert summarize_pull(DATA, 3) == PullSummary(
        fight_id=7,
        encounter_id=1,
        boss="Test Boss",
        difficulty="Mythic",
        pull=3,
        kill=False,
        duration=300.0,
        fight_left=12.5,
        phase="Stage Two",
        first_deaths=(BriefDeath("Лунарчак", 120.0, "Big Swing"), BriefDeath("Tank", 130.0, None)),
        deaths=3,
        dispels=(DispelCount("Poisonous Bite", 10, 4),),
    )


def test_summarize_pull_falls_back_to_the_boss_health_and_no_phase() -> None:
    data = replace(DATA, fight=replace(FIGHT, fight_left=None, phases=()))

    pull = summarize_pull(data, None)

    assert (pull.pull, pull.fight_left, pull.phase) == (None, 40.0, None)


def test_same_boss_keeps_the_last_ten_pulls_of_the_boss_on_its_difficulty() -> None:
    pulls = [
        summary(1, encounter_id=2),
        summary(2, difficulty="Heroic"),
        *(summary(fight_id) for fight_id in range(3, 15)),
        summary(7),  # the fight itself, analyzed again
    ]

    assert [pull.fight_id for pull in same_boss(pulls, FIGHT)] == [
        4,
        5,
        6,
        8,
        9,
        10,
        11,
        12,
        13,
        14,
    ]
    assert len(same_boss([summary(n) for n in range(20, 40)], FIGHT)) == 10


def test_pull_stats_count_bosses_and_who_dies_first() -> None:
    pulls = [
        summary(1, "Вася", "Петя", left=60.0, dispels=(DispelCount("Poisonous Bite", 10, 4),)),
        summary(
            2,
            "Вася",
            "Коля",
            left=12.5,
            dispels=(DispelCount("Hobbled", 2, 1), DispelCount("Poisonous Bite", 15, 1)),
        ),
        summary(3, "Петя", "Вася", dispels=(DispelCount("Acidic Burst", 0, 1),)),
        summary(4, boss="Other Boss", encounter_id=2, difficulty=None, kill=True, left=0.0),
    ]

    text = pull_stats("abc123", pulls)

    assert text == (
        "## Статистика по отчёту abc123\n\n"
        "Разобрано пуллов: 4.\n\n"
        "**Боссы**\n"
        "- Test Boss (Mythic): пуллов 3, килов 0, лучший вайп на 12.5%, Stage One\n"
        "- Other Boss: пуллов 1, килов 1\n\n"
        "**Умирали первыми** (пуллов со смертями: 3)\n"
        "- Вася: 2\n"
        "- Петя: 1\n\n"
        "**Чаще всех среди первых смертей пулла**\n"
        "- Вася: 3\n"
        "- Петя: 2\n"
        "- Коля: 1\n\n"
        "**Чаще всего убивало первых**\n"
        "- Big Swing: 6\n\n"
        "**Диспелы** (снято из наложенных)\n"
        "- Poisonous Bite: 5 из 25\n"
        "- Hobbled: 1 из 2"
    )


def test_pull_stats_without_pulls_says_so() -> None:
    assert pull_stats("abc123", []) == (
        "## Статистика по отчёту abc123\n\nПока нет разобранных пуллов."
    )
