"""
Fetches ALL PF2e source data:

  Sources:
    1. AoN Elasticsearch API   — 41k+ items with full rules text (NEW primary source)
    2. Foundry VTT PF2e system — shallow clone of foundryvtt/pf2e (optional)
    3. Pf2ools data repo       — JSON bundles (conditions, skills, backgrounds, etc.)
    4. Pathfinder-2E-SRD-Markdown repo — full SRD rules text in Markdown
    5. Archives of Nethys HTML — curated index pages (now supplementary)

Run this script once (or re-run to update cached pages).

Usage:
    python -m ingestion.fetch_data                    # all sources
    python -m ingestion.fetch_data --skip-git         # skip git clones
    python -m ingestion.fetch_data --skip-aon         # skip AoN HTML scrape
    python -m ingestion.fetch_data --skip-api         # skip AoN ES API fetch
    python -m ingestion.fetch_data --foundry          # also clone Foundry VTT data
    python -m ingestion.fetch_data --reset-api        # re-fetch AoN API even if cached
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

import httpx
from rich.console import Console
from rich.progress import track
from rich.table import Table

console = Console()

PTOOLS_REPO   = "https://github.com/Pf2ools/pf2ools-data.git"
SRD_MD_REPO   = "https://github.com/Obsidian-TTRPG-Community/Pathfinder-2E-SRD-Markdown.git"
FOUNDRY_REPO  = "https://github.com/foundryvtt/pf2e.git"

AON_BASE = "https://2e.aonprd.com"

# ── AoN page catalogue ────────────────────────────────────────────────────────
# Format: (slug, url_path, edition, content_type, description)
# edition: "remaster" | "legacy" | "both"
# AoN shows Remaster content by default; Legacy= True parameter shows legacy.

AON_PAGES: list[tuple[str, str, str, str, str]] = [

    # ══ REMASTER: Core Rules ════════════════════════════════════════════════
    ("rm_actions_overview",     "/Rules.aspx?ID=2860",  "remaster", "rule",      "Actions & Activities overview"),
    ("rm_basic_actions",        "/Rules.aspx?ID=2861",  "remaster", "action",    "Basic actions list"),
    ("rm_exploration_mode",     "/Rules.aspx?ID=2879",  "remaster", "rule",      "Exploration mode rules"),
    ("rm_downtime_mode",        "/Rules.aspx?ID=2888",  "remaster", "rule",      "Downtime mode rules"),
    ("rm_encounter_rules",      "/Rules.aspx?ID=2862",  "remaster", "rule",      "Encounter rules"),
    ("rm_combat_turns",         "/Rules.aspx?ID=2863",  "remaster", "rule",      "Combat turns and initiative"),
    ("rm_movement",             "/Rules.aspx?ID=2865",  "remaster", "rule",      "Movement in combat"),
    ("rm_attack_rolls",         "/Rules.aspx?ID=2870",  "remaster", "rule",      "Attack rolls"),
    ("rm_damage",               "/Rules.aspx?ID=2871",  "remaster", "rule",      "Damage types and calculation"),
    ("rm_conditions",           "/Conditions.aspx",     "remaster", "condition", "All conditions (Remaster)"),
    ("rm_traits",               "/Traits.aspx",         "remaster", "trait",     "All traits (Remaster)"),
    ("rm_skills",               "/Skills.aspx",         "remaster", "skill",     "All skills (Remaster)"),
    ("rm_spellcasting",         "/Rules.aspx?ID=2895",  "remaster", "rule",      "Spellcasting rules (Remaster)"),
    ("rm_spell_components",     "/Rules.aspx?ID=2896",  "remaster", "rule",      "Spell components and traditions"),
    ("rm_focus_spells",         "/Rules.aspx?ID=2900",  "remaster", "rule",      "Focus spells"),
    ("rm_rituals",              "/Rules.aspx?ID=2901",  "remaster", "rule",      "Rituals"),
    ("rm_sanctification",       "/Rules.aspx?ID=2910",  "remaster", "rule",      "Sanctification (replaces Alignment)"),
    ("rm_death_dying",          "/Rules.aspx?ID=2874",  "remaster", "rule",      "Death and dying rules"),
    ("rm_healing",              "/Rules.aspx?ID=2875",  "remaster", "rule",      "Healing rules"),
    ("rm_perception",           "/Rules.aspx?ID=2883",  "remaster", "rule",      "Perception and senses"),
    ("rm_hero_points",          "/Rules.aspx?ID=2884",  "remaster", "rule",      "Hero Points"),
    ("rm_bulk_carrying",        "/Rules.aspx?ID=2916",  "remaster", "rule",      "Bulk and carrying capacity"),
    ("rm_crafting_rules",       "/Rules.aspx?ID=2923",  "remaster", "rule",      "Crafting rules"),
    ("rm_item_quality",         "/Rules.aspx?ID=2925",  "remaster", "rule",      "Item quality and runes"),
    ("rm_runes",                "/Rules.aspx?ID=2926",  "remaster", "rule",      "Runes (Remaster)"),
    ("rm_magic_items",          "/Rules.aspx?ID=2927",  "remaster", "rule",      "Magic items overview"),
    ("rm_gm_rules",             "/Rules.aspx?ID=2939",  "remaster", "rule",      "GM rules overview"),
    ("rm_xp_leveling",          "/Rules.aspx?ID=2940",  "remaster", "rule",      "XP and leveling"),
    ("rm_encounters_building",  "/Rules.aspx?ID=2941",  "remaster", "rule",      "Building encounters"),
    ("rm_terrain_hazards",      "/Rules.aspx?ID=2946",  "remaster", "rule",      "Terrain and hazards"),
    ("rm_afflictions",          "/Rules.aspx?ID=2953",  "remaster", "rule",      "Afflictions: poisons and diseases"),
    ("rm_curses",               "/Rules.aspx?ID=2954",  "remaster", "rule",      "Curses"),
    ("rm_minions_summoned",     "/Rules.aspx?ID=2877",  "remaster", "rule",      "Minions and summoned creatures"),
    ("rm_mounted_combat",       "/Rules.aspx?ID=2869",  "remaster", "rule",      "Mounted combat"),
    ("rm_environment",          "/Rules.aspx?ID=2947",  "remaster", "rule",      "Environment rules (light, cover)"),
    ("rm_hidden_undetected",    "/Rules.aspx?ID=2882",  "remaster", "rule",      "Hiding, undetected, invisible rules"),
    ("rm_flanking",             "/Rules.aspx?ID=2873",  "remaster", "rule",      "Flanking rules"),
    ("rm_critical_hits",        "/Rules.aspx?ID=2872",  "remaster", "rule",      "Critical hits and specialization"),
    ("rm_resistance_immunity",  "/Rules.aspx?ID=2878",  "remaster", "rule",      "Resistance, weakness, immunity"),
    ("rm_persistent_damage",    "/Rules.aspx?ID=2876",  "remaster", "rule",      "Persistent damage and flat checks"),
    ("rm_ability_scores",       "/Rules.aspx?ID=2855",  "remaster", "rule",      "Ability scores and modifiers"),
    ("rm_proficiency",          "/Rules.aspx?ID=2856",  "remaster", "rule",      "Proficiency system"),
    ("rm_checks_dcs",           "/Rules.aspx?ID=2857",  "remaster", "rule",      "Checks and DCs"),
    ("rm_degrees_of_success",   "/Rules.aspx?ID=2858",  "remaster", "rule",      "Degrees of success (critical/failure)"),
    ("rm_aid",                  "/Rules.aspx?ID=2864",  "remaster", "action",    "Aid action"),
    ("rm_grapple_trip",         "/Rules.aspx?ID=2867",  "remaster", "action",    "Grapple, Trip, Disarm, Shove"),
    ("rm_class_archetypes",     "/Rules.aspx?ID=2931",  "remaster", "rule",      "Class archetypes overview"),
    ("rm_multiclass",           "/Rules.aspx?ID=2932",  "remaster", "rule",      "Multiclass archetypes"),
    ("rm_familiar_rules",       "/Rules.aspx?ID=2919",  "remaster", "rule",      "Familiar rules"),
    ("rm_animal_companion",     "/Rules.aspx?ID=2920",  "remaster", "rule",      "Animal companion rules"),
    ("rm_firearms_bombs",       "/Rules.aspx?ID=2921",  "remaster", "rule",      "Firearms and bombs"),
    ("rm_alchemy_rules",        "/Rules.aspx?ID=2922",  "remaster", "rule",      "Alchemical items rules"),
    ("rm_investiture",          "/Rules.aspx?ID=2928",  "remaster", "rule",      "Item investiture"),
    ("rm_shields",              "/Rules.aspx?ID=2914",  "remaster", "rule",      "Shields and Shield Block"),
    ("rm_armor_rules",          "/Rules.aspx?ID=2915",  "remaster", "rule",      "Armor rules"),
    ("rm_weapon_rules",         "/Rules.aspx?ID=2911",  "remaster", "rule",      "Weapon rules and traits"),
    ("rm_vehicle_rules",        "/Rules.aspx?ID=2935",  "remaster", "rule",      "Vehicle rules"),
    ("rm_planes",               "/Rules.aspx?ID=2955",  "remaster", "rule",      "Planes and the Great Beyond"),

    # ══ REMASTER: Class descriptions ════════════════════════════════════════
    ("rm_class_alchemist",   "/Classes.aspx?ID=1",  "remaster", "class", "Alchemist class"),
    ("rm_class_barbarian",   "/Classes.aspx?ID=2",  "remaster", "class", "Barbarian class"),
    ("rm_class_bard",        "/Classes.aspx?ID=3",  "remaster", "class", "Bard class"),
    ("rm_class_champion",    "/Classes.aspx?ID=4",  "remaster", "class", "Champion class (Remaster)"),
    ("rm_class_cleric",      "/Classes.aspx?ID=5",  "remaster", "class", "Cleric class (Remaster)"),
    ("rm_class_druid",       "/Classes.aspx?ID=6",  "remaster", "class", "Druid class"),
    ("rm_class_fighter",     "/Classes.aspx?ID=7",  "remaster", "class", "Fighter class"),
    ("rm_class_gunslinger",  "/Classes.aspx?ID=20", "remaster", "class", "Gunslinger class"),
    ("rm_class_inventor",    "/Classes.aspx?ID=21", "remaster", "class", "Inventor class"),
    ("rm_class_investigator","/Classes.aspx?ID=22", "remaster", "class", "Investigator class"),
    ("rm_class_kineticist",  "/Classes.aspx?ID=26", "remaster", "class", "Kineticist class (Remaster)"),
    ("rm_class_magus",       "/Classes.aspx?ID=23", "remaster", "class", "Magus class"),
    ("rm_class_monk",        "/Classes.aspx?ID=8",  "remaster", "class", "Monk class"),
    ("rm_class_oracle",      "/Classes.aspx?ID=9",  "remaster", "class", "Oracle class"),
    ("rm_class_psychic",     "/Classes.aspx?ID=25", "remaster", "class", "Psychic class"),
    ("rm_class_ranger",      "/Classes.aspx?ID=10", "remaster", "class", "Ranger class"),
    ("rm_class_rogue",       "/Classes.aspx?ID=11", "remaster", "class", "Rogue class"),
    ("rm_class_sorcerer",    "/Classes.aspx?ID=12", "remaster", "class", "Sorcerer class"),
    ("rm_class_summoner",    "/Classes.aspx?ID=24", "remaster", "class", "Summoner class"),
    ("rm_class_swashbuckler","/Classes.aspx?ID=18", "remaster", "class", "Swashbuckler class"),
    ("rm_class_thaumaturge", "/Classes.aspx?ID=27", "remaster", "class", "Thaumaturge class"),
    ("rm_class_witch",       "/Classes.aspx?ID=19", "remaster", "class", "Witch class"),
    ("rm_class_wizard",      "/Classes.aspx?ID=13", "remaster", "class", "Wizard class (Remaster)"),
    ("rm_class_exemplar",    "/Classes.aspx?ID=29", "remaster", "class", "Exemplar class"),
    ("rm_class_animist",     "/Classes.aspx?ID=30", "remaster", "class", "Animist class"),

    # ══ REMASTER: Ancestries ════════════════════════════════════════════════
    ("rm_ancestry_dwarf",    "/Ancestries.aspx?ID=1",  "remaster", "ancestry", "Dwarf ancestry"),
    ("rm_ancestry_elf",      "/Ancestries.aspx?ID=2",  "remaster", "ancestry", "Elf ancestry"),
    ("rm_ancestry_gnome",    "/Ancestries.aspx?ID=3",  "remaster", "ancestry", "Gnome ancestry"),
    ("rm_ancestry_goblin",   "/Ancestries.aspx?ID=4",  "remaster", "ancestry", "Goblin ancestry"),
    ("rm_ancestry_halfelf",  "/Ancestries.aspx?ID=5",  "remaster", "ancestry", "Half-Elf ancestry"),
    ("rm_ancestry_halfling", "/Ancestries.aspx?ID=7",  "remaster", "ancestry", "Halfling ancestry"),
    ("rm_ancestry_halforc",  "/Ancestries.aspx?ID=8",  "remaster", "ancestry", "Half-Orc ancestry"),
    ("rm_ancestry_human",    "/Ancestries.aspx?ID=6",  "remaster", "ancestry", "Human ancestry"),
    ("rm_ancestry_leshy",    "/Ancestries.aspx?ID=14", "remaster", "ancestry", "Leshy ancestry"),
    ("rm_ancestry_catfolk",  "/Ancestries.aspx?ID=17", "remaster", "ancestry", "Catfolk (Amurrun) ancestry"),
    ("rm_ancestry_kobold",   "/Ancestries.aspx?ID=18", "remaster", "ancestry", "Kobold ancestry"),
    ("rm_ancestry_orc",      "/Ancestries.aspx?ID=19", "remaster", "ancestry", "Orc ancestry"),
    ("rm_ancestry_ratfolk",  "/Ancestries.aspx?ID=20", "remaster", "ancestry", "Ratfolk (Ysoki) ancestry"),
    ("rm_ancestry_tengu",    "/Ancestries.aspx?ID=21", "remaster", "ancestry", "Tengu ancestry"),
    ("rm_ancestry_android",  "/Ancestries.aspx?ID=27", "remaster", "ancestry", "Android ancestry"),
    ("rm_ancestry_fleshwarp","/Ancestries.aspx?ID=26", "remaster", "ancestry", "Fleshwarp ancestry"),
    ("rm_ancestry_gnoll",    "/Ancestries.aspx?ID=28", "remaster", "ancestry", "Gnoll ancestry"),
    ("rm_ancestry_kitsune",  "/Ancestries.aspx?ID=30", "remaster", "ancestry", "Kitsune ancestry"),
    ("rm_ancestry_nagaji",   "/Ancestries.aspx?ID=32", "remaster", "ancestry", "Nagaji ancestry"),
    ("rm_ancestry_automaton","/Ancestries.aspx?ID=35", "remaster", "ancestry", "Automaton ancestry"),
    ("rm_ancestry_azarketi", "/Ancestries.aspx?ID=37", "remaster", "ancestry", "Azarketi ancestry"),
    ("rm_ancestry_fetchling","/Ancestries.aspx?ID=38", "remaster", "ancestry", "Fetchling ancestry"),
    ("rm_ancestry_goloma",   "/Ancestries.aspx?ID=39", "remaster", "ancestry", "Goloma ancestry"),
    ("rm_ancestry_grippli",  "/Ancestries.aspx?ID=40", "remaster", "ancestry", "Grippli ancestry"),
    ("rm_ancestry_shisk",    "/Ancestries.aspx?ID=42", "remaster", "ancestry", "Shisk ancestry"),
    ("rm_ancestry_skeleton", "/Ancestries.aspx?ID=44", "remaster", "ancestry", "Skeleton ancestry"),
    ("rm_ancestry_sprite",   "/Ancestries.aspx?ID=45", "remaster", "ancestry", "Sprite ancestry"),
    ("rm_ancestry_strix",    "/Ancestries.aspx?ID=46", "remaster", "ancestry", "Strix ancestry"),
    ("rm_ancestry_poppet",   "/Ancestries.aspx?ID=49", "remaster", "ancestry", "Poppet ancestry"),
    ("rm_ancestry_conrasu",  "/Ancestries.aspx?ID=50", "remaster", "ancestry", "Conrasu ancestry"),
    ("rm_ancestry_kholo",    "/Ancestries.aspx?ID=51", "remaster", "ancestry", "Kholo (Gnoll) ancestry remaster"),
    ("rm_ancestry_aiuvarin", "/Ancestries.aspx?ID=52", "remaster", "ancestry", "Aiuvarin (Half-Elf) ancestry remaster"),
    ("rm_ancestry_dromaar",  "/Ancestries.aspx?ID=53", "remaster", "ancestry", "Dromaar (Half-Orc) ancestry remaster"),

    # ══ REMASTER: Key spell lists (index pages) ═════════════════════════════
    ("rm_spells_all",        "/Spells.aspx",           "remaster", "spell",  "All spells index (Remaster default)"),
    ("rm_spells_arcane",     "/Spells.aspx?Tradition=Arcane",   "remaster", "spell", "Arcane spell list"),
    ("rm_spells_divine",     "/Spells.aspx?Tradition=Divine",   "remaster", "spell", "Divine spell list"),
    ("rm_spells_occult",     "/Spells.aspx?Tradition=Occult",   "remaster", "spell", "Occult spell list"),
    ("rm_spells_primal",     "/Spells.aspx?Tradition=Primal",   "remaster", "spell", "Primal spell list"),
    ("rm_focus_spells_all",  "/Spells.aspx?SpellType=Focus",    "remaster", "spell", "All focus spells"),
    ("rm_rituals_all",       "/Spells.aspx?SpellType=Ritual",   "remaster", "spell", "All rituals"),
    ("rm_cantrips_all",      "/Spells.aspx?Level=0",            "remaster", "spell", "All cantrips"),

    # ══ REMASTER: Feats & Equipment ═════════════════════════════════════════
    ("rm_feats_all",         "/Feats.aspx",            "remaster", "feat",  "All feats index (Remaster)"),
    ("rm_equipment_all",     "/Equipment.aspx",        "remaster", "item",  "All equipment index (Remaster)"),
    ("rm_weapons_all",       "/Weapons.aspx",          "remaster", "item",  "All weapons"),
    ("rm_armor_all",         "/Armor.aspx",            "remaster", "item",  "All armor"),
    ("rm_shields_all",       "/Shields.aspx",          "remaster", "item",  "All shields"),

    # ══ LEGACY: Core Rules ══════════════════════════════════════════════════
    # AoN shows Legacy rules at specific IDs (pre-Remaster IDs)
    ("lg_actions",           "/Rules.aspx?ID=439",     "legacy", "action", "Actions overview (Legacy CRB)"),
    ("lg_basic_actions",     "/Rules.aspx?ID=440",     "legacy", "action", "Basic actions (Legacy)"),
    ("lg_exploration",       "/Rules.aspx?ID=464",     "legacy", "rule",   "Exploration mode (Legacy)"),
    ("lg_downtime",          "/Rules.aspx?ID=479",     "legacy", "rule",   "Downtime mode (Legacy)"),
    ("lg_encounter_rules",   "/Rules.aspx?ID=315",     "legacy", "rule",   "Encounter rules (Legacy)"),
    ("lg_initiative",        "/Rules.aspx?ID=316",     "legacy", "rule",   "Initiative (Legacy)"),
    ("lg_attack_rolls",      "/Rules.aspx?ID=327",     "legacy", "rule",   "Attack rolls (Legacy)"),
    ("lg_damage",            "/Rules.aspx?ID=329",     "legacy", "rule",   "Damage (Legacy)"),
    ("lg_conditions",        "/Conditions.aspx?Legacy=true", "legacy", "condition", "All conditions (Legacy)"),
    ("lg_skills",            "/Skills.aspx",           "legacy", "skill",  "All skills (applies to both)"),
    ("lg_spellcasting",      "/Rules.aspx?ID=636",     "legacy", "rule",   "Spellcasting (Legacy)"),
    ("lg_focus_spells",      "/Rules.aspx?ID=1181",    "legacy", "rule",   "Focus spells (Legacy)"),
    ("lg_rituals",           "/Rules.aspx?ID=406",     "legacy", "rule",   "Rituals (Legacy)"),
    ("lg_alignment",         "/Rules.aspx?ID=1234",    "legacy", "rule",   "Alignment system (Legacy only)"),
    ("lg_death_dying",       "/Rules.aspx?ID=400",     "legacy", "rule",   "Death and dying (Legacy)"),
    ("lg_healing",           "/Rules.aspx?ID=399",     "legacy", "rule",   "Healing (Legacy)"),
    ("lg_perception",        "/Rules.aspx?ID=410",     "legacy", "rule",   "Perception (Legacy)"),
    ("lg_hero_points",       "/Rules.aspx?ID=417",     "legacy", "rule",   "Hero Points (Legacy)"),
    ("lg_bulk",              "/Rules.aspx?ID=502",     "legacy", "rule",   "Bulk and carrying (Legacy)"),
    ("lg_crafting",          "/Rules.aspx?ID=258",     "legacy", "rule",   "Crafting rules (Legacy)"),
    ("lg_runes",             "/Rules.aspx?ID=733",     "legacy", "rule",   "Runes (Legacy)"),
    ("lg_magic_items",       "/Rules.aspx?ID=257",     "legacy", "rule",   "Magic items (Legacy)"),
    ("lg_gm_rules",          "/Rules.aspx?ID=568",     "legacy", "rule",   "GM rules (Legacy)"),
    ("lg_xp_leveling",       "/Rules.aspx?ID=570",     "legacy", "rule",   "XP and leveling (Legacy)"),
    ("lg_encounter_building","/Rules.aspx?ID=583",     "legacy", "rule",   "Encounter building (Legacy)"),
    ("lg_hazards",           "/Rules.aspx?ID=544",     "legacy", "rule",   "Hazards (Legacy)"),
    ("lg_afflictions",       "/Rules.aspx?ID=456",     "legacy", "rule",   "Afflictions (Legacy)"),
    ("lg_persistent_damage", "/Rules.aspx?ID=401",     "legacy", "rule",   "Persistent damage (Legacy)"),
    ("lg_degrees_success",   "/Rules.aspx?ID=319",     "legacy", "rule",   "Degrees of success (Legacy)"),
    ("lg_proficiency",       "/Rules.aspx?ID=258",     "legacy", "rule",   "Proficiency (Legacy)"),
    ("lg_checks",            "/Rules.aspx?ID=316",     "legacy", "rule",   "Checks and DCs (Legacy)"),
    ("lg_hiding",            "/Rules.aspx?ID=422",     "legacy", "rule",   "Hidden and undetected (Legacy)"),
    ("lg_flanking",          "/Rules.aspx?ID=376",     "legacy", "rule",   "Flanking (Legacy)"),
    ("lg_critical_hits",     "/Rules.aspx?ID=330",     "legacy", "rule",   "Critical hits (Legacy)"),
    ("lg_resistance",        "/Rules.aspx?ID=398",     "legacy", "rule",   "Resistance and weakness (Legacy)"),
    ("lg_grapple",           "/Rules.aspx?ID=394",     "legacy", "rule",   "Grapple/Trip/Disarm (Legacy)"),
    ("lg_familiars",         "/Rules.aspx?ID=563",     "legacy", "rule",   "Familiars (Legacy)"),
    ("lg_animal_companions", "/Rules.aspx?ID=1450",    "legacy", "rule",   "Animal companions (Legacy)"),
    ("lg_multiclass",        "/Rules.aspx?ID=479",     "legacy", "rule",   "Multiclass archetypes (Legacy)"),
    ("lg_mounted",           "/Rules.aspx?ID=447",     "legacy", "rule",   "Mounted combat (Legacy)"),

    # Legacy spell and feat lists
    ("lg_spells_all",        "/Spells.aspx?Legacy=true",     "legacy", "spell", "All spells (Legacy)"),
    ("lg_feats_all",         "/Feats.aspx?Legacy=true",      "legacy", "feat",  "All feats (Legacy)"),
    ("lg_equipment_all",     "/Equipment.aspx?Legacy=true",  "legacy", "item",  "All equipment (Legacy)"),

    # ══ BOTH: Content applicable to both editions ════════════════════════════
    ("both_deities",         "/Deities.aspx",          "both", "deity",     "All deities"),
    ("both_planes",          "/Planes.aspx",           "both", "rule",      "Planes of existence"),
    ("both_languages",       "/Rules.aspx?ID=285",     "both", "rule",      "Languages"),
    ("both_hazards",         "/Hazards.aspx",          "both", "rule",      "Hazards list"),
    ("both_vehicles",        "/Vehicles.aspx",         "both", "rule",      "Vehicles"),
    ("both_monsters_all",    "/Monsters.aspx",         "both", "monster",   "All monsters index"),
    ("both_actions_all",     "/Actions.aspx",          "both", "action",    "All actions index"),
    ("both_archetypes_all",  "/Archetypes.aspx",       "both", "archetype", "All archetypes index"),
    ("both_backgrounds",     "/Backgrounds.aspx",      "both", "background","All backgrounds"),
    ("both_domains",         "/Domains.aspx",          "both", "domain",    "Domains list"),
    ("both_sources",         "/Sources.aspx",          "both", "rule",      "All source books listed on AoN"),
]


# ── Git helpers ────────────────────────────────────────────────────────────────

def _clone_or_pull(repo_url: str, target_dir: Path) -> None:
    if target_dir.exists():
        console.print(f"  [cyan]Pulling:[/cyan] {target_dir.name}")
        subprocess.run(["git", "-C", str(target_dir), "pull", "--ff-only"],
                       check=True, capture_output=True)
    else:
        console.print(f"  [cyan]Cloning:[/cyan] {repo_url}")
        subprocess.run(["git", "clone", "--depth=1", repo_url, str(target_dir)], check=True)


def fetch_pf2ools(raw_dir: Path) -> None:
    console.print("\n[bold yellow]Fetching Pf2ools JSON data...[/bold yellow]")
    _clone_or_pull(PTOOLS_REPO, raw_dir / "pf2ools-data")
    console.print("  [green]✓[/green] Pf2ools data ready")


def fetch_srd_markdown(raw_dir: Path) -> None:
    console.print("\n[bold yellow]Fetching SRD Markdown rules text...[/bold yellow]")
    _clone_or_pull(SRD_MD_REPO, raw_dir / "pf2e-srd-markdown")
    console.print("  [green]✓[/green] SRD Markdown ready")


def fetch_foundry(raw_dir: Path) -> None:
    """
    Shallow clone the official Foundry VTT PF2e system repo.

    We use --depth=1 to avoid pulling multi-year history (repo is large).
    Only the packs/pf2e/ directory is used by the chunker.
    """
    console.print("\n[bold yellow]Fetching Foundry VTT PF2e system data...[/bold yellow]")
    target = raw_dir / "pf2e-foundry"

    if target.exists():
        console.print(f"  [cyan]Pulling:[/cyan] {target.name}")
        subprocess.run(
            ["git", "-C", str(target), "pull", "--ff-only"],
            check=True, capture_output=True,
        )
    else:
        console.print(f"  [cyan]Cloning (shallow):[/cyan] {FOUNDRY_REPO}")
        console.print("  [dim]This may take a minute — it's a large repo.[/dim]")
        subprocess.run(
            ["git", "clone", "--depth=1", FOUNDRY_REPO, str(target)],
            check=True,
        )
    console.print("  [green]✓[/green] Foundry VTT PF2e data ready")


def fetch_aon_api(raw_dir: Path, reset: bool = False) -> None:
    """Fetch all 41k+ items from the AoN Elasticsearch API."""
    console.print("\n[bold yellow]Fetching AoN content via Elasticsearch API...[/bold yellow]")
    from ingestion.fetch_aon_api import fetch_all
    fetch_all(raw_dir, reset=reset)


# ── AoN scraper ────────────────────────────────────────────────────────────────

def fetch_aon_pages(raw_dir: Path, force: bool = False) -> None:
    """Scrape every AoN page in AON_PAGES and save as HTML + a metadata sidecar."""
    dest = raw_dir / "aon"
    dest.mkdir(parents=True, exist_ok=True)

    headers = {
        "User-Agent": "pf2e-llm-assistant/2.0 (educational non-commercial project)",
        "Accept": "text/html",
    }

    console.print(f"\n[bold yellow]Fetching {len(AON_PAGES)} AoN pages...[/bold yellow]")

    # Summary table
    table = Table(title="AoN Fetch Plan", show_lines=False, box=None)
    table.add_column("Edition", style="cyan",   width=10)
    table.add_column("Type",    style="magenta", width=12)
    table.add_column("Count",   style="green",   width=8)
    edition_counts: dict[str, dict[str, int]] = {}
    for _, _, ed, ct, _ in AON_PAGES:
        edition_counts.setdefault(ed, {}).setdefault(ct, 0)
        edition_counts[ed][ct] += 1
    for ed, types in sorted(edition_counts.items()):
        for ct, cnt in sorted(types.items()):
            table.add_row(ed, ct, str(cnt))
    console.print(table)

    failed: list[str] = []
    skipped = 0

    for slug, url_path, edition, content_type, description in track(
        AON_PAGES, description="Scraping AoN..."
    ):
        html_file = dest / f"{slug}.html"
        meta_file = dest / f"{slug}.meta.json"

        if html_file.exists() and not force:
            skipped += 1
            continue

        full_url = AON_BASE + url_path
        try:
            resp = httpx.get(full_url, headers=headers, timeout=30, follow_redirects=True)

            # If AoN returns 404 for some remaster class IDs, try to resolve
            # the current class URL by looking up the Classes index page.
            if resp.status_code == 404 and "/Classes.aspx?ID=" in url_path:
                # Derive a simple class name from the slug (e.g. rm_class_kineticist -> kineticist)
                parts = slug.split("_")
                class_name = parts[-1].replace("-", " ")
                index_url = AON_BASE + "/Classes.aspx"
                try:
                    idx = httpx.get(index_url, headers=headers, timeout=30)
                    idx.raise_for_status()
                    # search for an href on the index page that contains the class name
                    import re
                    pattern = re.compile(r'href="([^"]*Classes\.aspx[^"]*)"[^>]*>[^<]*' + re.escape(class_name) + r'[^<]*<', re.IGNORECASE)
                    m = pattern.search(idx.text)
                    if m:
                        alt_path = m.group(1)
                        # some links may be relative; ensure leading slash
                        if not alt_path.startswith("/"):
                            alt_path = "/" + alt_path
                        alt_url = AON_BASE + alt_path
                        resp = httpx.get(alt_url, headers=headers, timeout=30, follow_redirects=True)
                except Exception:
                    pass

            resp.raise_for_status()
            html_file.write_text(resp.text, encoding="utf-8")

            import json
            meta_file.write_text(json.dumps({
                "slug": slug,
                "url": str(resp.url) if hasattr(resp, 'url') else full_url,
                "edition": edition,
                "content_type": content_type,
                "description": description,
            }, indent=2), encoding="utf-8")

            # Be polite to the server
            time.sleep(0.4)

        except Exception as exc:
            failed.append(f"{slug}: {exc}")

    console.print(f"  [green]✓[/green] Done. Skipped (cached): {skipped}, Failed: {len(failed)}")
    if failed:
        console.print(f"  [yellow]Failed pages ({len(failed)}):[/yellow]")
        for f in failed[:10]:
            console.print(f"    [dim]{f}[/dim]")


# ── Entry point ────────────────────────────────────────────────────────────────

def main(
    raw_dir: Path   = Path("./data/raw"),
    skip_git: bool  = False,
    skip_aon: bool  = False,
    skip_api: bool  = False,
    force_aon: bool = False,
    reset_api: bool = False,
    foundry: bool   = False,
) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    console.rule("[bold blue]PF2e Data Fetch — Full Knowledge Base[/bold blue]")

    # ── 1. AoN Elasticsearch API (primary source — full rules text) ────────────
    if not skip_api:
        fetch_aon_api(raw_dir, reset=reset_api)

    # ── 2. Git-based sources ───────────────────────────────────────────────────
    if not skip_git:
        fetch_pf2ools(raw_dir)
        fetch_srd_markdown(raw_dir)

    # ── 3. Optional: Foundry VTT PF2e system ──────────────────────────────────
    if foundry:
        fetch_foundry(raw_dir)

    # ── 4. AoN HTML index pages (supplementary) ───────────────────────────────
    if not skip_aon:
        fetch_aon_pages(raw_dir, force=force_aon)

    console.print("\n[bold green]✓ All data fetched![/bold green]")
    console.print("Next: [bold]python -m ingestion.pipeline --reset[/bold]\n")


if __name__ == "__main__":
    import typer
    typer.run(main)
