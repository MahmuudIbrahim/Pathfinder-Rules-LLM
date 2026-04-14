"""
Full ingestion pipeline: chunk all data → embed → store in ChromaDB.

Usage:
    python -m ingestion.pipeline
    python -m ingestion.pipeline --reset   # wipe and rebuild the vector store
"""
import sys
from pathlib import Path
from typing import Generator

import chromadb
from chromadb.utils import embedding_functions
from rich.console import Console
from rich.progress import (
    BarColumn, MofNCompleteColumn, Progress, SpinnerColumn,
    TextColumn, TimeElapsedColumn,
)

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import settings
from ingestion.chunker import all_chunks

# Force UTF-8 on Windows to avoid cp1252 errors from Rich spinner characters
if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

console = Console()

BATCH_SIZE = 64   # number of chunks to embed and upsert at once


def get_embedding_function():
    """Return the ChromaDB embedding function based on settings."""
    if settings.embedding_provider == "openai":
        console.print(f"  Using [cyan]OpenAI[/cyan] embeddings ({settings.embedding_model})")
        return embedding_functions.OpenAIEmbeddingFunction(
            api_key=settings.openai_api_key,
            model_name="text-embedding-3-small",
        )
    else:
        console.print(f"  Using [cyan]local sentence-transformers[/cyan] ({settings.embedding_model})")
        return embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=settings.embedding_model,
        )


def get_collection(reset: bool = False) -> chromadb.Collection:
    """Get or create the ChromaDB collection."""
    settings.chroma_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(settings.chroma_path))

    ef = get_embedding_function()

    if reset:
        try:
            client.delete_collection(settings.chroma_collection)
            console.print(f"  [yellow]Deleted existing collection:[/yellow] {settings.chroma_collection}")
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=settings.chroma_collection,
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"},
    )
    return collection


def run_pipeline(raw_dir: Path, reset: bool = False) -> None:
    console.rule("[bold blue]PF2e Ingestion Pipeline[/bold blue]")
    console.print(f"  Raw data dir : [cyan]{raw_dir}[/cyan]")
    console.print(f"  Chroma dir   : [cyan]{settings.chroma_path}[/cyan]")
    console.print(f"  Collection   : [cyan]{settings.chroma_collection}[/cyan]")

    collection = get_collection(reset=reset)
    existing = collection.count()
    console.print(f"  Existing docs: [yellow]{existing}[/yellow]\n")

    # Collect all chunks into batches
    batch_ids: list[str] = []
    batch_texts: list[str] = []
    batch_metas: list[dict] = []
    total_added = 0
    seen_ids: set[str] = set()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Processing chunks...", total=None)

        for chunk in all_chunks(raw_dir):
            cid = chunk["id"]
            if cid in seen_ids:
                continue
            seen_ids.add(cid)

            batch_ids.append(cid)
            batch_texts.append(chunk["text"])
            # ChromaDB metadata values must be str/int/float/bool
            batch_metas.append({k: str(v) for k, v in chunk["metadata"].items()})

            if len(batch_ids) >= BATCH_SIZE:
                collection.upsert(
                    ids=batch_ids,
                    documents=batch_texts,
                    metadatas=batch_metas,
                )
                total_added += len(batch_ids)
                progress.advance(task, len(batch_ids))
                batch_ids, batch_texts, batch_metas = [], [], []

        # Final batch
        if batch_ids:
            collection.upsert(
                ids=batch_ids,
                documents=batch_texts,
                metadatas=batch_metas,
            )
            total_added += len(batch_ids)
            progress.advance(task, len(batch_ids))

    console.print(f"\n[bold green]✓ Done![/bold green] Upserted [cyan]{total_added}[/cyan] chunks.")
    console.print(f"  Total in collection: [cyan]{collection.count()}[/cyan]\n")


def main(
    raw_dir: Path = Path("./data/raw"),
    reset: bool = False,
) -> None:
    run_pipeline(raw_dir=raw_dir, reset=reset)


if __name__ == "__main__":
    import typer
    typer.run(main)
