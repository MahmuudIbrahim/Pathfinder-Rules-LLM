"""
Fetches all PF2e content from the Archives of Nethys Elasticsearch API.

AoN exposes an Elasticsearch backend at:
    https://elasticsearch.aonprd.com/aon/_search

This script fetches full rules text for all content types (spells, feats,
conditions, actions, creatures, equipment, etc.) and saves JSONL files —
one per category — in data/raw/aon_api/.

Run this once to populate the cache. Re-run with --reset to refresh.

Usage:
    python -m ingestion.fetch_aon_api
    python -m ingestion.fetch_aon_api --reset
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx
from rich.console import Console
from rich.table import Table

sys.path.insert(0, str(Path(__file__).parent.parent))

console = Console()

ES_URL    = "https://elasticsearch.aonprd.com/aon/_search"
DELAY_SEC  = 0.4          # polite pause between requests

# Fields we need — keep payload small
_FIELDS = [
    "name", "url", "category", "type",
    "text",
    "source_raw", "primary_source", "source_category",
    "level", "trait_raw", "rarity",
    "actions", "tradition", "school",
]


# ── Helpers ────────────────────────────────────────────────────────────────────

def _get_categories() -> dict[str, int]:
    """Return {category: doc_count} for everything in the index."""
    payload = {
        "size": 0,
        "aggs": {"cats": {"terms": {"field": "category", "size": 300}}},
    }
    resp = httpx.post(ES_URL, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return {
        b["key"]: b["doc_count"]
        for b in data["aggregations"]["cats"]["buckets"]
    }


def _fetch_category(category: str) -> list[dict]:
    """Fetch every document for a category.

    All 93 AoN categories have ≤ 10 000 items (max: feat=8219), so a single
    request with size=10000 is sufficient.  If a future category exceeds that
    limit, we fall back to from/size pagination.
    """
    items: list[dict] = []
    from_offset = 0
    page_size   = 9_999     # ES default max_result_window is 10 000

    while True:
        payload: dict = {
            "query":   {"term": {"category": category}},
            "size":    page_size,
            "from":    from_offset,
            "_source": _FIELDS,
        }

        resp = httpx.post(ES_URL, json=payload, timeout=60)
        resp.raise_for_status()
        hits = resp.json()["hits"]["hits"]
        if not hits:
            break

        for hit in hits:
            src = hit["_source"]
            src["_es_id"] = hit["_id"]
            items.append(src)

        if len(hits) < page_size:
            break                       # last (or only) page

        from_offset += page_size        # get next page
        time.sleep(DELAY_SEC)

    return items


# ── Main fetch ─────────────────────────────────────────────────────────────────

def fetch_all(raw_dir: Path, reset: bool = False) -> None:
    dest = raw_dir / "aon_api"
    dest.mkdir(parents=True, exist_ok=True)

    console.print("\n[bold yellow]Fetching AoN content via Elasticsearch API…[/bold yellow]")
    console.print(f"  Destination: [cyan]{dest}[/cyan]")

    categories = _get_categories()
    total_docs = sum(categories.values())
    console.print(
        f"  [cyan]{len(categories)}[/cyan] categories, "
        f"[cyan]{total_docs:,}[/cyan] total documents\n"
    )

    # Print a quick summary table
    table = Table(title="AoN API Catalogue", show_lines=False, box=None)
    table.add_column("Category",   style="cyan",   width=30)
    table.add_column("Docs",       style="green",  width=8)
    table.add_column("Cached?",    style="yellow", width=8)
    for cat, cnt in sorted(categories.items(), key=lambda x: -x[1]):
        cached = "yes" if (dest / f"{cat}.jsonl").exists() and not reset else ""
        table.add_row(cat, str(cnt), cached)
    console.print(table)
    console.print()

    fetched_total = 0
    skipped_total = 0

    for category, expected in sorted(categories.items(), key=lambda x: -x[1]):
        out_file = dest / f"{category}.jsonl"

        if out_file.exists() and not reset:
            skipped_total += expected
            continue

        console.print(f"  Fetching [bold cyan]{category}[/bold cyan] (~{expected} docs)…")
        items = _fetch_category(category)

        with out_file.open("w", encoding="utf-8") as f:
            for item in items:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

        fetched_total += len(items)
        console.print(f"    [green]✓[/green] {len(items)} saved → {out_file.name}")
        time.sleep(DELAY_SEC)

    console.print(
        f"\n[bold green]✓ Done![/bold green]  "
        f"Fetched [cyan]{fetched_total:,}[/cyan] docs.  "
        f"Skipped (cached) [dim]{skipped_total:,}[/dim]."
    )
    console.print("Next: [bold]python -m ingestion.pipeline[/bold]  (add [yellow]--reset[/yellow] to rebuild the vector store)\n")


# ── Entry point ────────────────────────────────────────────────────────────────

def main(
    raw_dir: Path = Path("./data/raw"),
    reset: bool   = False,
) -> None:
    fetch_all(raw_dir, reset=reset)


if __name__ == "__main__":
    import typer
    typer.run(main)
