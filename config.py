"""
Central configuration loaded from environment / .env file.
"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── LLM ──────────────────────────────────────────────────────────────────
    llm_provider: str = "claude"          # "claude" | "openai"
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"
    openai_model: str = "gpt-4o"

    # ── Embedding ─────────────────────────────────────────────────────────────
    embedding_provider: str = "local"     # "local" | "openai"
    embedding_model: str = "all-MiniLM-L6-v2"

    # ── ChromaDB ──────────────────────────────────────────────────────────────
    chroma_persist_dir: str = "./data/chroma"
    chroma_collection: str = "pf2e_rules"

    # ── RAG tuning ────────────────────────────────────────────────────────────
    top_k_results: int = 16
    max_context_tokens: int = 10000

    # ── Data paths ────────────────────────────────────────────────────────────
    data_raw_dir: str = "./data/raw"

    @property
    def chroma_path(self) -> Path:
        return Path(self.chroma_persist_dir)

    @property
    def raw_data_path(self) -> Path:
        return Path(self.data_raw_dir)


settings = Settings()
