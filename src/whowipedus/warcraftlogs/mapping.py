"""Pure functions that map Warcraft Logs GraphQL JSON to whowipedus.schemas.logs.

fetch.py gets the JSON and nothing here does IO. Raw JSON never leaves this package. Events
arrive in time order, so dicts built from them keep things in the order they first happened.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Any

from whowipedus.schemas.logs import (
    AbilityDamage,
    Cooldown,
    Death,
    Debuff,
    Dispel,
    EnemyCasts,
    Fight,
    FightData,
    FightListing,
    Hit,
    Interrupt,
    NamedAmount,
    Phase,
    Player,
    PlayerDamage,
    PlayerTimes,
)
from whowipedus.warcraftlogs.cooldowns import COOLDOWN_KINDS

type Json = dict[str, Any]

DIFFICULTIES = MappingProxyType({1: "LFR", 3: "Normal", 4: "Heroic", 5: "Mythic", 10: "Mythic+"})
ROLES = (("tanks", "tank"), ("healers", "healer"), ("dps", "dps"))
ROLE_ORDER = MappingProxyType({"tank": 0, "healer": 1, "dps": 2})
ENVIRONMENT_ID = -1


def map_fight_data(
    code: str,
    report: Json,
    raw_fight: Json,
    tables: Json,
    *,
    enemy_casts: Iterable[Json],
    debuffs: Iterable[Json],
    casts: Iterable[Json],
    damage_taken: Iterable[Json],
) -> FightData:
    """Everything about one fight. `tables` holds the fight query's tables, by alias."""
    start = float(raw_fight["startTime"])
    fight = map_fight(raw_fight, report)
    actors = report["masterData"]["actors"]
    names = actor_names(actors)
    abilities = ability_names(report["masterData"]["abilities"])
    friendly = friendly_ids(actors)
    player_ids = set(raw_fight.get("friendlyPlayers") or [])
    cooldowns = cooldown_casts(casts, player_ids, pet_owners(actors), abilities, start)
    return FightData(
        report_code=code,
        fight=fight,
        players=map_players(actors, player_ids, tables, fight.duration, cooldowns),
        deaths=map_deaths(tables["deaths"], player_ids, names, start),
        damage_taken=map_damage_taken(damage_taken, player_ids, friendly, names, abilities),
        enemy_casts=map_enemy_casts(enemy_casts, friendly, names, abilities, start),
        debuffs=map_debuffs(debuffs, player_ids, friendly, names, abilities, start),
        interrupts=map_interrupts(tables["interrupts"]),
        dispels=map_dispels(tables["dispels"]),
        damage_to_enemies=map_damage_to_enemies(tables["enemyDamageTaken"]),
    )


# The fight.


def map_fight(raw: Json, report: Json) -> Fight:
    return Fight(
        id=raw["id"],
        encounter_id=raw["encounterID"],
        name=raw["name"],
        zone=(report.get("zone") or {}).get("name"),
        difficulty=difficulty_name(raw.get("difficulty")),
        size=raw.get("size"),
        kill=raw.get("kill"),
        duration=round((raw["endTime"] - raw["startTime"]) / 1000, 1),
        boss_hp_left=raw.get("bossPercentage"),
        fight_left=raw.get("fightPercentage"),
        average_item_level=rounded(raw.get("averageItemLevel")),
        phases=map_phases(raw, report.get("phases") or []),
    )


def map_fight_listing(fights: Iterable[Json]) -> tuple[FightListing, ...]:
    """The report's boss pulls, from FIGHTS_QUERY."""
    return tuple(
        FightListing(
            id=raw["id"],
            encounter_id=raw["encounterID"],
            name=raw["name"],
            kill=raw.get("kill"),
            end=raw["endTime"] / 1000,
        )
        for raw in fights
    )


def difficulty_name(difficulty: int | None) -> str | None:
    return None if difficulty is None else DIFFICULTIES.get(difficulty, str(difficulty))


