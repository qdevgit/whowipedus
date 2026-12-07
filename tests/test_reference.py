from dataclasses import replace

from whowipedus.core.reference import compare_with_kills, reference_refs
from whowipedus.schemas.logs import (
    AbilityDamage,
    BriefDeath,
    Cooldown,
    Death,
    Dispel,
    EnemyCasts,
    Fight,
    FightData,
    Player,
    PlayerDamage,
    ReportRef,
)
from whowipedus.schemas.reference import (
    DispelRate,
    HitRate,
    KillWindow,
    PlayerRate,
    TimedAbility,
)

FIGHT = Fight(
    id=4,
    encounter_id=3492,
    name="Ula'tek",
    zone=None,
    difficulty="Mythic",
    size=20,
    kill=False,
    duration=100.0,
    boss_hp_left=None,
    fight_left=80.0,
    average_item_level=None,
    phases=(),
)


def player(name: str, *cooldowns: Cooldown) -> Player:
    return Player(name, "Priest", None, "healer", None, 0, 0, 0, 0, None, cooldowns)


def damage(ability: str, *hits: tuple[str, int]) -> AbilityDamage:
    players = tuple(PlayerDamage(name, 1000 * count, count) for name, count in hits)
    return AbilityDamage(ability, "Gore Rattle", sum(p.amount for p in players), 0, players)


def fight_data(**parts: object) -> FightData:
    empty = FightData("abc123", FIGHT, (), (), (), (), (), (), (), (), ())
    return replace(empty, **parts)  # type: ignore[arg-type]


PULL = fight_data(
    enemy_casts=(
        EnemyCasts("Gore Rattle", "Caustic Waves", (38.0, 56.0)),
        EnemyCasts("Gore Rattle", "Rattler Slam", (94.7,)),
    ),
    damage_taken=(
        damage("Caustic Waves", ("Кейджа", 7), ("Wapsik", 3), ("Tank", 1)),
        damage("Rattler Slam", ("Кейджа", 1)),
        damage("Necrotic Vapors", ("Tank", 40)),
    ),
    dispels=(Dispel("Poisonous Bite", 10, 1, ()), Dispel("Hobbled", 2, 1, ())),
)

KILL = fight_data(
    report_code="kill1",
    fight=replace(FIGHT, id=38, kill=True, duration=600.0),
    players=(
        player("Icarus", Cooldown("Divine Hymn", "raid", (104.0, 322.5))),
        player(
            "Maavi",
            Cooldown("Tranquility", "raid", (42.0,)),
            Cooldown("Barkskin", "personal", (50.0,)),
        ),
    ),
    deaths=(Death("X", 90.0, "Fester Burst", None, (), 0, ()),),
    later_deaths=(BriefDeath("Y", 300.0, "Caustic Waves"),),
    enemy_casts=(EnemyCasts("Gore Rattle", "Caustic Waves", (38.0, 56.0, 69.0, 113.0)),),
    damage_taken=(
        damage("Caustic Waves", ("A", 4), ("B", 2), ("C", 1)),
        damage("Necrotic Vapors", ("D", 90)),
    ),
    dispels=(Dispel("Poisonous Bite", 32, 19, ()),),
)


def test_reference_refs_are_the_kills_of_the_boss_and_difficulty_but_the_fight_itself() -> None:
    references = {
        (3492, "Mythic"): (ReportRef("kill1", 38), ReportRef("abc123", 4)),
        (3492, "Heroic"): (ReportRef("heroic", 1),),
    }

    assert reference_refs(PULL, references) == (ReportRef("kill1", 38),)
    assert reference_refs(replace(PULL, fight=replace(FIGHT, difficulty=None)), references) == ()


def test_compare_finds_what_no_kill_sees() -> None:
    comparison = compare_with_kills(PULL, [KILL])

    assert (comparison.kills, comparison.window) == (1, 105.0)
    assert comparison.unseen_enemy_casts == (EnemyCasts("Gore Rattle", "Rattler Slam", (94.7,)),)
    assert comparison.unseen_damage == ("Rattler Slam",)


def test_compare_lists_each_kills_raid_cooldowns_and_deaths_in_the_window() -> None:
    comparison = compare_with_kills(PULL, [KILL, KILL])

    window = KillWindow(
        kill=1,
        raid_cooldowns=(TimedAbility(42.0, "Tranquility"), TimedAbility(104.0, "Divine Hymn")),
        deaths=(TimedAbility(90.0, "Fester Burst"),),
    )
    assert comparison.kill_windows == (window, replace(window, kill=2))


def test_compare_names_players_hit_far_more_often_per_cast_than_anyone_in_the_kills() -> None:
    comparison = compare_with_kills(PULL, [KILL])

    # kills: 4, 2 and 1 hits over 4 casts; the pull: 7, 3 and 1 over 2 casts. 1.5 is under 1.25
    # times the kills' highest, 1.0. No casts of Necrotic Vapors: no rate.
    assert comparison.hit_rates == (
        HitRate("Caustic Waves", 0.5, 1.0, (PlayerRate("Кейджа", 3.5), PlayerRate("Wapsik", 1.5))),
    )


def test_compare_shows_dispels_of_debuffs_the_kills_dispelled_too() -> None:
    comparison = compare_with_kills(PULL, [KILL])

    assert comparison.dispels == (DispelRate("Poisonous Bite", 32, 19, 10, 1),)
