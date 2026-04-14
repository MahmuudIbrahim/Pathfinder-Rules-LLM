"""
ChromaDB retriever with edition-aware filtering and rich context formatting.

Multi-query retrieval strategy:
  - Primary query: broad semantic search across all content types
  - Secondary queries: targeted sub-queries filtered by content type when the
    question implies specific types (feats, spells, conditions, items, etc.)
  - Results are merged by relevance and deduplicated before formatting
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import chromadb
from chromadb.utils import embedding_functions

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import settings

# Edition labels for context formatting
EDITION_BADGE = {
    "remaster": "🔵 REMASTER",
    "legacy":   "🟡 LEGACY",
    "both":     "⚪ BOTH EDITIONS",
}

# ── Query intent detection ─────────────────────────────────────────────────────
# Maps keyword patterns to (content_type, sub-query template)
# When detected, a secondary focused query is run filtered to that content_type.

_INTENT_PATTERNS: list[tuple[re.Pattern, str, str]] = [
    # (pattern, content_type, sub_query_suffix)
    (re.compile(r"\bfeats?\b|\bclass feat", re.I),            "feat",      "feats class features"),
    (re.compile(r"\bspells?\b|\bcantrip|\bfocus spell", re.I),"spell",     "spells casting"),
    (re.compile(r"\bconditions?\b",                 re.I),    "condition", "conditions effects"),
    (re.compile(r"\bactions?\b|\bactivit",          re.I),    "action",    "actions activities"),
    (re.compile(r"\bitems?\b|\bequipment|\bweapon|\barmor|\bgear|\brune", re.I), "item", "magic items equipment"),
    (re.compile(r"\bancestry|\bancestries|\bheritage", re.I), "ancestry",  "ancestry heritages"),
    (re.compile(r"\barchetype|\bmulticlass",        re.I),    "archetype", "archetype dedication"),
    (re.compile(r"\bclass\b|\bclass features?",     re.I),    "class",     "class features"),
    (re.compile(r"\bbackground",                    re.I),    "background","backgrounds"),
    (re.compile(r"\bskill\b|\bskill action",        re.I),    "skill",     "skill actions uses"),
    (re.compile(r"\bmonster|\bcreature|\bbeast",    re.I),    "monster",   "creature abilities"),
    (re.compile(r"\bdeity|\bgod|\bdomain",          re.I),    "deity",     "deity domains"),
    (re.compile(r"\btrait\b",                       re.I),    "trait",     "trait rules"),
]

# Class names for extracting focused class queries
_CLASS_NAMES = {
    "alchemist", "animist", "barbarian", "bard", "champion", "cleric",
    "druid", "exemplar", "fighter", "gunslinger", "inventor", "investigator",
    "kineticist", "magus", "monk", "oracle", "psychic", "ranger", "rogue",
    "sorcerer", "summoner", "swashbuckler", "thaumaturge", "witch", "wizard",
}


def _detect_intents(question: str) -> list[tuple[str, str]]:
    """Return list of (content_type, sub_query) for secondary queries."""
    intents: list[tuple[str, str]] = []
    seen: set[str] = set()
    for pattern, ct, suffix in _INTENT_PATTERNS:
        if ct not in seen and pattern.search(question):
            intents.append((ct, f"{question} {suffix}"))
            seen.add(ct)
    return intents


def _extract_class_name(question: str) -> str | None:
    """Extract a PF2e class name from the question, if present."""
    q = question.lower()
    for cls in _CLASS_NAMES:
        if cls in q:
            return cls
    return None


class Retriever:
    def __init__(self) -> None:
        ef = self._build_ef()
        client = chromadb.PersistentClient(path=str(settings.chroma_path))
        self.collection = client.get_or_create_collection(
            name=settings.chroma_collection,
            embedding_function=ef,
            metadata={"hnsw:space": "cosine"},
        )

    @staticmethod
    def _build_ef():
        if settings.embedding_provider == "openai":
            return embedding_functions.OpenAIEmbeddingFunction(
                api_key=settings.openai_api_key,
                model_name="text-embedding-3-small",
            )
        return embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=settings.embedding_model,
        )

    # ── Internal single-query helper ───────────────────────────────────────────

    def _raw_query(
        self,
        query_text: str,
        n: int,
        edition_filter: str | None = None,
        content_type_filter: str | None = None,
    ) -> list[dict]:
        """Single ChromaDB query, returns list of {text, metadata, distance}."""
        conditions: list[dict] = []

        if edition_filter and edition_filter in ("remaster", "legacy"):
            conditions.append({
                "$or": [
                    {"edition": {"$eq": edition_filter}},
                    {"edition": {"$eq": "both"}},
                ]
            })

        if content_type_filter:
            conditions.append({"content_type": {"$eq": content_type_filter}})

        where: dict | None = None
        if len(conditions) == 1:
            where = conditions[0]
        elif len(conditions) > 1:
            where = {"$and": conditions}

        kwargs: dict = dict(
            query_texts=[query_text],
            n_results=min(n, max(1, self.collection.count())),
            include=["documents", "metadatas", "distances"],
        )
        if where:
            kwargs["where"] = where

        results = self.collection.query(**kwargs)
        return [
            {"text": doc, "metadata": meta, "distance": dist}
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
        ]

    # ── Public query API ───────────────────────────────────────────────────────

    def query(
        self,
        question: str,
        top_k: int | None = None,
        edition_filter: str | None = None,
        content_type_filter: str | None = None,
    ) -> list[dict]:
        """
        Multi-query retrieval: combines a broad primary query with targeted
        secondary queries filtered by content type, then merges by relevance.

        Args:
            question:            The user's query string.
            top_k:               Total chunks to return.
            edition_filter:      "remaster", "legacy", or None.
            content_type_filter: Explicit type override (e.g. "spell").

        Returns:
            List of {"text", "metadata", "distance"} dicts, sorted by relevance.
        """
        k = top_k or settings.top_k_results

        # ── 1. Primary broad query ──────────────────────────────────────────────
        primary = self._raw_query(
            question, n=k,
            edition_filter=edition_filter,
            content_type_filter=content_type_filter,
        )

        # ── 2. Secondary focused queries ───────────────────────────────────────
        # Skip if the user already specified a content_type_filter
        secondary: list[dict] = []
        if not content_type_filter:
            intents = _detect_intents(question)
            class_name = _extract_class_name(question)
            per_intent_k = max(6, k // max(len(intents), 1))

            for ct, sub_q in intents:
                # If we know the class, anchor the sub-query to it
                if class_name:
                    sub_q = f"{class_name} {sub_q}"
                results = self._raw_query(
                    sub_q, n=per_intent_k,
                    edition_filter=edition_filter,
                    content_type_filter=ct,
                )
                secondary.extend(results)

                # For feat queries with a known class: run a second pass with
                # the class name alone as the query to pull trait-tagged feats
                if ct == "feat" and class_name:
                    results2 = self._raw_query(
                        class_name,
                        n=per_intent_k,
                        edition_filter=edition_filter,
                        content_type_filter="feat",
                    )
                    secondary.extend(results2)

            # If a class was mentioned, also pull the class entry itself
            if class_name:
                class_results = self._raw_query(
                    f"{class_name} class features abilities proficiency",
                    n=6,
                    edition_filter=edition_filter,
                    content_type_filter="class",
                )
                secondary.extend(class_results)

        # ── 3. Deduplicate across all results ─────────────────────────────────
        seen: dict[str, dict] = {}  # text_key → best chunk
        for chunk in primary + secondary:
            key = chunk["text"][:120]
            if key not in seen or chunk["distance"] < seen[key]["distance"]:
                seen[key] = chunk

        all_chunks = sorted(seen.values(), key=lambda c: c["distance"])

        # ── 4. Ensure secondary content types aren't crowded out ──────────────
        # Give each detected intent type a guaranteed minimum slot allocation.
        if secondary and not content_type_filter:
            intents_detected = _detect_intents(question)
            if intents_detected:
                # Reserve up to k//2 slots for secondary content types, split evenly
                reserve_per_type = max(3, k // (len(intents_detected) + 1))
                primary_type_budget: dict[str, int] = {}  # ct → count used

                guaranteed: list[dict] = []
                remainder:  list[dict] = []

                for chunk in all_chunks:
                    ct = chunk["metadata"].get("content_type", "rule")
                    is_secondary_type = any(ct == intent_ct for intent_ct, _ in intents_detected)
                    used = primary_type_budget.get(ct, 0)
                    if is_secondary_type and used < reserve_per_type:
                        guaranteed.append(chunk)
                        primary_type_budget[ct] = used + 1
                    else:
                        remainder.append(chunk)

                # Interleave: guaranteed first, then remainder, dedup by text key
                final_seen: set[str] = set()
                result: list[dict] = []
                for chunk in guaranteed + remainder:
                    key = chunk["text"][:120]
                    if key not in final_seen:
                        final_seen.add(key)
                        result.append(chunk)
                        if len(result) >= k * 2:
                            break
                return result

        return all_chunks[:k * 2]

    # ── Context formatting ─────────────────────────────────────────────────────

    def format_context(self, chunks: list[dict], max_chars: int | None = None) -> str:
        """
        Format retrieved chunks into a richly-labelled context block for the LLM.
        """
        limit = max_chars or (settings.max_context_tokens * 4)
        parts: list[str] = []
        total = 0

        for i, chunk in enumerate(chunks, 1):
            m = chunk["metadata"]
            edition      = m.get("edition", "both")
            badge        = EDITION_BADGE.get(edition, "⚪")
            content_type = m.get("content_type", "rule")
            name         = m.get("name", "Unknown")
            book_code    = m.get("book_code", "")
            book_name    = m.get("book_name", "")
            source       = m.get("source", "")
            url          = m.get("url", "")

            book_ref = f"{book_name} ({book_code})" if book_code and book_name else \
                       book_name or book_code or source
            url_ref = f" | {url}" if url else ""

            header = (
                f"[{i}] {badge} {name} | {content_type.upper()} | {book_ref}{url_ref}"
            )
            separator = "─" * min(len(header), 80)
            block = f"{header}\n{separator}\n{chunk['text']}"

            if total + len(block) > limit:
                break
            parts.append(block)
            total += len(block)

        if not parts:
            return "(No relevant rules context retrieved.)"
        return "\n\n".join(parts)

    def collection_stats(self) -> dict:
        """Return counts broken down by edition and content_type."""
        total = self.collection.count()
        if total == 0:
            return {"total": 0}

        sample = self.collection.get(
            limit=min(total, 2000),
            include=["metadatas"],
        )
        edition_counts: dict[str, int] = {}
        type_counts: dict[str, int] = {}
        for meta in sample["metadatas"]:
            ed = meta.get("edition", "both")
            ct = meta.get("content_type", "rule")
            edition_counts[ed] = edition_counts.get(ed, 0) + 1
            type_counts[ct]    = type_counts.get(ct, 0) + 1

        return {
            "total": total,
            "by_edition": edition_counts,
            "by_content_type": type_counts,
        }

    def is_ready(self) -> bool:
        return self.collection.count() > 0
