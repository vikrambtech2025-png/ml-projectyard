# Production RAG

A production-style Retrieval-Augmented Generation (RAG) pipeline built on
[Inngest](https://www.inngest.com) for durable, event-driven workflows, with a
FastAPI function host and a Streamlit UI.

## Architecture

```
                    ┌──────────────────────────────────────────────┐
                    │                Inngest Dev Server            │
                    │              (http://localhost:8288)          │
                    └──────────────────────┬───────────────────────┘
                                          │  function execution
                    ┌──────────────────────▼───────────────────────┐
                    │           FastAPI host (main.py)             │
                    │           http://localhost:8000              │
                    └──────────────────────┬───────────────────────┘
                                           │
        ┌──────────────────────┬───────────┴───────────┬──────────────────────┐
        ▼                      ▼                       ▼                      ▼
┌───────────────┐     ┌────────────────────┐     ┌─────────────────┐    ┌──────────────────┐
│ data_loader.py│     │  Embedding provider│     │  Qdrant Vector DB│    │  LLM provider     │
│ PDF → chunks  │     │  Ollama or OpenAI  │     │  localhost:6333  │    │  Ollama or OpenAI │
└───────────────┘     │  (env-configurable)│     └─────────────────┘    │  (env-configurable)│
                      └────────────────────┘                            └──────────────────┘
```

- **`rag/ingest_pdf`** — loads a PDF, chunks it with a sentence splitter,
  embeds each chunk, and upserts vectors + payloads into Qdrant.
- **`rag/query_pdf`** — embeds the question, searches the vector store, then
  answers from the retrieved context using the LLM.

## Getting started

### 1. Prerequisites

- Python 3.11+
- An embedding + chat model provider — either:
  - **[Ollama](https://ollama.com)** (fully local, no cloud keys) — headless server with
    `mxbai-embed-large` (embeddings, 1024d) and `llama3.2:3b` (chat), or
  - An [OpenAI](https://platform.openai.com) API key with credits
- [Docker](https://www.docker.com) (for Qdrant) — or a hosted Qdrant instance or the standalone binary
- [Inngest CLI](https://www.inngest.com/docs/cli) (for the dev server)

> **Zero-key mode is the default.** Every provider is selected via env vars
> (`OPENAI_BASE_URL`, `OPENAI_MODEL`, `EMBED_MODEL`, `EMBED_DIM`) with OpenAI
> defaults preserved — the same code runs against OpenAI or Ollama's
> OpenAI-compatible `/v1` API without modification.

### 2. Install

```bash
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # macOS/Linux
pip install -r requirements.txt
```

### 3. Configure

Copy the env template and fill in your keys:

```bash
cp .env.example .env
```

| Variable           | Description                          |
| ------------------ | ------------------------------------ |
| `OPENAI_API_KEY`   | API key (required for OpenAI; anything works against Ollama) |
| `OPENAI_BASE_URL`  | Chat/embedding endpoint — default `https://api.openai.com/v1`; set to `http://127.0.0.1:11435/v1` for Ollama |
| `OPENAI_MODEL`     | Chat model — default `gpt-4o-mini`; e.g. `llama3.2:3b` |
| `EMBED_MODEL`      | Embedding model — default `text-embedding-3-small`; e.g. `mxbai-embed-large` |
| `EMBED_DIM`        | Embedding dimension — default `3072`; `1024` for mxbai-embed-large |
| `QDRANT_URL`       | Qdrant URL (default `http://localhost:6333`) |
| `INNGEST_API_BASE` | Inngest API base (default `http://127.0.0.1:8288/v1`) |

Refer to `.env.example` — a local Ollama setup uses a stub `OPENAI_API_KEY`
(such as `ollama`) since Ollama's `/v1` routes don't validate it.

### 4. Run the stack

#### Fully local mode (Ollama, zero cloud keys)

```bash
# Ollama headless (own port + model store, so it doesn't clash with the app)
set OLLAMA_HOST=127.0.0.1:11435
set OLLAMA_MODELS=D:\AI-Projects\production-rag\.tools\ollama-models
ollama serve

ollama pull mxbai-embed-large      # embeddings (1024d)
ollama pull llama3.2:3b            # chat

# Qdrant (Docker or standalone binary)
docker run -p 6333:6333 -p 6334:6334 qdrant/qdrant

# Inngest dev server - point it at the FastAPI host explicitly
inngest dev -u http://127.0.0.1:8000/api/inngest

# FastAPI function host
uvicorn main:app --port 8000

# Streamlit UI
streamlit run streamlit_app.py
```

Set `OPENAI_BASE_URL=http://127.0.0.1:11435/v1`, `OPENAI_MODEL=llama3.2:3b`,
`EMBED_MODEL=mxbai-embed-large`, `EMBED_DIM=1024` in `.env`.

#### OpenAI mode

```bash
# Qdrant (Docker)
docker run -p 6333:6333 -p 6334:6334 qdrant/qdrant

# Inngest dev server (polls your app every few seconds) - point at the host
inngest dev -u http://127.0.0.1:8000/api/inngest

# FastAPI function host
uvicorn main:app --reload --port 8000

# Streamlit UI
streamlit run streamlit_app.py
```

> The `-u http://127.0.0.1:8000/api/inngest` flag matters: without it the dev
> server's auto-discovery can leave runs parked in "Running" instead of
> dispatching steps to the FastAPI host.

### 5. Trigger ingestion

Send a PDF to the ingest function (Inngest Invoke API):

```bash
curl -X POST http://localhost:8288/v1/functions/rag_app/rag-ingest-pdf/invoke \
  -H "Content-Type: application/json" \
  -d '{"data": {"pdf-path": "C:\\absolute\\path\\to\\doc.pdf", "source-id": "doc"}}'
```

Or upload a PDF through the Streamlit UI, which emits `rag/ingest_pdf` events.

> On newer Inngest dev-server versions the Invoke route can 404; the reliable
> way to trigger work is sending SDK events (see `.tools/ingest_corpus.py` and
> `.tools/ask.py`).

## Retrieval evaluation

`evals/` contains a small golden-set harness (10 questions across a 3-PDF
corpus, each labeled with the expected `(source_id, page)`). It measures
retrieval quality only — the embedding/search half of the pipeline:

```bash
python evals/run.py --out evals/results/local.json
```

Baseline (2026-09-26, Ollama local mode, `mxbai-embed-large`, 9 chunks):

| Metric  | Value |
| ------- | ----- |
| hit@3   | 1.000 |
| hit@5   | 1.000 |
| hit@10  | 1.000 |
| mrr@10  | 0.850 |
| ndcg@5  | 0.889 |

All 10/10 golden queries retrieved their expected page (7 at rank 0, 3 at rank
1). Full per-query detail in `evals/baseline.json`.

## Project structure

```
.
├── main.py            # FastAPI app + Inngest functions (ingest, query)
├── data_loader.py     # PDF loading, chunking, and embedding
├── vector_db.py       # Qdrant storage wrapper (upsert/search)
├── custom_types.py    # Pydantic models shared across steps
├── streamlit_app.py   # Web UI for upload + Q&A
├── gen_pdf.py         # Utility to generate a sample multi-page PDF
├── evals/             # Golden-set retrieval eval (run.py, golden_queries.json, baseline.json)
└── requirements.txt
```

## Development notes

- Inngest functions are declared with `@inngest_client.create_function` and
  served via `inngest.fast_api.serve` (`main.py:96`).
- Each stage (load → embed → upsert) is an idempotent `ctx.step.run` step, so
  partial progress is checkpointed and retried by Inngest.
- The `inngest-dev` MCP server (served at `http://localhost:8288/mcp`) exposes
  tools to list apps/functions, invoke functions, and inspect run traces.
