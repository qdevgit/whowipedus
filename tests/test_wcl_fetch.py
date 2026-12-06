import pytest

from whowipedus.schemas.errors import RequestRejected
from whowipedus.schemas.logs import Actor, Death, Fight, ReportRef
from whowipedus.warcraftlogs.fetch import (
    map_deaths,
    map_fight,
    map_players,
    pick_fight,
    report_or_reject,
)

PLAYER_IDS = [1, 2]
RAW_FIGHT = {
    "id": 7,
    "encounterID": 1001,
    "name": "Test Boss",
    "difficulty": 5,
    "kill": False,
    "startTime": 1000.0,
    "endTime": 301000.0,
    "fightPercentage": 12.5,
    "friendlyPlayers": PLAYER_IDS,
}
ACTORS = [
    {"id": 1, "name": "Tankadin", "type": "Player", "subType": "Paladin"},
    {"id": 2, "name": "Frosty", "type": "Player", "subType": "Mage"},
    {"id": 3, "name": "Benchwarmer", "type": "Player", "subType": "Rogue"},
    {"id": 4, "name": "Wolf", "type": "Pet", "subType": "Pet"},
]
ABILITIES = [{"gameID": 500, "name": "Big Swing"}]


def test_report_or_reject_rejects_missing_report() -> None:
    with pytest.raises(RequestRejected, match="not found"):
        report_or_reject({"reportData": {"report": None}}, "abc123")


def test_pick_fight_by_id_or_last() -> None:
    fights = [{"id": 1}, {"id": 7}, {"id": 9}]

    assert pick_fight(fights, ReportRef("abc123", 7)) == {"id": 7}
    assert pick_fight(fights, ReportRef("abc123")) == {"id": 9}
    with pytest.raises(RequestRejected, match="Fight 8 was not found"):
        pick_fight(fights, ReportRef("abc123", 8))


def test_map_fight() -> None:
    assert map_fight(RAW_FIGHT) == Fight(
        id=7,
        encounter_id=1001,
        name="Test Boss",
        difficulty=5,
        kill=False,
        start_time=1000,
        end_time=301000,
        boss_percentage=12.5,
    )


def test_map_players_keeps_only_players_in_the_fight() -> None:
    assert map_players(ACTORS, PLAYER_IDS) == (
        Actor(id=1, name="Tankadin", type="Player", sub_type="Paladin"),
        Actor(id=2, name="Frosty", type="Player", sub_type="Mage"),
    )


def test_map_deaths_names_the_killing_ability_and_skips_other_actors() -> None:
    events = [
        {"timestamp": 121000, "type": "death", "targetID": 1, "killingAbilityGameID": 500},
        {"timestamp": 122000, "type": "death", "targetID": 4, "killingAbilityGameID": 500},
        {"timestamp": 130000, "type": "death", "targetID": 2},
    ]

    assert map_deaths(events, ABILITIES, {1, 2}) == (
        Death(actor_id=1, timestamp=121000, killing_ability="Big Swing"),
        Death(actor_id=2, timestamp=130000, killing_ability=None),
    )
