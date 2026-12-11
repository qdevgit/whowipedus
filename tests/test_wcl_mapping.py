from whowipedus.schemas.logs import (
    AbilityDamage,
    BriefDeath,
    Cooldown,
    Death,
    Debuff,
    Dispel,
    EnemyCasts,
    Fight,
    FightListing,
    Hit,
    Interrupt,
    NamedAmount,
    Phase,
    Player,
    PlayerDamage,
    PlayerInterrupts,
    PlayerTimes,
    UninterruptedCast,
)
from whowipedus.warcraftlogs.cooldowns import (
    COOLDOWN_KINDS,
    EXTERNAL,
    PERSONAL,
    POTION,
    RAID,
    UTILITY,
)
from whowipedus.warcraftlogs.mapping.common import Json, ability_names, actor_names
from whowipedus.warcraftlogs.mapping.deaths import map_deaths
from whowipedus.warcraftlogs.mapping.events import (
    enemy_markers,
    interrupt_times,
    map_damage_taken,
    map_debuffs,
    map_enemy_casts,
)
from whowipedus.warcraftlogs.mapping.fight_data import map_fight_data
from whowipedus.warcraftlogs.mapping.fights import map_fight, map_fight_listing
from whowipedus.warcraftlogs.mapping.players import (
    cooldown_casts,
    map_players,
    wasted_interrupts,
)
from whowipedus.warcraftlogs.mapping.tables import (
    map_damage_to_enemies,
    map_dispels,
    map_interrupts,
)

START = 1_000_000.0  # the fight's start, in ms from the report's start
ACTORS = [
    {"id": 1, "name": "Tank", "type": "Player", "subType": "Paladin"},
    {"id": 2, "name": "Healer", "type": "Player", "subType": "Priest"},
    {"id": 3, "name": "Лунарчак", "type": "Player", "subType": "Druid"},
    {"id": 4, "name": "Wolf", "type": "Pet", "subType": "Pet"},
    {"id": 50, "name": "Big Boss", "type": "NPC", "subType": "Boss"},
    {"id": 51, "name": "Add", "type": "NPC", "subType": "NPC"},
]
ABILITIES = [
    {"gameID": 100, "name": "Big Swing"},
    {"gameID": 101, "name": "Fire Pool"},
    {"gameID": 102, "name": "Shield Wall"},
    {"gameID": 103, "name": "Fireball"},
    {"gameID": 104, "name": "Doom"},
]
PLAYER_IDS = {1, 2, 3}
FRIENDLY = {1, 2, 3, 4}
NAMES = actor_names(ACTORS)
ABILITY_NAMES = ability_names(ABILITIES)
RAW_FIGHT = {
    "id": 7,
    "encounterID": 1001,
    "name": "Test Boss",
    "difficulty": 5,
    "size": 20,
    "kill": False,
    "startTime": START,
    "endTime": START + 300_000,
    "fightPercentage": 39.6,
    "bossPercentage": 41.5,
    "averageItemLevel": 334.5,
    "friendlyPlayers": [1, 2, 3],
    "phaseTransitions": [{"id": 1, "startTime": START}, {"id": 2, "startTime": START + 174_100}],
}


def at(seconds: float) -> float:
    return START + seconds * 1000


def table(*entries: Json) -> Json:
    return {"data": {"entries": list(entries)}}


def test_map_fight_names_difficulty_and_phases_and_counts_from_the_pull() -> None:
    report = {
        "zone": {"name": "Abyss"},
        "phases": [
            {"encounterID": 1001, "phases": [{"id": 1, "name": "Stage One", "isIntermission": 0}]}
        ],
    }

    assert map_fight(RAW_FIGHT, report) == Fight(
        id=7,
        encounter_id=1001,
        name="Test Boss",
        zone="Abyss",
        difficulty="Mythic",
        size=20,
        kill=False,
        duration=300.0,
        boss_hp_left=41.5,
        fight_left=39.6,
        average_item_level=334.5,
        phases=(Phase("Stage One", 0.0, False), Phase("Phase 2", 174.1, False)),
    )


