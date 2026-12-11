"""The cooldowns an analysis looks at, by the English name Warcraft Logs gives each ability.

Every cast of these by a player (or the player's pet) goes into the prompt with its time and
kind. Names, not spell IDs, because IDs change between expansions and names mostly don't.
To track another ability, add its exact name under its kind.
"""

from types import MappingProxyType

# Raid-wide defensive and healing cooldowns.
RAID = frozenset(
    {
        "Anti-Magic Zone",
        "Darkness",
        "Rallying Cry",
        "Aura Mastery",
        "Power Word: Barrier",
        "Divine Hymn",
        "Holy Word: Salvation",
        "Apotheosis",
        "Evangelism",
        "Rapture",
        "Ultimate Penitence",
        "Vampiric Embrace",
        "Tranquility",
        "Incarnation: Tree of Life",
        "Spirit Link Totem",
        "Healing Tide Totem",
        "Ancestral Guidance",
        "Revival",
        "Restoral",
        "Invoke Yu'lon, the Jade Serpent",
        "Invoke Chi-Ji, the Red Crane",
        "Rewind",
        "Dream Flight",
        "Emerald Communion",
        "Zephyr",
        "Mass Barrier",
    }
)

# Defensives cast on another player.
EXTERNAL = frozenset(
    {
        "Pain Suppression",
        "Guardian Spirit",
        "Blessing of Sacrifice",
        "Blessing of Protection",
        "Blessing of Spellwarding",
        "Lay on Hands",
        "Ironbark",
        "Life Cocoon",
        "Time Dilation",
        "Roar of Sacrifice",
        "Intervene",
    }
)

# Defensives a player uses on themselves, healthstones and health potions. Potion names change
# every expansion: add the new ones.
PERSONAL = frozenset(
    {
        "Icebound Fortitude",
        "Anti-Magic Shell",
        "Vampiric Blood",
        "Dancing Rune Weapon",
        "Lichborne",
        "Death Pact",
        "Tombstone",
        "Blur",
        "Netherwalk",
        "Fiery Brand",
        "Barkskin",
        "Survival Instincts",
        "Frenzied Regeneration",
        "Renewal",
        "Rage of the Sleeper",
        "Incarnation: Guardian of Ursoc",
        "Obsidian Scales",
        "Renewing Blaze",
        "Aspect of the Turtle",
        "Survival of the Fittest",
        "Exhilaration",
        "Fortitude of the Bear",
        "Feign Death",
        "Ice Block",
        "Ice Cold",
        "Alter Time",
        "Greater Invisibility",
        "Mirror Image",
        "Fortifying Brew",
        "Diffuse Magic",
        "Dampen Harm",
        "Touch of Karma",
        "Zen Meditation",
        "Divine Shield",
        "Divine Protection",
        "Shield of Vengeance",
        "Ardent Defender",
        "Guardian of Ancient Kings",
        "Eye of Tyr",
        "Dispersion",
        "Desperate Prayer",
        "Cloak of Shadows",
        "Evasion",
        "Feint",
        "Crimson Vial",
        "Astral Shift",
        "Stone Bulwark Totem",
        "Unending Resolve",
        "Dark Pact",
        "Shield Wall",
        "Last Stand",
        "Die by the Sword",
        "Enraged Regeneration",
        "Spell Reflection",
        "Healthstone",
        "Demonic Healthstone",
        "Silvermoon Health Potion",
        "Concentrated Silvermoon Health Potion",
        "Potent Healing Potion",
    }
)

# Combat and mana potions. Warcraft Logs' own potion count (potionUse in playerDetails) stays 0,
# so potions are tracked by their casts like cooldowns. Names change every expansion: add the
# new ones. A potion drunk before the pull isn't in the fight.
POTION = frozenset(
    {
        "Potion of Recklessness",
        "Lightfused Mana Potion",
    }
)

# Battle resurrections, Bloodlust and the like, and raid movement and support spells.
UTILITY = frozenset(
    {
        "Rebirth",
        "Raise Ally",
        "Soulstone",
        "Intercession",
        "Ancestral Protection Totem",
        "Reincarnation",
        "Bloodlust",
        "Heroism",
        "Time Warp",
        "Primal Rage",
        "Fury of the Aspects",
        "Power Infusion",
        "Innervate",
        "Stampeding Roar",
        "Wind Rush Totem",
        "Blessing of Freedom",
        "Leap of Faith",
        "Rescue",
        "Mass Dispel",
        "Gorefiend's Grasp",
    }
)

# Players' interrupt spells. A cast of one that interrupted nothing goes into the prompt, so a
# kicker whose interrupt was on cooldown when an enemy's cast went through shows. The casts
# that interrupted something are in the fight's interrupts already.
INTERRUPTS = frozenset(
    {
        "Pummel",
        "Mind Freeze",
        "Kick",
        "Rebuke",
        "Skull Bash",
        "Solar Beam",
        "Wind Shear",
        "Counterspell",
        "Counter Shot",
        "Muzzle",
        "Spear Hand Strike",
        "Disrupt",
        "Spell Lock",
        "Axe Toss",
        "Quell",
        "Silence",
    }
)

COOLDOWN_KINDS = MappingProxyType(
    {
        name: kind
        for kind, names in (
            ("raid", RAID),
            ("external", EXTERNAL),
            ("personal", PERSONAL),
            ("utility", UTILITY),
            ("potion", POTION),
        )
        for name in names
    }
)