def map_phases(raw_fight: Json, encounters: Iterable[Json]) -> tuple[Phase, ...]:
    """The phases the fight went through, named from the report's phase list for its boss."""
    known: list[Json] = next(
        (e["phases"] for e in encounters if e["encounterID"] == raw_fight["encounterID"]), []
    )
    info = {phase["id"]: phase for phase in known}
    start = float(raw_fight["startTime"])
    return tuple(
        Phase(
            name=info.get(change["id"], {}).get("name") or f"Phase {change['id']}",
            start=seconds(change["startTime"], start),
            intermission=bool(info.get(change["id"], {}).get("isIntermission")),
        )
        for change in raw_fight.get("phaseTransitions") or []
    )


# Players.


def map_players(
    actors: Iterable[Json],
    player_ids: set[int],
    tables: Json,
    duration: float,
    cooldowns: Mapping[int, tuple[Cooldown, ...]],
) -> tuple[Player, ...]:
    """The fight's players with their role and numbers: tanks, then healers, then dps."""
    details = player_details(tables["playerDetails"])
    damage = entries_by_id(tables["damageDone"])
    healing = entries_by_id(tables["healing"])
    taken = entries_by_id(tables["damageTaken"])
    players = [
        map_player(
            actor,
            details.get(actor["id"], (None, {})),
            damage.get(actor["id"], {}),
            healing.get(actor["id"], {}),
            taken.get(actor["id"], {}),
            duration,
            cooldowns.get(actor["id"], ()),
        )
        for actor in actors
        if actor["id"] in player_ids
    ]
    return tuple(sorted(players, key=player_order))


def map_player(
    actor: Json,
    role_and_details: tuple[str | None, Json],
    damage: Json,
    healing: Json,
    taken: Json,
    duration: float,
    cooldowns: tuple[Cooldown, ...],
) -> Player:
    role, details = role_and_details
    specs = details.get("specs") or []
    healed = healing.get("total", 0)
    overheal = healing.get("overheal", 0)
    active_ms = (healing if role == "healer" else damage).get("activeTime")
    return Player(
        name=actor["name"],
        class_name=actor["subType"],
        spec=specs[0].get("spec") if specs else None,
        role=role,
        item_level=details.get("maxItemLevel"),
        dps=per_second(damage.get("total", 0), duration),
        hps=per_second(healed, duration),
        overheal_percent=percent(overheal, healed + overheal),
        damage_taken=int(taken.get("total", 0)),
        active_percent=None if active_ms is None else percent(active_ms, duration * 1000),
        potions=int(details.get("potionUse", 0)),
        healthstones=int(details.get("healthstoneUse", 0)),
        cooldowns=cooldowns,
    )


def player_order(player: Player) -> tuple[int, int]:
    output = player.hps if player.role == "healer" else player.dps
    return ROLE_ORDER.get(player.role or "", len(ROLE_ORDER)), -output


def player_details(raw: Json) -> dict[int, tuple[str | None, Json]]:
    """Each player's role and details, from the playerDetails JSON."""
    groups = (raw.get("data") or {}).get("playerDetails") or {}
    return {player["id"]: (role, player) for key, role in ROLES for player in groups.get(key) or []}


def cooldown_casts(
    events: Iterable[Json],
    player_ids: set[int],
    owners: Mapping[int, int],
    abilities: Mapping[int, str],
    start: float,
) -> dict[int, tuple[Cooldown, ...]]:
    """Per player, when they used each cooldown on the fixed list. A pet's casts count for its
    owner."""
    times: defaultdict[tuple[int, str], list[float]] = defaultdict(list)
    for event in events:
        caster = owners.get(event.get("sourceID", ENVIRONMENT_ID), event.get("sourceID"))
        name = ability_name(abilities, event.get("abilityGameID", 0))
        if event.get("type") == "cast" and caster in player_ids and name in COOLDOWN_KINDS:
            times[(caster, name)].append(seconds(event["timestamp"], start))
    by_player: defaultdict[int, list[Cooldown]] = defaultdict(list)
    for (player, name), cast_times in times.items():
        by_player[player].append(Cooldown(name, COOLDOWN_KINDS[name], tuple(cast_times)))
    return {player: tuple(cooldowns) for player, cooldowns in by_player.items()}


