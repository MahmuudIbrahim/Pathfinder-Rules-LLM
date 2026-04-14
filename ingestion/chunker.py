"""
Converts raw PF2e source data into clean, richly-tagged text chunks.

Every chunk carries:
    {
        "id":       str,   # stable content hash
        "text":     str,   # text to embed
        "metadata": {
            "source":       str,   # "aon" | "pf2ools" | "srd_markdown"
            "edition":      str,   # "remaster" | "legacy" | "both"
            "content_type": str,   # "spell" | "feat" | "condition" | "rule" | ...
            "category":     str,   # file-level category (e.g. "condition", "rules")
            "name":         str,   # entry name
            "book_code":    str,   # e.g. "PC", "CRB", "" if unknown
            "book_name":    str,   # full book name
            "url":          str,   # source URL (if from AoN)
            "chunk_index":  int,   # 0-based chunk number within the entry
        }
    }
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterator

from rich.console import Console

from ingestion.sources import (
    BOOKS, detect_content_type, detect_edition, book_info,
    REMASTER_BOOK_CODES, LEGACY_BOOK_CODES,
)

console = Console()

MAX_CHUNK_CHARS = 1_400
OVERLAP_CHARS   = 180


# ── Utilities ─────────────────────────────────────────────────────────────────

def _uid(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()[:16]


def _split_text(text: str, max_chars: int = MAX_CHUNK_CHARS,
                overlap: int = OVERLAP_CHARS) -> list[str]:
    text = text.strip()
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + max_chars
        if end >= len(text):
            chunks.append(text[start:])
            break
        # Only split at a separator if it would still advance start forward.
        # Require idx > start + overlap so that end - overlap > start (no infinite loop).
        min_idx = start + overlap
        for sep in ("\n\n", "\n", ". ", " "):
            idx = text.rfind(sep, min_idx, end)
            if idx != -1:
                end = idx + len(sep)
                break
        chunks.append(text[start:end])
        start = end - overlap
    return chunks


def _make_chunk(text: str, idx: int, metadata: dict) -> dict:
    return {
        "id": _uid(f"{metadata.get('source')}|{metadata.get('name')}|{idx}|{text[:60]}"),
        "text": text,
        "metadata": {k: str(v) for k, v in metadata.items()},
    }


# ── AoN HTML → clean text ─────────────────────────────────────────────────────

# AoN book source abbreviation patterns in page content
_BOOK_PATTERN = re.compile(
    r'\b(Player Core 2?|GM Core|Monster Core|Core Rulebook|Advanced Player\'s Guide|'
    r'Secrets of Magic|Guns &amp; Gears|Guns &amp; Gears|Book of the Dead|Dark Archive|'
    r'Rage of Elements|Bestiary(?: 2| 3)?|Gamemastery Guide|Divine Mysteries|'
    r'Howl of the Wild|War of Immortals|Lost Omens[^<,]{0,40})\b',
    re.IGNORECASE,
)

_BOOK_NAME_TO_CODE: dict[str, str] = {
    v["name"].lower(): k for k, v in BOOKS.items()
}

def _book_name_to_code(name: str) -> str:
    return _BOOK_NAME_TO_CODE.get(name.lower().strip(), "")

def _detect_book_from_text(text: str) -> tuple[str, str]:
    """Return (book_code, book_name) by scanning text for book name mentions."""
    m = _BOOK_PATTERN.search(text)
    if m:
        name = m.group(0).strip()
        code = _book_name_to_code(name)
        return code, name
    return "", ""


def _html_to_text(html: str) -> str:
    """Convert AoN HTML to clean plain text, preserving semantic structure."""
    # Remove scripts and styles
    html = re.sub(r"<(script|style|nav|header|footer)[^>]*>.*?</(script|style|nav|header|footer)>",
                  "", html, flags=re.DOTALL | re.IGNORECASE)
    # Remove AoN navigation / sidebar cruft (site-specific)
    html = re.sub(r'<div[^>]*id="[^"]*(?:nav|menu|sidebar|footer|header|breadcrumb)[^"]*"[^>]*>.*?</div>',
                  "", html, flags=re.DOTALL | re.IGNORECASE)
    # Block elements → newlines
    html = re.sub(r"<(br|/p|/div|/li|/tr|/td|/th)[^>]*>", "\n", html, flags=re.IGNORECASE)
    html = re.sub(r"<(h[1-6])[^>]*>(.*?)</\1>",
                  lambda m: f"\n## {m.group(2)}\n", html, flags=re.IGNORECASE | re.DOTALL)
    # Strip all remaining tags
    html = re.sub(r"<[^>]+>", "", html)
    # HTML entities
    html = html.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">") \
               .replace("&nbsp;", " ").replace("&mdash;", "—").replace("&ndash;", "–") \
               .replace("&#39;", "'").replace("&quot;", '"')
    # Collapse whitespace
    html = re.sub(r"[ \t]+", " ", html)
    html = re.sub(r"\n{3,}", "\n\n", html)
    return html.strip()


def chunk_aon_page(html_file: Path, meta_file: Path | None = None) -> Iterator[dict]:
    """Yield chunks from a single AoN HTML page with its sidecar metadata."""
    try:
        raw_html = html_file.read_text(encoding="utf-8")
    except Exception:
        return

    # Load sidecar metadata if available
    page_meta: dict = {}
    if meta_file and meta_file.exists():
        try:
            page_meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            pass

    text = _html_to_text(raw_html)
    if len(text) < 80:
        return

    # Determine edition from sidecar or detect from content
    edition = page_meta.get("edition") or detect_edition(text)
    content_type = page_meta.get("content_type") or detect_content_type(text, str(html_file))
    url = page_meta.get("url", "")
    description = page_meta.get("description", html_file.stem)
    name = description or html_file.stem.replace("_", " ").title()

    # Try to detect book from content
    book_code, book_name = _detect_book_from_text(text)
    if not book_code and edition == "remaster":
        # Default remaster book by content type
        book_code = {"class": "PC", "spell": "PC", "ancestry": "PC",
                     "feat": "PC", "monster": "MC", "rule": "GMC"}.get(content_type, "PC")
    if not book_name and book_code:
        book_name = BOOKS.get(book_code, {}).get("name", "")

    base_meta = {
        "source":       "archives_of_nethys",
        "edition":      edition,
        "content_type": content_type,
        "category":     content_type,
        "name":         name,
        "book_code":    book_code,
        "book_name":    book_name,
        "url":          url,
    }

    # For list/index pages, try to split by sub-entries (##-separated sections)
    sections = re.split(r"\n##\s+", text)
    if len(sections) > 3:
        # This is an index page — emit each section as its own entry
        for section in sections:
            section = section.strip()
            if len(section) < 60:
                continue
            # Use first line as the section name
            lines = section.split("\n", 1)
            section_name = lines[0].strip()[:80]
            section_text = section

            # Detect edition/book within the section
            sec_edition = detect_edition(section_text, book_code) if not page_meta.get("edition") else edition
            sec_meta = {**base_meta, "name": section_name, "edition": sec_edition}

            for i, chunk in enumerate(_split_text(section_text)):
                yield _make_chunk(chunk, i, {**sec_meta, "chunk_index": i})
    else:
        # Single-topic page — chunk normally
        for i, chunk in enumerate(_split_text(text)):
            yield _make_chunk(chunk, i, {**base_meta, "chunk_index": i})


def chunk_aon_dir(aon_dir: Path) -> Iterator[dict]:
    """Yield all chunks from the AoN cache directory."""
    html_files = sorted(aon_dir.glob("*.html"))
    console.print(f"  Found [cyan]{len(html_files)}[/cyan] AoN HTML files")
    for html_file in html_files:
        meta_file = html_file.with_suffix("").with_suffix(".meta.json")
        yield from chunk_aon_page(html_file, meta_file if meta_file.exists() else None)


# ── Pf2ools JSON bundles ──────────────────────────────────────────────────────

def _pf2ools_entry_to_text(entry: dict) -> str:
    parts: list[str] = []
    name = entry.get("name", entry.get("title", ""))
    entry_type = entry.get("type", "")
    if name:
        parts.append(f"# {name}" + (f" ({entry_type})" if entry_type else ""))

    data = entry.get("data", entry)
    for key in ("description", "entries", "text", "summary", "effect"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
        elif isinstance(val, list):
            parts.append("\n".join(str(v) for v in val if v))

    skip = {"description", "entries", "text", "summary", "effect",
            "type", "name", "title", "id", "_id"}
    for k, v in data.items():
        if k in skip:
            continue
        if isinstance(v, (str, int, float, bool)):
            parts.append(f"{k}: {v}")
        elif isinstance(v, list) and all(isinstance(i, str) for i in v):
            parts.append(f"{k}: {', '.join(v)}")

    return "\n".join(parts)


def chunk_pf2ools_bundle(bundle_path: Path) -> Iterator[dict]:
    try:
        data = json.loads(bundle_path.read_text(encoding="utf-8"))
    except Exception as exc:
        console.print(f"  [red]✗ {bundle_path.name}:[/red] {exc}")
        return

    entries = data if isinstance(data, list) else [data]
    category = bundle_path.stem  # e.g. "condition", "skill"
    content_type = detect_content_type("", category)

    # Determine edition from bundle path (core vs. remaster)
    path_str = str(bundle_path).lower()
    if "remaster" in path_str:
        default_edition = "remaster"
    elif "legacy" in path_str:
        default_edition = "legacy"
    else:
        default_edition = "both"   # pf2ools core data applies to both

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        text = _pf2ools_entry_to_text(entry)
        if not text.strip():
            continue
        name = entry.get("name", entry.get("title", "unknown"))

        # Detect source book from entry metadata
        sources = entry.get("data", {}).get("sources", [])
        book_code = ""
        book_name = ""
        edition = default_edition
        if isinstance(sources, list) and sources:
            first_source = sources[0] if isinstance(sources[0], str) else sources[0].get("ID", "")
            book_code = first_source.upper()
            bi = book_info(book_code)
            book_name = bi.get("name", "")
            edition = bi.get("edition", default_edition)
        else:
            edition = detect_edition(text)

        base_meta = {
            "source":       "pf2ools",
            "edition":      edition,
            "content_type": content_type,
            "category":     category,
            "name":         name,
            "book_code":    book_code,
            "book_name":    book_name,
            "url":          "",
        }

        for i, chunk in enumerate(_split_text(text)):
            yield _make_chunk(chunk, i, {**base_meta, "chunk_index": i})


def chunk_pf2ools_dir(pf2ools_root: Path) -> Iterator[dict]:
    bundles_dir = pf2ools_root / "bundles" / "byDatatype"
    if not bundles_dir.exists():
        console.print(f"  [yellow]No bundles dir at {bundles_dir}[/yellow]")
        return
    for json_file in sorted(bundles_dir.rglob("*.json")):
        console.print(f"  Parsing [cyan]{json_file.relative_to(pf2ools_root)}[/cyan]")
        yield from chunk_pf2ools_bundle(json_file)


# ── SRD Markdown ──────────────────────────────────────────────────────────────

def _clean_markdown(md: str) -> str:
    md = re.sub(r"^---\n.*?\n---\n", "", md, flags=re.DOTALL)
    md = re.sub(r"```dataview.*?```", "", md, flags=re.DOTALL)
    md = re.sub(r"!\[\[.*?\]\]", "", md)
    md = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", md)
    md = re.sub(r"\[\[([^\]]+)\]\]", r"\1", md)
    md = re.sub(r"<[^>]+>", "", md)
    return md.strip()


def chunk_srd_markdown_dir(srd_root: Path) -> Iterator[dict]:
    md_files = list(srd_root.rglob("*.md"))
    console.print(f"  Found [cyan]{len(md_files)}[/cyan] markdown files")

    for md_file in md_files:
        try:
            raw = md_file.read_text(encoding="utf-8")
        except Exception:
            continue

        text = _clean_markdown(raw)
        if len(text) < 50:
            continue

        rel = md_file.relative_to(srd_root)
        category = rel.parts[0] if len(rel.parts) > 1 else "rules"
        name = md_file.stem.replace("-", " ").replace("_", " ").title()
        content_type = detect_content_type(text, str(rel))

        # SRD Markdown is mainly Legacy CRB content (last release Aug 2023)
        edition = detect_edition(text)

        base_meta = {
            "source":       "srd_markdown",
            "edition":      edition,
            "content_type": content_type,
            "category":     category,
            "name":         name,
            "book_code":    "CRB",
            "book_name":    "Core Rulebook (SRD)",
            "url":          "",
        }

        for i, chunk in enumerate(_split_text(text)):
            yield _make_chunk(chunk, i, {**base_meta, "chunk_index": i})


# ── AoN Elasticsearch API JSON Lines ─────────────────────────────────────────

# Map AoN ES category names → our content_type vocabulary
_AON_API_CATEGORY_MAP: dict[str, str] = {
    "spell":              "spell",
    "feat":               "feat",
    "action":             "action",
    "rules":              "rule",
    "condition":          "condition",
    "trait":              "trait",
    "background":         "background",
    "archetype":          "archetype",
    "ancestry":           "ancestry",
    "heritage":           "ancestry",
    "class":              "class",
    "class-feature":      "class",
    "deity":              "deity",
    "creature":           "monster",
    "creature-family":    "monster",
    "creature-ability":   "monster",
    "hazard":             "hazard",
    "equipment":          "item",
    "weapon":             "item",
    "armor":              "item",
    "shield":             "item",
    "skill":              "skill",
    "familiar-ability":   "rule",
    "vehicle":            "vehicle",
    "language":           "rule",
    "domain":             "domain",
    "curse":              "rule",
    "disease":            "rule",
    "sidebar":            "rule",
    "ritual":             "spell",
    "mythic-calling":     "rule",
    "cause":              "class",
    "mystery":            "class",
    "bloodline":          "class",
    "patron":             "class",
    "instinct":           "class",
    "way":                "class",
    "racket":             "class",
    "muse":               "class",
    "doctrine":           "class",
    "druidic-order":      "class",
    "eidolon":            "class",
    "apparition":         "class",
    "lesson":             "class",
    "item-bonus":         "rule",
    "category-page":      "rule",
    "article":            "rule",
}

# Books that are Remaster-only
_REMASTER_SOURCES = {
    "Player Core", "GM Core", "Monster Core", "Player Core 2",
    "Divine Mysteries", "Howl of the Wild", "War of Immortals",
    "Lost Omens: Tian Xia Character Guide", "NPC Core",
    "Pathfinder NPC Core", "Monster Core 2",
}
# Books that are Legacy-only
_LEGACY_SOURCES = {
    "Core Rulebook", "Advanced Player's Guide", "Gamemastery Guide",
    "Secrets of Magic", "Guns & Gears", "Book of the Dead", "Dark Archive",
    "Rage of Elements", "Bestiary", "Bestiary 2", "Bestiary 3",
    "Lost Omens Ancestry Guide", "Lost Omens Character Guide",
    "Lost Omens Legends", "Lost Omens World Guide",
}


def _edition_from_sources(source_list: list[str], primary: str) -> str:
    """Determine edition from a list of source book names."""
    all_srcs = set(source_list) | ({primary} if primary else set())
    has_rm  = bool(all_srcs & _REMASTER_SOURCES)
    has_leg = bool(all_srcs & _LEGACY_SOURCES)
    if has_rm and not has_leg:
        return "remaster"
    if has_leg and not has_rm:
        return "legacy"
    return "both"


def _clean_aon_api_text(text: str) -> str:
    """Clean AoN API text field: strip XML-like tags, markdown links, fix entities."""
    # Remove AoN XML-style tags: <title ...>, <trait ...>, <actions ...>, etc.
    text = re.sub(r"<[^>]{1,200}>", " ", text)
    # Remove markdown links [text](url) → text
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Remove loose markdown link refs like [Foo](/Bar.aspx?ID=1)
    text = re.sub(r"\[([^\]]+)\]\(/[^)]+\)", r"\1", text)
    # Fix common HTML entities
    text = (text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&nbsp;", " ").replace("&#39;", "'").replace("&quot;", '"')
                .replace("&mdash;", "—").replace("&ndash;", "–"))
    # Collapse excess whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_aon_api_file(jsonl_file: Path) -> Iterator[dict]:
    """Yield chunks from one AoN API JSONL category file."""
    category = jsonl_file.stem
    content_type = _AON_API_CATEGORY_MAP.get(category, "rule")

    with jsonl_file.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue

            raw_text = item.get("text", "").strip()
            if not raw_text or len(raw_text) < 30:
                continue
            text = _clean_aon_api_text(raw_text)

            name = item.get("name", "Unknown")
            url  = item.get("url", "")
            if url and not url.startswith("http"):
                url = "https://2e.aonprd.com" + url

            raw_sources = item.get("source_raw", []) or []
            if isinstance(raw_sources, str):
                raw_sources = [raw_sources]
            primary = item.get("primary_source", "") or ""

            edition     = _edition_from_sources(raw_sources, primary)
            book_name   = primary or (raw_sources[0] if raw_sources else "")

            base_meta = {
                "source":       "archives_of_nethys",
                "edition":      edition,
                "content_type": content_type,
                "category":     category,
                "name":         name,
                "book_code":    "",
                "book_name":    book_name,
                "url":          url,
            }

            for i, chunk in enumerate(_split_text(text)):
                yield _make_chunk(chunk, i, {**base_meta, "chunk_index": i})


def chunk_aon_api_dir(api_dir: Path) -> Iterator[dict]:
    """Yield all chunks from the AoN API JSONL cache directory."""
    jsonl_files = sorted(api_dir.glob("*.jsonl"))
    console.print(f"  Found [cyan]{len(jsonl_files)}[/cyan] AoN API category files")
    total = 0
    for jf in jsonl_files:
        cat_count = 0
        for chunk in chunk_aon_api_file(jf):
            cat_count += 1
            yield chunk
        total += cat_count
    console.print(f"  AoN API: [green]{total}[/green] chunks emitted")


# ── Foundry VTT PF2e system packs ─────────────────────────────────────────────

def _html_desc_to_text(html: str) -> str:
    """Strip HTML tags from a Foundry description field."""
    # Remove common Foundry enricher syntax like @UUID[...]{label}
    html = re.sub(r"@\w+\[[^\]]+\]\{([^}]+)\}", r"\1", html)
    html = re.sub(r"@\w+\[[^\]]+\]", "", html)
    # Block elements → newlines
    html = re.sub(
        r"<(br|/p|/div|/li|/tr|/td|/th|/blockquote|/h[1-6])[^>]*>",
        "\n", html, flags=re.IGNORECASE,
    )
    html = re.sub(r"<(h[1-6])[^>]*>(.*?)</\1>",
                  lambda m: f"\n## {m.group(2)}\n",
                  html, flags=re.IGNORECASE | re.DOTALL)
    html = re.sub(r"<[^>]+>", "", html)
    html = html.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">") \
               .replace("&nbsp;", " ").replace("&mdash;", "—").replace("&ndash;", "–") \
               .replace("&#39;", "'").replace("&quot;", '"')
    html = re.sub(r"[ \t]+", " ", html)
    html = re.sub(r"\n{3,}", "\n\n", html)
    return html.strip()


# Map Foundry document types to our content_type vocabulary
_FOUNDRY_TYPE_MAP: dict[str, str] = {
    "spell":       "spell",
    "feat":        "feat",
    "action":      "action",
    "condition":   "condition",
    "ancestry":    "ancestry",
    "heritage":    "ancestry",
    "background":  "background",
    "class":       "class",
    "archetype":   "archetype",
    "deity":       "deity",
    "equipment":   "item",
    "weapon":      "item",
    "armor":       "item",
    "shield":      "item",
    "npc":         "monster",
    "vehicle":     "vehicle",
    "hazard":      "hazard",
    "familiarAbility": "rule",
    "campaignFeature": "rule",
    "kingdom":     "rule",
}

# Foundry pack folder names that we skip (Foundry-mechanical, not rules text)
_FOUNDRY_SKIP_PACKS = {
    "action-macros", "bestiary-effects", "campaign-effects",
    "equipment-effects", "feat-effects", "other-effects", "spell-effects",
    "boons-and-curses", "macros", "rollable-tables", "iconics",
    "paizo-pregens", "criticaldeck", "stand-alone-adventures",
}


def chunk_foundry_pack_file(json_file: Path) -> Iterator[dict]:
    """Yield chunks from a single Foundry VTT JSON document file."""
    try:
        data = json.loads(json_file.read_text(encoding="utf-8"))
    except Exception:
        return

    # Foundry files can be a list (older format) or single object
    entries = data if isinstance(data, list) else [data]

    for entry in entries:
        if not isinstance(entry, dict):
            continue

        doc_type = entry.get("type", "")
        name     = entry.get("name", "")
        if not name or name.startswith("_"):
            continue  # skip template / private entries

        system = entry.get("system", {})

        # Extract description HTML → plain text
        # Guard against fields being strings instead of dicts in some Foundry docs
        def _sf(d: object, *keys: str) -> str:
            for k in keys:
                if not isinstance(d, dict):
                    return ""
                d = d.get(k, {})
            return d if isinstance(d, str) else ""

        desc_html = (
            _sf(system, "description", "value")
            or _sf(system, "details", "description", "value")
            or _sf(system, "details", "publicNotes")
            or ""
        )
        text = _html_desc_to_text(desc_html).strip()
        if not text or len(text) < 30:
            continue

        # Prepend name + type for richer embedding
        text = f"{name}\n{text}"

        # Source / edition
        pub = system.get("publication", system.get("source", {})) or {}
        if isinstance(pub, str):
            book_name = pub
            is_rm     = False
        else:
            book_name = pub.get("title", "") or pub.get("value", "")
            is_rm     = pub.get("remaster", False)

        if is_rm or book_name in _REMASTER_SOURCES:
            edition = "remaster"
        elif book_name in _LEGACY_SOURCES:
            edition  = "legacy"
        else:
            edition  = "both"

        content_type = _FOUNDRY_TYPE_MAP.get(doc_type, "rule")

        base_meta = {
            "source":       "foundry_pf2e",
            "edition":      edition,
            "content_type": content_type,
            "category":     doc_type or "rule",
            "name":         name,
            "book_code":    "",
            "book_name":    book_name,
            "url":          "",        # Foundry docs have no canonical AoN URL
        }

        for i, chunk in enumerate(_split_text(text)):
            yield _make_chunk(chunk, i, {**base_meta, "chunk_index": i})


def chunk_foundry_dir(foundry_root: Path) -> Iterator[dict]:
    """
    Yield chunks from a shallow clone of the foundryvtt/pf2e repository.

    Expects the repo to be at foundry_root (i.e. foundry_root/packs/pf2e/).
    Skips mechanical-only packs (effects, macros, etc.).
    """
    packs_dir = foundry_root / "packs" / "pf2e"
    if not packs_dir.exists():
        console.print(f"  [yellow]Foundry packs not found at {packs_dir}[/yellow]")
        return

    pack_dirs = [d for d in sorted(packs_dir.iterdir())
                 if d.is_dir() and d.name not in _FOUNDRY_SKIP_PACKS]

    console.print(f"  Found [cyan]{len(pack_dirs)}[/cyan] Foundry packs to process")

    total = 0
    for pack_dir in pack_dirs:
        for json_file in pack_dir.rglob("*.json"):
            if json_file.name.startswith("_"):
                continue
            for chunk in chunk_foundry_pack_file(json_file):
                total += 1
                yield chunk

    console.print(f"  Foundry: [green]{total}[/green] chunks emitted")


# ── Aggregate ─────────────────────────────────────────────────────────────────

def all_chunks(raw_dir: Path) -> Iterator[dict]:
    """Yield all chunks from every data source present in raw_dir."""

    # 1. AoN Elasticsearch API (richest source — full rules text for all items)
    aon_api_dir = raw_dir / "aon_api"
    if aon_api_dir.exists() and any(aon_api_dir.glob("*.jsonl")):
        console.print("\n[bold yellow]Chunking AoN API data (full rules text)...[/bold yellow]")
        yield from chunk_aon_api_dir(aon_api_dir)
    else:
        console.print(f"[dim]Skipping AoN API (not found at {aon_api_dir} — run fetch_aon_api first)[/dim]")

    # 2. Foundry VTT PF2e system packs (shallow clone of foundryvtt/pf2e)
    foundry_dir = raw_dir / "pf2e-foundry"
    if foundry_dir.exists() and (foundry_dir / "packs").exists():
        console.print("\n[bold yellow]Chunking Foundry VTT PF2e packs...[/bold yellow]")
        yield from chunk_foundry_dir(foundry_dir)
    else:
        console.print(f"[dim]Skipping Foundry (not found at {foundry_dir} — run fetch_data --foundry)[/dim]")

    # 3. AoN HTML pages (curated list — now supplementary)
    aon_dir = raw_dir / "aon"
    if aon_dir.exists() and any(aon_dir.glob("*.html")):
        console.print("\n[bold yellow]Chunking AoN HTML pages (curated index pages)...[/bold yellow]")
        yield from chunk_aon_dir(aon_dir)
    else:
        console.print(f"[dim]Skipping AoN HTML (not found at {aon_dir})[/dim]")

    # 4. Pf2ools JSON bundles (conditions, skills, backgrounds, etc.)
    pf2ools_dir = raw_dir / "pf2ools-data"
    if pf2ools_dir.exists():
        console.print("\n[bold yellow]Chunking Pf2ools JSON data...[/bold yellow]")
        yield from chunk_pf2ools_dir(pf2ools_dir)
    else:
        console.print(f"[dim]Skipping Pf2ools (not found at {pf2ools_dir})[/dim]")

    # 5. SRD Markdown (legacy CRB rules text)
    srd_dir = raw_dir / "pf2e-srd-markdown"
    if srd_dir.exists():
        console.print("\n[bold yellow]Chunking SRD Markdown...[/bold yellow]")
        yield from chunk_srd_markdown_dir(srd_dir)
    else:
        console.print(f"[dim]Skipping SRD Markdown (not found at {srd_dir})[/dim]")
