"""
Master registry of all Pathfinder 2e source books with edition, code, and metadata.

Used by the chunker to tag every piece of content with:
  - edition:    "remaster" | "legacy" | "both"
  - book_code:  short code, e.g. "PC", "CRB", "APG"
  - book_name:  full display name
  - content_type: "rule" | "spell" | "feat" | "condition" | "monster" | etc.
"""

# ── Book registry ─────────────────────────────────────────────────────────────
# Each entry: (book_code, full_name, edition, year, replaces)
# edition: "remaster" | "legacy" | "both"

BOOKS: dict[str, dict] = {

    # ── Remaster core books ────────────────────────────────────────────────────
    "PC": {
        "name": "Player Core",
        "edition": "remaster",
        "year": 2023,
        "replaces": "CRB",
        "description": "Primary Remaster rulebook. Replaces the Core Rulebook.",
    },
    "GMC": {
        "name": "GM Core",
        "edition": "remaster",
        "year": 2023,
        "replaces": "GMG",
        "description": "GM Remaster rulebook. Replaces the Gamemastery Guide.",
    },
    "MC": {
        "name": "Monster Core",
        "edition": "remaster",
        "year": 2024,
        "replaces": "B1",
        "description": "Monster Remaster book. Replaces Bestiary.",
    },
    "PC2": {
        "name": "Player Core 2",
        "edition": "remaster",
        "year": 2024,
        "replaces": "APG",
        "description": "Second player Remaster book. Replaces Advanced Player's Guide.",
    },

    # ── Legacy core books ──────────────────────────────────────────────────────
    "CRB": {
        "name": "Core Rulebook",
        "edition": "legacy",
        "year": 2019,
        "replaced_by": "PC",
        "description": "Original PF2e Core Rulebook (Legacy).",
    },
    "GMG": {
        "name": "Gamemastery Guide",
        "edition": "legacy",
        "year": 2020,
        "replaced_by": "GMC",
        "description": "Original GM rulebook (Legacy).",
    },
    "APG": {
        "name": "Advanced Player's Guide",
        "edition": "legacy",
        "year": 2020,
        "replaced_by": "PC2",
        "description": "Additional classes and options (Legacy).",
    },
    "B1": {
        "name": "Bestiary",
        "edition": "legacy",
        "year": 2019,
        "replaced_by": "MC",
        "description": "First monster book (Legacy).",
    },
    "B2": {
        "name": "Bestiary 2",
        "edition": "legacy",
        "year": 2020,
        "description": "Second monster book (Legacy).",
    },
    "B3": {
        "name": "Bestiary 3",
        "edition": "legacy",
        "year": 2021,
        "description": "Third monster book (Legacy).",
    },

    # ── Legacy expansion books ─────────────────────────────────────────────────
    "SoM": {
        "name": "Secrets of Magic",
        "edition": "legacy",
        "year": 2021,
        "description": "Magus and Summoner classes; expanded magic rules (Legacy).",
    },
    "GnG": {
        "name": "Guns & Gears",
        "edition": "legacy",
        "year": 2021,
        "description": "Gunslinger and Inventor classes; firearms (Legacy).",
    },
    "BotD": {
        "name": "Book of the Dead",
        "edition": "legacy",
        "year": 2022,
        "description": "Undead-focused rules and options (Legacy).",
    },
    "DA": {
        "name": "Dark Archive",
        "edition": "legacy",
        "year": 2022,
        "description": "Psychic and Thaumaturge classes; occult rules (Legacy).",
    },
    "RoE": {
        "name": "Rage of Elements",
        "edition": "legacy",
        "year": 2023,
        "description": "Kineticist class; elemental rules (Legacy/Remaster bridge).",
    },

    # ── Lost Omens setting books ───────────────────────────────────────────────
    "LOAG": {
        "name": "Lost Omens Ancestry Guide",
        "edition": "legacy",
        "year": 2021,
        "description": "Expanded ancestry options (Legacy).",
    },
    "LOCG": {
        "name": "Lost Omens Character Guide",
        "edition": "legacy",
        "year": 2019,
        "description": "Character archetypes and setting lore (Legacy).",
    },
    "LOCC": {
        "name": "Lost Omens: Tian Xia Character Guide",
        "edition": "remaster",
        "year": 2024,
        "description": "Tian Xia ancestries and archetypes (Remaster).",
    },
    "LOGM": {
        "name": "Lost Omens Legends",
        "edition": "legacy",
        "year": 2020,
        "description": "Notable NPCs and lore (Legacy).",
    },
    "LOWG": {
        "name": "Lost Omens World Guide",
        "edition": "legacy",
        "year": 2019,
        "description": "Golarion setting overview (Legacy).",
    },
    "LOME": {
        "name": "Lost Omens Monster Codex",
        "edition": "legacy",
        "year": 2020,
        "description": "Humanoid faction stat blocks (Legacy).",
    },
    "LOPSG": {
        "name": "Lost Omens Pathfinder Society Guide",
        "edition": "legacy",
        "year": 2020,
        "description": "Pathfinder Society organized play rules (Legacy).",
    },
    "LOSG": {
        "name": "Lost Omens Society Guide",
        "edition": "remaster",
        "year": 2024,
        "description": "Updated Pathfinder Society rules (Remaster).",
    },
    "LOGB": {
        "name": "Lost Omens Gods & Magic",
        "edition": "legacy",
        "year": 2020,
        "description": "Deities, domains and divine magic (Legacy).",
    },
    "DM": {
        "name": "Divine Mysteries",
        "edition": "remaster",
        "year": 2024,
        "description": "Remaster of Gods & Magic with sanctification system.",
    },
    "HoAH": {
        "name": "Howl of the Wild",
        "edition": "remaster",
        "year": 2024,
        "description": "Animal companions, wild magic, new ancestries (Remaster).",
    },
    "WoG": {
        "name": "War of Immortals",
        "edition": "remaster",
        "year": 2024,
        "description": "Exemplar and Animist classes (Remaster).",
    },

    # ── Standalone / Playtest ─────────────────────────────────────────────────
    "SoG": {
        "name": "Starfinder: Galactic Magic",
        "edition": "both",
        "year": 2023,
        "description": "Cross-system reference.",
    },
}