# Deaths.


def map_deaths(
    table: Json, player_ids: set[int], names: Mapping[int, str], start: float
) -> tuple[Death, ...]:
    deaths = [
        map_death(entry, names, start)
        for entry in table_entries(table)
        if entry.get("id") in player_ids
    ]
    return tuple(sorted(deaths, key=lambda death: death.time))


def map_death(entry: Json, names: Mapping[int, str], start: float) -> Death:
    damage = sorted(
        (entry.get("damage") or {}).get("abilities") or [], key=lambda a: -a.get("total", 0)
    )
    return Death(
        player=entry["name"],
        time=seconds(entry["timestamp"], start),
        killing_ability=(entry.get("killingBlow") or {}).get("name"),
        overkill=entry.get("overkill"),
        damage_taken=tuple(NamedAmount(a["name"], int(a.get("total", 0))) for a in damage),
        healing_received=int((entry.get("healing") or {}).get("total", 0)),
        last_hits=tuple(
            map_hit(event, names, start)
            for event in entry.get("events") or []
            if event.get("type") == "damage"
        ),
    )


def map_hit(event: Json, names: Mapping[int, str], start: float) -> Hit:
    return Hit(
        time=seconds(event["timestamp"], start),
        ability=(event.get("ability") or {}).get("name") or "?",
        source=actor_name(names, event.get("sourceID", ENVIRONMENT_ID)),
        amount=int(event.get("amount", 0)),
        absorbed=int(event.get("absorbed", 0)),
        overkill=int(event.get("overkill", 0)),
    )


# Damage taken, enemy casts, debuffs.


def map_damage_taken(
    events: Iterable[Json],
    player_ids: set[int],
    friendly: set[int],
    names: Mapping[int, str],
    abilities: Mapping[int, str],
) -> tuple[AbilityDamage, ...]:
    """Damage players took from enemies (absorbed damage included), by ability, with every
    player's share. Damage from players and their pets is left out."""
    amounts: defaultdict[int, Counter[int]] = defaultdict(Counter)
    hits: defaultdict[int, Counter[int]] = defaultdict(Counter)
    sources: defaultdict[int, Counter[int]] = defaultdict(Counter)
    for event in events:
        source = event.get("sourceID", ENVIRONMENT_ID)
        player = event.get("targetID")
        if event.get("type") != "damage" or player not in player_ids or source in friendly:
            continue
        ability = event["abilityGameID"]
        amount = int(event.get("amount", 0)) + int(event.get("absorbed", 0))
        amounts[ability][player] += amount
        hits[ability][player] += 1
        sources[ability][source] += amount
    damage = [
        AbilityDamage(
            ability=ability_name(abilities, ability),
            source=actor_name(names, sources[ability].most_common(1)[0][0]),
            total=sum(by_player.values()),
            hits=sum(hits[ability].values()),
            players=tuple(
                PlayerDamage(actor_name(names, player), amount, hits[ability][player])
                for player, amount in by_player.most_common()
            ),
        )
        for ability, by_player in amounts.items()
    ]
    return tuple(sorted((d for d in damage if d.total > 0), key=lambda d: -d.total))


def map_enemy_casts(
    events: Iterable[Json],
    friendly: set[int],
    names: Mapping[int, str],
    abilities: Mapping[int, str],
    start: float,
) -> tuple[EnemyCasts, ...]:
    """When each enemy cast each ability, in the order they were first cast."""
    times: defaultdict[tuple[str, str], list[float]] = defaultdict(list)
    for event in events:
        source = event.get("sourceID", ENVIRONMENT_ID)
        if event.get("type") == "cast" and source not in friendly:
            key = (actor_name(names, source), ability_name(abilities, event["abilityGameID"]))
            times[key].append(seconds(event["timestamp"], start))
    return tuple(EnemyCasts(source, ability, tuple(t)) for (source, ability), t in times.items())