def test_map_fight_listing_keeps_what_tells_new_and_finished_pulls_apart() -> None:
    raw = [
        {
            "id": 7,
            "encounterID": 1001,
            "name": "Boss",
            "difficulty": 5,
            "kill": False,
            "endTime": 1_300_500,
        },
        {"id": 8, "encounterID": 1001, "name": "Boss", "difficulty": 4, "endTime": 1_500_000.5},
    ]

    assert map_fight_listing(raw) == (
        FightListing(
            id=7, encounter_id=1001, name="Boss", difficulty="Mythic", kill=False, end=1300.5
        ),
        FightListing(
            id=8, encounter_id=1001, name="Boss", difficulty="Heroic", kill=None, end=1500.0005
        ),
    )


def test_map_players_joins_roles_and_numbers_and_orders_by_role() -> None:
    tables = {
        "playerDetails": {
            "data": {
                "playerDetails": {
                    "tanks": [
                        {
                            "id": 1,
                            "specs": [{"spec": "Protection", "count": 1}],
                            "maxItemLevel": 335,
                        }
                    ],
                    "healers": [
                        {
                            "id": 2,
                            "specs": [{"spec": "Holy"}],
                            "maxItemLevel": 330,
                        }
                    ],
                }
            }
        },
        "damageDone": table(
            {"id": 1, "total": 30_000, "activeTime": 90_000},
            {"id": 2, "total": 3_000, "activeTime": 10_000},
            {"id": 3, "total": 60_000, "activeTime": 50_000},
        ),
        "healing": table({"id": 2, "total": 75_000, "overheal": 25_000, "activeTime": 100_000}),
    }
    shield_wall = (Cooldown("Shield Wall", "personal", (12.0,)),)

    players = map_players(ACTORS, PLAYER_IDS, tables, 100.0, {1: shield_wall})

    assert players == (
        Player("Tank", "Paladin", "Protection", "tank", 300, 0, 90, shield_wall),
        Player("Healer", "Priest", "Holy", "healer", 30, 750, 100, ()),
        Player("Лунарчак", "Druid", None, None, 600, 0, 50, ()),
    )


def test_cooldown_casts_keeps_listed_cooldowns_and_credits_pets_to_their_owner() -> None:
    events = [
        {"type": "cast", "sourceID": 1, "abilityGameID": 102, "timestamp": at(12)},
        {"type": "cast", "sourceID": 1, "abilityGameID": 102, "timestamp": at(95)},
        {"type": "begincast", "sourceID": 1, "abilityGameID": 102, "timestamp": at(11)},
        {"type": "cast", "sourceID": 1, "abilityGameID": 103, "timestamp": at(13)},
        {"type": "cast", "sourceID": 4, "abilityGameID": 105, "timestamp": at(20)},
        {"type": "cast", "sourceID": 50, "abilityGameID": 102, "timestamp": at(30)},
    ]
    abilities = {**ABILITY_NAMES, 105: "Roar of Sacrifice"}

    assert cooldown_casts(events, PLAYER_IDS, {4: 3}, abilities, START) == {
        1: (Cooldown("Shield Wall", "personal", (12.0, 95.0)),),
        3: (Cooldown("Roar of Sacrifice", "external", (20.0,)),),
    }


def test_cooldown_casts_counts_a_channel_and_casts_logged_together_as_one_use() -> None:
    hymn = [104.5, 104.5, 105.6, 106.7, 107.8, 108.9, 290.0, 291.1]
    events = [
        {"type": "cast", "sourceID": 2, "abilityGameID": 106, "timestamp": at(time)}
        for time in hymn
    ]
    abilities = {**ABILITY_NAMES, 106: "Divine Hymn"}

    assert cooldown_casts(events, PLAYER_IDS, {}, abilities, START) == {
        2: (Cooldown("Divine Hymn", "raid", (104.5, 290.0)),),
    }


