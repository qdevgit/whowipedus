import json
from dataclasses import replace

from whowipedus.constants import BOSS_NOTES, SYSTEM_PROMPT
from whowipedus.core.prompts import build_prompt, fight_view
from whowipedus.schemas.logs import (
    AbilityDamage,
    Debuff,
    Fight,
    FightData,
    Player,
    PlayerDamage,
    PlayerTimes,
)

FIGHT = Fight(
    id=4,
    encounter_id=3492,
    name="Ula'tek",
    zone=None,
    difficulty="Mythic",
    size=10,
    kill=False,
    duration=100.0,
    boss_hp_left=None,
    fight_left=80.0,
    average_item_level=None,
    phases=(),
)
NAMES = ("Wapsik", "Лунарчак", "Кейджа", "Shö", "Qmonq", "Margrimm", "Nozthera", "Дримке")
PLAYERS = tuple(Player(name, "Priest", None, "dps", 0, 0, None, ()) for name in (*NAMES, "A", "B"))


def fight_data(**parts: object) -> FightData:
    empty = FightData("abc123", FIGHT, PLAYERS, (), (), (), (), (), (), (), ())
    return replace(empty, **parts)  # type: ignore[arg-type]


def damage(ability: str, *hits: tuple[str, int]) -> AbilityDamage:
    players = tuple(PlayerDamage(name, 1000 * count, count) for name, count in hits)
    return AbilityDamage(ability, "Ula'tek", sum(p.amount for p in players), 0, players)


def test_damage_to_the_whole_raid_lists_only_the_players_hit_far_more_than_most() -> None:
    everyone = [(name, 6) for name in NAMES] + [("A", 9), ("B", 13)]
    data = fight_data(damage_taken=(damage("Mephitic Thrash", *everyone),))

    (view,) = fight_view(data)["damage_taken"]

    assert (view["players_hit"], view["median_hits"]) == (10, 6)
    assert view["players"] == [{"player": "B", "amount": 13_000, "hits": 13}]


def test_damage_to_some_players_lists_every_one_of_them() -> None:
    hits = [(name, 1) for name in NAMES]  # 8 of 10 players
    data = fight_data(damage_taken=(damage("Caustic Waves", ("Wapsik", 47), *hits[1:]),))

    (view,) = fight_view(data)["damage_taken"]

    assert "players_hit" not in view
    assert len(view["players"]) == 8


def test_a_debuff_on_the_whole_raid_at_once_lists_each_time_and_how_many_got_it() -> None:
    targets = [PlayerTimes(name, (48.9, 105.9)) for name in NAMES]
    late = [PlayerTimes("A", (49.5, 106.1))]  # the same casts, a little later
    data = fight_data(debuffs=(Debuff("Mephitic Thrash", (*targets, *late)),))

    assert fight_view(data)["debuffs"] == [
        {"ability": "Mephitic Thrash", "raid_wide": [[48.9, 9], [105.9, 9]]}
    ]


def test_a_debuff_a_few_players_get_at_a_time_keeps_who_got_it() -> None:
    carriers = tuple(PlayerTimes(name, (20.0 + n, 95.0 + n)) for n, name in enumerate(NAMES))
    soaks = tuple(PlayerTimes(name, (40.5,)) for name in NAMES[:4])
    data = fight_data(
        debuffs=(Debuff("Noxious Shell", carriers), Debuff("Soul Constrictor", soaks))
    )

    shell, soak = fight_view(data)["debuffs"]

    assert shell["targets"][0] == {"player": "Wapsik", "times": (20.0, 95.0)}
    assert [target["player"] for target in soak["targets"]] == list(NAMES[:4])


def test_leaves_out_the_report_code() -> None:
    prompt = build_prompt(fight_data())

    assert "abc123" not in prompt.user
    _, fight_json = prompt.user.split("Fight data (JSON):\n")
    assert json.loads(fight_json)["fight"]["name"] == "Ula'tek"


def test_ends_the_system_prompt_with_the_notes_on_the_boss_and_difficulty() -> None:
    notes = {(3492, "Mythic"): "Noxious Splash means two carriers touched."}

    mythic = build_prompt(fight_data(), notes=notes)
    heroic = build_prompt(fight_data(fight=replace(FIGHT, difficulty="Heroic")), notes=notes)

    assert mythic.system == (
        SYSTEM_PROMPT + "\n\nBoss notes for Ula'tek:\nNoxious Splash means two carriers touched."
    )
    assert heroic.system == SYSTEM_PROMPT


def test_ulatek_on_mythic_has_notes() -> None:
    assert "Noxious Splash" in BOSS_NOTES[(3492, "Mythic")]
    assert "Noxious Splash" in build_prompt(fight_data()).system
