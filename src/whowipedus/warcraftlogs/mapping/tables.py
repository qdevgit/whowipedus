"""Interrupts, dispels and damage to enemies, from the fight's tables."""

from collections import Counter

from whowipedus.schemas.logs import Dispel, Interrupt, NamedAmount
from whowipedus.warcraftlogs.mapping.common import Json, table_entries


def map_interrupts(table: Json) -> tuple[Interrupt, ...]:
    return tuple(
        Interrupt(
            ability=spell["name"],
            started=int(spell.get("spellsBegun", 0)),
            interrupted=int(spell.get("spellsInterrupted", 0)),
            completed=int(spell.get("spellsCompleted", 0)),
            by=_per_player(spell),
        )
        for spell in _spell_entries(table)
    )


def map_dispels(table: Json) -> tuple[Dispel, ...]:
    return tuple(
        Dispel(
            ability=spell["name"],
            applied=int(spell.get("spellsBegun", 0)),
            dispelled=int(spell.get("spellsInterrupted", 0)),
            by=_per_player(spell),
        )
        for spell in _spell_entries(table)
    )


def map_damage_to_enemies(table: Json) -> tuple[NamedAmount, ...]:
    """Damage the raid dealt to each enemy, adding up enemies that share a name."""
    totals: Counter[str] = Counter()
    for entry in table_entries(table):
        totals[entry["name"]] += int(entry.get("total", 0))
    return tuple(NamedAmount(name, amount) for name, amount in totals.most_common() if amount)


def _spell_entries(table: Json) -> list[Json]:
    """The Interrupts and Dispels tables nest their per-spell entries one level deeper."""
    return [spell for group in table_entries(table) for spell in group.get("entries") or []]


def _per_player(spell: Json) -> tuple[NamedAmount, ...]:
    return tuple(NamedAmount(d["name"], int(d.get("total", 0))) for d in spell.get("details") or [])