def test_map_deaths_orders_by_time_and_keeps_only_players() -> None:
    deaths = table(
        {
            "id": 3,
            "name": "Лунарчак",
            "timestamp": at(130),
            "killingBlow": {"name": "Big Swing"},
            "overkill": 500,
            "damage": {
                "abilities": [
                    {"name": "Fire Pool", "total": 1000},
                    {"name": "Big Swing", "total": 5000},
                ]
            },
            "healing": {"total": 800},
            "events": [
                {"timestamp": at(129.5), "type": "heal", "sourceID": 2, "amount": 800},
                {
                    "timestamp": at(130),
                    "type": "damage",
                    "sourceID": 50,
                    "ability": {"name": "Big Swing"},
                    "amount": 5000,
                    "absorbed": 100,
                    "overkill": 500,
                },
            ],
        },
        {"id": 1, "name": "Tank", "timestamp": at(120), "killingBlow": {"name": "Fire Pool"}},
        {"id": 4, "name": "Wolf", "timestamp": at(110)},
    )

    assert map_deaths(deaths, PLAYER_IDS, NAMES, START)[0] == (
        Death("Tank", 120.0, "Fire Pool", None, (), 0, ()),
        Death(
            "Лунарчак",
            130.0,
            "Big Swing",
            500,
            (NamedAmount("Big Swing", 5000), NamedAmount("Fire Pool", 1000)),
            800,
            (Hit(130.0, "Big Swing", "Big Boss", 5000, 100, 500),),
        ),
    )


def test_map_deaths_keeps_the_recap_of_the_first_five_only() -> None:
    deaths = table(
        *(
            {
                "id": 1 + i % 3,
                "name": f"Player {i}",
                "timestamp": at(100 + i),
                "killingBlow": {"name": "Big Swing"},
                "events": [{"timestamp": at(100 + i), "type": "damage", "sourceID": 50}],
            }
            for i in reversed(range(7))
        )
    )

    full, later = map_deaths(deaths, PLAYER_IDS, NAMES, START)

    assert [death.player for death in full] == [f"Player {i}" for i in range(5)]
    assert all(death.last_hits for death in full)
    assert later == (
        BriefDeath("Player 5", 105.0, "Big Swing"),
        BriefDeath("Player 6", 106.0, "Big Swing"),
    )


def test_map_damage_taken_adds_up_enemy_damage_per_ability_and_player() -> None:
    events = [
        {
            "type": "damage",
            "sourceID": 50,
            "targetID": 1,
            "abilityGameID": 101,
            "amount": 100,
            "absorbed": 50,
        },
        {"type": "damage", "sourceID": 50, "targetID": 3, "abilityGameID": 101, "amount": 400},
        {"type": "damage", "sourceID": 51, "targetID": 3, "abilityGameID": 101, "amount": 100},
        {"type": "damage", "sourceID": 50, "targetID": 1, "abilityGameID": 100, "amount": 1000},
        {"type": "damage", "sourceID": 3, "targetID": 1, "abilityGameID": 103, "amount": 999},
        {"type": "damage", "sourceID": 50, "targetID": 4, "abilityGameID": 101, "amount": 999},
        {"type": "heal", "sourceID": 2, "targetID": 1, "abilityGameID": 103, "amount": 999},
        {"type": "damage", "targetID": 2, "abilityGameID": 104, "amount": 10},
    ]

    assert map_damage_taken(events, PLAYER_IDS, FRIENDLY, NAMES, ABILITY_NAMES) == (
        AbilityDamage("Big Swing", "Big Boss", 1000, 1, (PlayerDamage("Tank", 1000, 1),)),
        AbilityDamage(
            "Fire Pool",
            "Big Boss",
            650,
            3,
            (PlayerDamage("Лунарчак", 500, 2), PlayerDamage("Tank", 150, 1)),
        ),
        AbilityDamage("Doom", "Environment", 10, 1, (PlayerDamage("Healer", 10, 1),)),
    )


