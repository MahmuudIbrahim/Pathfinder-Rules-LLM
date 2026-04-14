# PF2e Rules Assistant

A local RAG (Retrieval-Augmented Generation) chatbot for Pathfinder 2nd Edition rules.
Ask natural language questions and get accurate, source-cited answers powered by
Claude or GPT-4o.

---

## Architecture

```
PF2e data sources
  ├── Pf2ools JSON bundles  (conditions, skills, backgrounds, …)
  ├── PF2e SRD Markdown     (full rules text)
  └── Archives of Nethys    (supplementary rules pages)
         │
         ▼ ingestion/pipeline.py
     ChromaDB (local vector store)
         │
         ▼ engine/rag.py
    FastAPI backend  ←→  Web chat UI (frontend/index.html)
```

---

## Quick Start

### 1. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure API keys

```bash
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY and/or OPENAI_API_KEY
```

### 3. Fetch PF2e data

This clones Pf2ools and the SRD Markdown repos (requires git and internet access):

```bash
python -m ingestion.fetch_data
```

> **Note:** The SRD Markdown repo is ~200 MB. This takes a minute or two.

### 4. Build the vector store

Chunks all data, embeds it, and stores it in ChromaDB locally:

```bash
python -m ingestion.pipeline
```

To wipe and rebuild from scratch:

```bash
python -m ingestion.pipeline --reset
```

### 5. Start the server

```bash
uvicorn api.main:app --reload --port 8000
```

Open **http://localhost:8000** in your browser. The chat UI will load.

---

## Configuration (`.env`)

| Variable              | Default                  | Description                                      |
|-----------------------|--------------------------|--------------------------------------------------|
| `LLM_PROVIDER`        | `claude`                 | `claude` or `openai`                             |
| `ANTHROPIC_API_KEY`   | —                        | Required if using Claude                         |
| `OPENAI_API_KEY`      | —                        | Required if using OpenAI                         |
| `CLAUDE_MODEL`        | `claude-sonnet-4-6`      | Anthropic model name                             |
| `OPENAI_MODEL`        | `gpt-4o`                 | OpenAI model name                                |
| `EMBEDDING_PROVIDER`  | `local`                  | `local` (sentence-transformers) or `openai`      |
| `EMBEDDING_MODEL`     | `all-MiniLM-L6-v2`       | Sentence-transformer model (if using local)      |
| `TOP_K_RESULTS`       | `8`                      | Number of chunks retrieved per query             |
| `CHROMA_PERSIST_DIR`  | `./data/chroma`          | Where ChromaDB stores its data                   |

---

## CLI Usage

You can query the assistant from the terminal without the web UI:

```bash
python -m engine.rag "What does the Frightened condition do?"
python -m engine.rag "How does the Aid action work?"
python -m engine.rag "Explain persistent damage and flat checks"
```

---

## API Endpoints

| Method | Path           | Description                          |
|--------|----------------|--------------------------------------|
| GET    | `/health`      | System health & vector store status  |
| POST   | `/chat`        | Single-turn Q&A (full JSON response) |
| POST   | `/chat/stream` | Streaming Q&A (Server-Sent Events)   |
| GET    | `/`            | Serves the web chat UI               |

### Example: `/chat`

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the Frightened condition?", "provider": "claude"}'
```

---

## Project Structure

```
pf2e-assistant/
├── config.py                  # Central settings (loaded from .env)
├── requirements.txt
├── .env.example
│
├── ingestion/
│   ├── fetch_data.py          # Clone/download PF2e data sources
│   ├── chunker.py             # Parse + split data into text chunks
│   └── pipeline.py            # Embed chunks → ChromaDB
│
├── engine/
│   ├── llm.py                 # Abstracted LLM (Claude + OpenAI)
│   ├── retriever.py           # ChromaDB semantic search
│   └── rag.py                 # Full pipeline: retrieve → generate
│
├── api/
│   └── main.py                # FastAPI server
│
├── frontend/
│   └── index.html             # Web chat UI
│
└── data/
    ├── raw/                   # Downloaded source data (git-ignored)
    └── chroma/                # ChromaDB vector store (git-ignored)
```

---

## Adding More Data

Drop any `.txt` or `.md` files into `data/raw/` and re-run the pipeline.
The chunker will automatically pick up any markdown files in `data/raw/`
subdirectories.

For richer coverage, consider adding:
- The **Pathfinder 2e Remaster** content (once community data sources update)
- Adventure Path rule supplements
- Your own house rules as markdown files

---

## Data Sources & Licensing

- **Pf2ools data**: [github.com/Pf2ools/pf2ools-data](https://github.com/Pf2ools/pf2ools-data) — ORC License
- **PF2e SRD Markdown**: [Obsidian-TTRPG-Community](https://github.com/Obsidian-TTRPG-Community/Pathfinder-2E-SRD-Markdown) — Paizo Community Use Policy
- **Archives of Nethys**: [2e.aonprd.com](https://2e.aonprd.com) — Official SRD

This project is for personal/educational use. Always respect Paizo's Community Use Policy.