# ── Edition detection helpers ─────────────────────────────────────────────────

REMASTER_KEYWORDS = {
    "player core", "gm core", "gamemaster core", "monster core", "player core 2",
    "remaster", "divine mysteries", "howl of the wild", "war of immortals",
    "tian xia character guide", "sanctification", "holy", "unholy",
    "force barrage",   # remaster rename of magic missile
    "spiritual armament",  # remaster rename
}

LEGACY_KEYWORDS = {
    "core rulebook", "gamemastery guide", "advanced player's guide",
    "secrets of magic", "guns & gears", "book of the dead", "dark archive",
    "rage of elements", "bestiary", "bestiary 2", "bestiary 3",
    "legacy", "alignment", "good", "evil", "lawful", "chaotic",
    "magic missile", "divine lance",
}

REMASTER_BOOK_CODES = {k for k, v in BOOKS.items() if v["edition"] == "remaster"}
LEGACY_BOOK_CODES   = {k for k, v in BOOKS.items() if v["edition"] == "legacy"}

# Rename map: legacy name → remaster name (partial list of important ones)
RENAME_MAP: dict[str, str] = {
    "magic missile":      "force barrage",
    "divine lance":       "sacred lance",
    "spiritual weapon":   "spiritual armament",
    "align weapon":       "runic weapon",
    "protection":         "ward",
    "detect alignment":   "divine scrutiny",
    "remove curse":       "cleanse affliction",
    "remove disease":     "cleanse affliction",
    "remove fear":        "clear mind",
    "remove paralysis":   "cleanse affliction",
    "restoration":        "restore senses",
    "neutralize poison":  "cleanse affliction",
    "dispel magic":       "dispel magic",      # unchanged
    "true strike":        "true strike",       # unchanged
}

# Reverse map for legacy lookups
REVERSE_RENAME_MAP = {v: k for k, v in RENAME_MAP.items() if k != v}


def detect_edition(text: str, book_code: str | None = None) -> str:
    """
    Return "remaster", "legacy", or "both" for a piece of content.

    Priority:
      1. Explicit book_code match
      2. Keyword scan of the text
      3. Default: "both"
    """
    if book_code:
        if book_code in REMASTER_BOOK_CODES:
            return "remaster"
        if book_code in LEGACY_BOOK_CODES:
            return "legacy"

    lower = text.lower()
    remaster_hits = sum(1 for kw in REMASTER_KEYWORDS if kw in lower)
    legacy_hits   = sum(1 for kw in LEGACY_KEYWORDS   if kw in lower)

    if remaster_hits > legacy_hits:
        return "remaster"
    if legacy_hits > remaster_hits:
        return "legacy"
    return "both"


def book_info(code: str) -> dict:
    """Return book metadata dict, or a generic 'unknown' entry."""
    return BOOKS.get(code.upper(), {
        "name": code,
        "edition": "both",
        "year": 0,
        "description": "",
    })


# ── Content type registry ─────────────────────────────────────────────────────

CONTENT_TYPES = {
    "spell", "feat", "action", "condition", "trait", "ancestry",
    "heritage", "background", "class", "archetype", "monster",
    "hazard", "item", "weapon", "armor", "equipment", "deity",
    "domain", "skill", "rule", "lore", "familiar", "vehicle",
}


def detect_content_type(text: str, source_path: str = "") -> str:
    """Heuristically detect the PF2e content type from text and path."""
    path_lower = source_path.lower()
    type_hints = {
        "spell": ("spell", "cantrip", "focus", "ritual"),
        "feat":  ("feat", "ancestry feat", "class feat", "general feat", "skill feat"),
        "action": ("action", "activity", "reaction", "free action"),
        "condition": ("condition", "frightened", "stunned", "sickened", "slowed"),
        "monster": ("creature", "monster", "bestiary", "stat block"),
        "item": ("item", "equipment", "weapon", "armor", "shield", "rune"),
        "ancestry": ("ancestry", "heritage"),
        "class": ("class", "subclass", "class feature"),
        "rule": ("rules", "core rules", "gm rules", "chapter"),
        "background": ("background",),
        "skill": ("skill", "lore",),
        "deity": ("deity", "god", "goddess", "divine"),
    }
    lower = text.lower()
    for ct, hints in type_hints.items():
        for hint in hints:
            if hint in path_lower or hint in lower[:500]:
                return ct
    return "rule"