def map_debuffs(
    events: Iterable[Json],
    player_ids: set[int],
    friendly: set[int],
    names: Mapping[int, str],
    abilities: Mapping[int, str],
    start: float,
) -> tuple[Debuff, ...]:
    """Debuffs enemies put on players: who got each one and when, in the order they came."""
    times: defaultdict[tuple[int, int], list[float]] = defaultdict(list)
    for event in events:
        player = event.get("targetID")
        source = event.get("sourceID", ENVIRONMENT_ID)
        if event.get("type") == "applydebuff" and player in player_ids and source not in friendly:
            times[(event["abilityGameID"], player)].append(seconds(event["timestamp"], start))
    targets: defaultdict[int, list[PlayerTimes]] = defaultdict(list)
    for (ability, player), player_times in times.items():
        targets[ability].append(PlayerTimes(actor_name(names, player), tuple(player_times)))
    return tuple(Debuff(ability_name(abilities, a), tuple(t)) for a, t in targets.items())


# Interrupts, dispels, damage to enemies.


def map_interrupts(table: Json) -> tuple[Interrupt, ...]:
    return tuple(
        Interrupt(
            ability=spell["name"],
            started=int(spell.get("spellsBegun", 0)),
            interrupted=int(spell.get("spellsInterrupted", 0)),
            completed=int(spell.get("spellsCompleted", 0)),
            by=per_player(spell),
        )
        for spell in spell_entries(table)
    )


def map_dispels(table: Json) -> tuple[Dispel, ...]:
    return tuple(
        Dispel(
            ability=spell["name"],
            applied=int(spell.get("spellsBegun", 0)),
            dispelled=int(spell.get("spellsInterrupted", 0)),
            by=per_player(spell),
        )
        for spell in spell_entries(table)
    )


def map_damage_to_enemies(table: Json) -> tuple[NamedAmount, ...]:
    """Damage the raid dealt to each enemy, adding up enemies that share a name."""
    totals: Counter[str] = Counter()
    for entry in table_entries(table):
        totals[entry["name"]] += int(entry.get("total", 0))
    return tuple(NamedAmount(name, amount) for name, amount in totals.most_common() if amount)


# Helpers.


def table_entries(table: Json) -> list[Json]:
    return list((table.get("data") or {}).get("entries") or [])


def spell_entries(table: Json) -> list[Json]:
    """The Interrupts and Dispels tables nest their per-spell entries one level deeper."""
    return [spell for group in table_entries(table) for spell in group.get("entries") or []]


def entries_by_id(table: Json) -> dict[int, Json]:
    return {entry["id"]: entry for entry in table_entries(table) if "id" in entry}


def per_player(spell: Json) -> tuple[NamedAmount, ...]:
    return tuple(NamedAmount(d["name"], int(d.get("total", 0))) for d in spell.get("details") or [])


def actor_names(actors: Iterable[Json]) -> dict[int, str]:
    return {actor["id"]: actor["name"] for actor in actors}


def ability_names(abilities: Iterable[Json]) -> dict[int, str]:
    return {ability["gameID"]: ability["name"] for ability in abilities}


def pet_owners(actors: Iterable[Json]) -> dict[int, int]:
    return {actor["id"]: actor["petOwner"] for actor in actors if actor.get("petOwner")}


def friendly_ids(actors: Iterable[Json]) -> set[int]:
    """Players and their pets."""
    return {actor["id"] for actor in actors if actor["type"] in ("Player", "Pet")}


def actor_name(names: Mapping[int, str], actor_id: int) -> str:
    return names.get(actor_id) or ("Environment" if actor_id == ENVIRONMENT_ID else f"#{actor_id}")


def ability_name(abilities: Mapping[int, str], game_id: int) -> str:
    return abilities.get(game_id) or f"spell {game_id}"


def seconds(timestamp: float, start: float) -> float:
    """A report timestamp (ms) as seconds from the pull."""
    return round((timestamp - start) / 1000, 1)


def per_second(total: float, duration: float) -> int:
    return round(total / duration) if duration else 0


def percent(part: float, whole: float) -> int:
    return round(100 * part / whole) if whole else 0


def rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 1)