def test_map_enemy_casts_groups_cast_times_by_enemy_and_ability() -> None:
    events = [
        {"type": "begincast", "sourceID": 50, "abilityGameID": 100, "timestamp": at(4)},
        {"type": "cast", "sourceID": 50, "abilityGameID": 100, "timestamp": at(5)},
        {"type": "cast", "sourceID": 51, "abilityGameID": 103, "timestamp": at(6)},
        {"type": "cast", "sourceID": 50, "abilityGameID": 100, "timestamp": at(75)},
    ]

    assert map_enemy_casts(events, FRIENDLY, NAMES, ABILITY_NAMES, START) == (
        EnemyCasts("Big Boss", "Big Swing", (5.0, 75.0)),
        EnemyCasts("Add", "Fireball", (6.0,)),
    )


def test_map_debuffs_keeps_enemy_debuffs_on_players() -> None:
    events = [
        {
            "type": "applydebuff",
            "sourceID": 50,
            "targetID": 3,
            "abilityGameID": 104,
            "timestamp": at(10),
        },
        {
            "type": "applydebuff",
            "sourceID": 50,
            "targetID": 1,
            "abilityGameID": 104,
            "timestamp": at(10),
        },
        {
            "type": "removedebuff",
            "sourceID": 50,
            "targetID": 1,
            "abilityGameID": 104,
            "timestamp": at(15),
        },
        {
            "type": "applydebuff",
            "sourceID": 2,
            "targetID": 1,
            "abilityGameID": 102,
            "timestamp": at(20),
        },
        {
            "type": "applydebuff",
            "sourceID": 50,
            "targetID": 3,
            "abilityGameID": 104,
            "timestamp": at(40),
        },
    ]

    assert map_debuffs(events, PLAYER_IDS, FRIENDLY, NAMES, ABILITY_NAMES, START) == (
        Debuff("Doom", (PlayerTimes("Лунарчак", (10.0, 40.0)), PlayerTimes("Tank", (10.0,)))),
    )


def test_interrupt_times_name_each_enemy_and_count_a_pets_for_its_owner() -> None:
    def interrupt(source: int, target: int, instance: int | None, spell: int, time: float) -> Json:
        event = {
            "type": "interrupt",
            "sourceID": source,
            "targetID": target,
            "abilityGameID": 900,
            "extraAbilityGameID": spell,
            "timestamp": at(time),
        }
        return event if instance is None else {**event, "targetInstance": instance}

    events = [
        interrupt(1, 51, 2, 103, 10),
        interrupt(4, 51, 1, 103, 11),  # the Wolf, Лунарчак's pet
        interrupt(1, 51, 2, 103, 30),
        interrupt(2, 50, None, 104, 40),
        interrupt(50, 1, None, 102, 50),  # an enemy interrupting a player
        {**interrupt(1, 51, 1, 103, 60), "type": "cast"},
    ]

    assert interrupt_times(events, PLAYER_IDS, {4: 3}, NAMES, START) == {
        103: (
            PlayerInterrupts("Tank", "Add 2", (10.0, 30.0)),
            PlayerInterrupts("Лунарчак", "Add 1", (11.0,)),
        ),
        104: (PlayerInterrupts("Healer", "Big Boss", (40.0,)),),
    }


def test_wasted_interrupts_are_interrupt_casts_that_interrupted_nothing() -> None:
    abilities = {**ABILITY_NAMES, 200: "Pummel", 201: "Spell Lock"}

    def cast(source: int, ability: int, time: float) -> Json:
        return {"type": "cast", "sourceID": source, "abilityGameID": ability, "timestamp": at(time)}

    casts = [
        cast(1, 200, 10.0),  # landed
        cast(1, 200, 30.0),  # wasted
        cast(1, 200, 30.5),  # the same press logged twice
        cast(4, 201, 40.0),  # the Wolf's, wasted: Лунарчак's
        cast(2, 102, 50.0),  # not an interrupt
        cast(50, 200, 60.0),  # an enemy's
    ]
    kicks = [{"type": "interrupt", "sourceID": 1, "timestamp": at(10.2)}]

    assert wasted_interrupts(casts, kicks, PLAYER_IDS, {4: 3}, NAMES, abilities, START) == (
        PlayerTimes("Tank", (30.0,)),
        PlayerTimes("Лунарчак", (40.0,)),
    )


