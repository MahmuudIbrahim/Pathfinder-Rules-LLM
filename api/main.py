"""
FastAPI backend for the PF2e Rules Assistant.

Endpoints:
    GET  /health             → system health + vector store stats
    POST /chat               → single-turn Q&A (JSON response)
    POST /chat/stream        → streaming Q&A (Server-Sent Events)
    GET  /stats              → detailed knowledge base statistics
    GET  /                   → serve frontend HTML

Run with:
    uvicorn api.main:app --reload --port 8000
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import AsyncIterator, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import settings
from engine.rag import RAGPipeline

# ── App setup ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="PF2e Rules Assistant",
    description="RAG-powered Pathfinder 2e rules chatbot with Legacy + Remaster support",
    version="2.0.0",
)

# Restrict origins to localhost for local use.
# If you deploy this publicly, add your domain here (e.g. "https://yourdomain.com").
_ALLOWED_ORIGINS = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",   # common dev port
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Accept"],
)

_pipeline: RAGPipeline | None = None

def get_pipeline() -> RAGPipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = RAGPipeline()
    return _pipeline


# ── Schemas ───────────────────────────────────────────────────────────────────

EditionFilter = Literal["remaster", "legacy", "both"]

class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    question:     str = Field(..., min_length=1, max_length=2000)
    history:      list[Message] = Field(default_factory=list)
    top_k:        int = Field(default=settings.top_k_results, ge=1, le=20)
    provider:     str | None = Field(default=None)
    edition:      str | None = Field(
        default=None,
        description="Edition filter: 'remaster', 'legacy', or null for both"
    )
    content_type: str | None = Field(
        default=None,
        description="Content type filter: 'spell', 'feat', 'condition', 'rule', etc."
    )

class SourceChunk(BaseModel):
    name:         str
    category:     str
    content_type: str
    edition:      str
    book_code:    str
    book_name:    str
    source:       str
    url:          str
    distance:     float
    text:         str

class ChatResponse(BaseModel):
    answer:        str
    sources:       list[SourceChunk]
    edition_filter: str | None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _history_to_dicts(messages: list[Message]) -> list[dict]:
    return [{"role": m.role, "content": m.content} for m in messages]


def _chunk_to_source(chunk: dict) -> SourceChunk:
    m = chunk["metadata"]
    return SourceChunk(
        name         = m.get("name", "Unknown"),
        category     = m.get("category", ""),
        content_type = m.get("content_type", "rule"),
        edition      = m.get("edition", "both"),
        book_code    = m.get("book_code", ""),
        book_name    = m.get("book_name", ""),
        source       = m.get("source", ""),
        url          = m.get("url", ""),
        distance     = round(chunk["distance"], 4),
        text         = chunk["text"][:350] + ("…" if len(chunk["text"]) > 350 else ""),
    )


def _validate_edition(edition: str | None) -> str | None:
    if edition in (None, "both", ""):
        return None
    if edition in ("remaster", "legacy"):
        return edition
    raise HTTPException(status_code=400,
                        detail=f"Invalid edition: {edition!r}. Use 'remaster', 'legacy', or omit.")


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health() -> dict:
    pipeline = get_pipeline()
    return {
        "status":             "ok" if pipeline.is_ready() else "no_data",
        "collection":         settings.chroma_collection,
        "llm_provider":       settings.llm_provider,
        "embedding_provider": settings.embedding_provider,
        "vector_store_ready": pipeline.is_ready(),
    }


@app.get("/stats")
def stats() -> dict:
    """Detailed knowledge base statistics by edition and content type."""
    pipeline = get_pipeline()
    return pipeline.stats()


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    pipeline = get_pipeline()
    if not pipeline.is_ready():
        raise HTTPException(503, "Vector store is empty. Run ingestion pipeline first.")

    if req.provider:
        from engine.llm import get_llm
        pipeline.llm = get_llm(req.provider)

    edition_filter = _validate_edition(req.edition)
    result = pipeline.ask(
        question=req.question,
        history=_history_to_dicts(req.history),
        top_k=req.top_k,
        edition=edition_filter,
        content_type=req.content_type,
    )
    return ChatResponse(
        answer=result["answer"],
        sources=[_chunk_to_source(c) for c in result["sources"]],
        edition_filter=edition_filter,
    )


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest) -> StreamingResponse:
    pipeline = get_pipeline()
    if not pipeline.is_ready():
        raise HTTPException(503, "Vector store is empty. Run ingestion pipeline first.")

    if req.provider:
        from engine.llm import get_llm
        pipeline.llm = get_llm(req.provider)

    edition_filter = _validate_edition(req.edition)
    history = _history_to_dicts(req.history)

    async def event_generator() -> AsyncIterator[str]:
        import asyncio
        import json as _json
        import queue
        import threading

        token_queue: queue.Queue = queue.Queue()

        def _producer() -> None:
            """Run sync streaming in a background thread; push items to queue."""
            try:
                source_chunks, gen = pipeline.stream(
                    req.question, history=history, top_k=req.top_k,
                    edition=edition_filter, content_type=req.content_type,
                )
                token_queue.put(("sources", source_chunks))
                for token in gen:          # plain for-loop: StopIteration handled normally
                    token_queue.put(("token", token))
            except Exception as exc:       # pylint: disable=broad-except
                token_queue.put(("error", exc))
            finally:
                token_queue.put(("done", None))

        thread = threading.Thread(target=_producer, daemon=True)
        thread.start()

        loop = asyncio.get_event_loop()
        source_chunks: list = []

        while True:
            kind, value = await loop.run_in_executor(None, token_queue.get)
            if kind == "sources":
                source_chunks = value
            elif kind == "token":
                yield f"data: {_json.dumps({'type': 'token', 'content': value})}\n\n"
            elif kind == "error":
                raise value
            elif kind == "done":
                break

        sources = [_chunk_to_source(c).model_dump() for c in source_chunks]
        yield f"data: {_json.dumps({'type': 'sources', 'content': sources})}\n\n"
        yield f"data: {_json.dumps({'type': 'edition_filter', 'content': edition_filter})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/")
def serve_frontend() -> FileResponse:
    frontend_path = Path(__file__).parent.parent / "frontend" / "index.html"
    if not frontend_path.exists():
        raise HTTPException(404, "Frontend not found")
    return FileResponse(frontend_path)
