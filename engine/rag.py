"""
Full RAG pipeline with edition-aware retrieval.

Usage (CLI):
    python -m engine.rag "What is the Frightened condition?"
    python -m engine.rag "What is Magic Missile?" --edition legacy
    python -m engine.rag "Champion class overview" --edition remaster
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import settings
from engine.llm import BaseLLM, get_llm
from engine.retriever import Retriever


class RAGPipeline:
    """
    Edition-aware question-answering pipeline.

    Typical usage:
        rag = RAGPipeline()
        answer = rag.ask("What does Frightened do?", edition="remaster")
    """

    def __init__(self, llm: BaseLLM | None = None,
                 retriever: Retriever | None = None) -> None:
        self.retriever = retriever or Retriever()
        self.llm       = llm or get_llm()

    def ask(
        self,
        question: str,
        history: list[dict] | None = None,
        top_k: int | None = None,
        edition: str | None = None,        # "remaster" | "legacy" | None (both)
        content_type: str | None = None,   # optional pre-filter
    ) -> dict:
        """
        Return full result dict:
            {
                "answer":  str,
                "sources": list[dict],
                "context": str,
                "edition_filter": str | None,
            }
        """
        chunks = self.retriever.query(
            question,
            top_k=top_k,
            edition_filter=edition,
            content_type_filter=content_type,
        )
        context = self.retriever.format_context(chunks)
        answer  = self.llm.chat(question, context, history)
        return {
            "answer":         answer,
            "sources":        chunks,
            "context":        context,
            "edition_filter": edition,
        }

    def stream(
        self,
        question: str,
        history: list[dict] | None = None,
        top_k: int | None = None,
        edition: str | None = None,
        content_type: str | None = None,
    ) -> tuple[list[dict], Iterator[str]]:
        """Retrieve sources and stream answer tokens.

        Returns (source_chunks, token_iterator) so callers get sources
        without a second retrieval or LLM call.
        """
        chunks  = self.retriever.query(
            question, top_k=top_k,
            edition_filter=edition,
            content_type_filter=content_type,
        )
        context = self.retriever.format_context(chunks)
        return chunks, self.llm.stream(question, context, history)

    def get_sources(
        self,
        question: str,
        top_k: int | None = None,
        edition: str | None = None,
    ) -> list[dict]:
        """Just retrieve source chunks without generating an answer."""
        return self.retriever.query(question, top_k=top_k, edition_filter=edition)

    def is_ready(self) -> bool:
        return self.retriever.is_ready()

    def stats(self) -> dict:
        return self.retriever.collection_stats()


# ── CLI entry point ────────────────────────────────────────────────────────────

def main(
    question: str,
    edition: str | None = None,
    provider: str | None = None,
) -> None:
    from rich.console import Console
    console = Console()

    rag = RAGPipeline(llm=get_llm(provider) if provider else None)

    if not rag.is_ready():
        console.print("[red]Vector store is empty! Run:[/red]")
        console.print("  python -m ingestion.fetch_data")
        console.print("  python -m ingestion.pipeline")
        return

    edition_label = f" [{edition.upper()}]" if edition else ""
    console.print(f"\n[bold cyan]Q{edition_label}:[/bold cyan] {question}\n")

    # Stream the answer
    console.print("[bold green]A:[/bold green]", end=" ")
    sources, token_iter = rag.stream(question, edition=edition)
    for token in token_iter:
        console.print(token, end="", highlight=False)
    console.print("\n")
    console.print("[dim]─── Top sources ───[/dim]")
    for i, src in enumerate(sources[:4], 1):
        m = src["metadata"]
        badge = {"remaster": "🔵", "legacy": "🟡", "both": "⚪"}.get(m.get("edition",""), "")
        console.print(
            f"  [{i}] {badge} [cyan]{m.get('name','?')}[/cyan] "
            f"({m.get('content_type','?')}) {m.get('book_name','')} "
            f"[dim](dist={src['distance']:.3f})[/dim]"
        )


if __name__ == "__main__":
    import typer
    typer.run(main)
