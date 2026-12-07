"""Pure functions that map Warcraft Logs GraphQL JSON to whowipedus.schemas.logs.

fetch.py gets the JSON and nothing here does IO. Raw JSON never leaves the warcraftlogs package.
Events arrive in time order, so dicts built from them keep things in the order they first
happened.

Modules, each importing only those below it:
- fight_data: `map_fight_data`, everything about one fight, from the modules below;
- fights (`map_fight_listing` too), players, deaths, events, tables: one part of a fight each;
- common: helpers they share, and the `Json` type.
"""

from whowipedus.warcraftlogs.mapping.common import Json
from whowipedus.warcraftlogs.mapping.fight_data import map_fight_data
from whowipedus.warcraftlogs.mapping.fights import map_fight_listing

__all__ = ["Json", "map_fight_data", "map_fight_listing"]