def test_enemy_markers_name_each_enemys_last_marker() -> None:
    def cast(source: int, instance: int | None, marker: int | None) -> Json:
        event: Json = {"type": "cast", "sourceID": source, "abilityGameID": 103}
        if instance is not None:
            event["sourceInstance"] = instance
        return event if marker is None else {**event, "sourceMarker": marker}

    events = [
        cast(51, 1, 5),
        cast(51, 2, 7),
        cast(51, 2, 8),  # marked again: the last marker counts
        cast(51, 3, None),
        cast(50, None, 0),
        cast(1, None, 8),  # a marked player
    ]

    assert enemy_markers(events, FRIENDLY, NAMES) == {"Add 1": "Moon", "Add 2": "Skull"}


def test_map_interrupts_adds_who_interrupted_and_the_casts_that_went_through() -> None:
    interrupts = table(
        {
            "entries": [
                {
                    "name": "Anguished Cry",
                    "guid": 103,
                    "spellsBegun": 15,
                    "spellsInterrupted": 13,
                    "spellsCompleted": 2,
                    "missedCasts": [
                        {"name": "Add 2", "instance": 2, "timestamp": 317_761},
                        {"name": "Add 1", "instance": 1, "timestamp": 31_814},
                    ],
                },
                {"name": "Malice", "guid": 104, "spellsBegun": 2, "spellsInterrupted": 2},
            ]
        }
    )
    kicks = (PlayerInterrupts("Tank", "Add 1", (10.0, 30.0)),)

    assert map_interrupts(interrupts, {103: kicks}, {"Add 2": "Skull"}) == (
        Interrupt(
            "Anguished Cry",
            15,
            13,
            2,
            kicks,
            (UninterruptedCast("Add 1", 31.8), UninterruptedCast("Add 2", 317.8, "Skull")),
        ),
        Interrupt("Malice", 2, 2, 0, (), ()),
    )


def test_map_dispels_reads_the_nested_spell_entries() -> None:
    dispels = table(
        {
            "entries": [
                {
                    "name": "Poisonous Bite",
                    "spellsBegun": 15,
                    "spellsInterrupted": 8,
                    "details": [{"name": "Healer", "total": 4}],
                }
            ]
        }
    )

    assert map_dispels(dispels) == (Dispel("Poisonous Bite", 15, 8, (NamedAmount("Healer", 4),)),)


def test_map_damage_to_enemies_adds_up_enemies_with_the_same_name() -> None:
    enemies = table(
        {"name": "Spawn", "total": 100},
        {"name": "Boss", "total": 500},
        {"name": "Spawn", "total": 300},
        {"name": "Idle", "total": 0},
    )

    assert map_damage_to_enemies(enemies) == (NamedAmount("Boss", 500), NamedAmount("Spawn", 400))


def test_map_fight_data_puts_the_parts_together() -> None:
    report = {
        "zone": None,
        "phases": None,
        "fights": [RAW_FIGHT],
        "masterData": {"actors": ACTORS, "abilities": ABILITIES},
    }
    empty = table()
    tables = {
        "playerDetails": {"data": {"playerDetails": {}}},
        **dict.fromkeys(["deaths", "damageDone", "healing", "enemyDamageTaken"], empty),
        "interrupts": empty,
        "dispels": empty,
    }

    data = map_fight_data(
        "abc",
        report,
        RAW_FIGHT,
        tables,
        enemy_casts=[],
        debuffs=[],
        casts=[],
        damage_taken=[],
        interrupts=[],
    )

    assert data.report_code == "abc"
    assert data.fight.name == "Test Boss"
    assert [player.name for player in data.players] == ["Tank", "Healer", "Лунарчак"]
    assert (data.deaths, data.later_deaths, data.damage_taken) == ((), (), ())


def test_each_cooldown_has_one_kind() -> None:
    kinds = (RAID, EXTERNAL, PERSONAL, UTILITY, POTION)

    assert sum(map(len, kinds)) == len(COOLDOWN_KINDS)
