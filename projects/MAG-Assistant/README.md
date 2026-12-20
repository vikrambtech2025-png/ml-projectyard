<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120' viewBox='0 0 120 120'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0%25' y1='0%25' x2='100%25' y2='100%25'%3E%3Cstop offset='0%25' stop-color='%2300c896'/%3E%3Cstop offset='100%25' stop-color='%2300896c'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='120' height='120' rx='28' fill='%230a0a0f' stroke='url(%23g)' stroke-width='3'/%3E%3Ctext x='60' y='68' font-family='Arial,sans-serif' font-size='52' font-weight='900' fill='url(%23g)' text-anchor='middle'%3EM%3C/text%3E%3Ctext x='86' y='68' font-family='Arial,sans-serif' font-size='52' font-weight='900' fill='url(%23g)' text-anchor='middle'%3EA%3C/text%3E%3Ctext x='59' y='92' font-family='Arial,sans-serif' font-size='12' font-weight='700' fill='%23555570' text-anchor='middle' letter-spacing='2'%3EMAG%3C/text%3E%3C/svg%3E">
    <img src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120' viewBox='0 0 120 120'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0%25' y1='0%25' x2='100%25' y2='100%25'%3E%3Cstop offset='0%25' stop-color='%2300c896'/%3E%3Cstop offset='100%25' stop-color='%2300896c'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='120' height='120' rx='28' fill='%23ffffff' stroke='url(%23g)' stroke-width='3'/%3E%3Ctext x='60' y='68' font-family='Arial,sans-serif' font-size='52' font-weight='900' fill='url(%23g)' text-anchor='middle'%3EM%3C/text%3E%3Ctext x='86' y='68' font-family='Arial,sans-serif' font-size='52' font-weight='900' fill='url(%23g)' text-anchor='middle'%3EA%3C/text%3E%3Ctext x='59' y='92' font-family='Arial,sans-serif' font-size='12' font-weight='700' fill='%23555570' text-anchor='middle' letter-spacing='2'%3EMAG%3C/text%3E%3C/svg%3E" alt="MAG Logo" width="120">
  </picture>

  <h1 style="margin-top:0.5rem;font-size:2.5rem;font-weight:800;letter-spacing:-1px">MAG Assistant</h1>
  <p style="font-size:1.1rem;color:%23666;max-width:600px;margin:0 auto">
    <strong>Memory-Augmented Generation</strong> — An AI assistant that remembers every conversation, understands intent and sentiment, and retrieves context using hybrid semantic-keyword search.
  </p>

  <p style="margin-top:1rem">
    <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python"></a>
    <a href="https://streamlit.io"><img src="https://img.shields.io/badge/Streamlit-1.43%2B-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit"></a>
    <a href="https://ollama.com"><img src="https://img.shields.io/badge/LLM-Ollama%20%7C%20OpenAI%20%7C%20Gemini-00C896" alt="LLM Providers"></a>
    <a href="https://www.sbert.net"><img src="https://img.shields.io/badge/Embeddings-SentenceTransformers-FF6F00" alt="Embeddings"></a>
    <a href="https://github.com/vikrambtech2025-png/MAG-Assistant/blob/master/LICENSE"><img src="https://img.shields.io/badge/license-MIT-brightgreen" alt="License"></a>
    <a href="https://github.com/vikrambtech2025-png/MAG-Assistant"><img src="https://img.shields.io/github/stars/vikrambtech2025-png/MAG-Assistant?style=social" alt="Stars"></a>
  </p>

  <p style="margin-top:0.5rem">
    <a href="#-overview">Overview</a> ·
    <a href="#-features">Features</a> ·
    <a href="#-architecture">Architecture</a> ·
    <a href="#-quick-start">Quick Start</a> ·
    <a href="#-project-structure">Structure</a> ·
    <a href="#%EF%B8%8F-configuration">Configuration</a> ·
    <a href="#-api-reference">API</a> ·
    <a href="#-running-tests">Tests</a> ·
    <a href="#-troubleshooting">Troubleshooting</a>
  </p>
</div>

---

## 📋 Overview

**MAG** (Memory-Augmented Generation) is a conversational AI system designed to overcome the fundamental limitation of standard LLM chatbots: **they forget everything between conversations**.

MAG persists every interaction in a structured memory layer, then uses a combination of **semantic search** (FAISS embeddings), **keyword retrieval** (TF-IDF), and **intent understanding** to fetch the most relevant context before each response. The result is an assistant that genuinely remembers who you are, what you've discussed, and what matters to you.

### Core Philosophy

```
Every conversation is a memory.
Every memory is searchable.
Every response is context-aware.
```

### Use Cases

- **Personal AI companion** that remembers your preferences, name, family details, and life events
- **Research assistant** that tracks topics, findings, and references across sessions
- **Learning tutor** that adapts to your knowledge level and remembers what you've mastered
- **Journaling companion** that recalls past entries and identifies patterns

---

## ✨ Features

### 🧠 Persistent Memory System
- Every user message and assistant response is stored in SQLite with FAISS embeddings
- Memories persist across sessions, restarts, and provider switches
- Automatic importance scoring (0.0–1.0) determines what's worth keeping

### 🔍 Hybrid Semantic-Keyword Retrieval
- **FAISS** (Facebook AI Similarity Search) for dense semantic similarity
- **TF-IDF** vectorizer for sparse keyword matching
- **Word overlap scoring** for exact term recall
- **Importance boosting** — high-importance memories rank higher
- Weighted fusion: `0.5 × semantic + 0.3 × keyword + 0.2 × TF-IDF + 0.1 × expansion`

### 🎯 Query Understanding
- **8 intent categories**: greeting, personal_info, preference, memory_query, factual, opinion, command, general
- **Sentiment analysis**: positive 😊, negative 😟, or neutral 😐
- **Query expansion**: automatically generates search variants (e.g., "name" → "name called known as")
- **Key term extraction**: filters stop words for focused retrieval

### 🧹 Memory Consolidation
- Detects duplicate/similar memories via embedding cosine similarity (>0.85 threshold)
- Merges similar memories into one with boosted importance
- Prunes low-importance memories (<0.15) automatically
- One-click consolidation via sidebar button

### 💬 Streaming Responses
- Real-time token-by-token response generation
- Visual streaming cursor (▌) during generation
- Supports all three providers: Ollama, OpenAI, Gemini

### 🌐 Multi-Provider Architecture
- **Ollama** — local inference, free, private, no API key needed
- **OpenAI** — GPT-4 models via cloud API
- **Gemini** — Google's Gemini models via cloud API
- Hot-swappable at runtime via sidebar dropdown

### 🎨 User Interface
- Dark-themed Streamlit UI with glassmorphism design
- Collapsible memory timeline (Recent + Important)
- Live connection status indicator
- Intent and sentiment badges on messages
- Memory consolidation button
- New conversation reset

---

## 🏗 Architecture

### Data Flow

```
                            ┌─────────────────────┐
                            │    User Message      │
                            └──────────┬──────────┘
                                       │
                                       ▼
                            ┌─────────────────────┐
                            │   QueryAnalyzer      │
                            │  ┌───────────────┐   │
                            │  │ Intent Detect  │   │
                            │  │ Sentiment      │   │
                            │  │ Key Terms      │   │
                            │  │ Query Expand   │   │
                            │  └───────┬───────┘   │
                            └──────────┼──────────┘
                                       │ analysis dict
                                       ▼
              ┌──────────────────────────────────────┐
              │         MemoryManager                 │
              │  ┌────────────────────────────────┐   │
              │  │      HybridRetriever           │   │
              │  │  ┌──────────┐ ┌──────────┐    │   │
              │  │  │  FAISS   │ │  TF-IDF  │    │   │
              │  │  │ Semantic │ │ Keyword  │    │   │
              │  │  └────┬─────┘ └────┬─────┘    │   │
              │  │       │    merge    │          │   │
              │  │       └──────┬──────┘          │   │
              │  │              ▼                 │   │
              │  │       Ranked Memories           │   │
              │  └────────────────────────────────┘   │
              │                                       │
              │  ┌────────────────────────────────┐   │
              │  │    Conversation History (DB)    │   │
              │  └────────────────────────────────┘   │
              └──────────────────┬───────────────────┘
                                 │
                                 ▼
              ┌──────────────────────────────────────┐
              │          build_prompt()               │
              │  Memories + History + Analysis ──────┤
              │  ┌────────────────────────────┐      │
              │  │ Chain-of-Thought Prompt    │      │
              │  │ [Memory Context]           │      │
              │  │ [History]                  │      │
              │  │ [Intent Hint]              │      │
              │  │ [Reasoning Steps]          │      │
              │  │ [Answer]                   │      │
              │  └────────────────────────────┘      │
              └──────────────────┬───────────────────┘
                                 │
                                 ▼
              ┌──────────────────────────────────────┐
              │         LLMProvider                   │
              │  Ollama / OpenAI / Gemini ────────────┤
              │         generate_stream()             │
              └──────────────────┬───────────────────┘
                                 │ streaming tokens
                                 ▼
              ┌──────────────────────────────────────┐
              │         Response + Save              │
              │  ┌────────────────────────────────┐   │
              │  │ Store conversation in DB       │   │
              │  │ Extract facts via LLM          │   │
              │  │ Compute importance             │   │
              │  │ Save memories to FAISS + DB    │   │
              │  │ Update memory timeline (UI)    │   │
              │  └────────────────────────────────┘   │
              └──────────────────────────────────────┘
```

### Module Dependency Graph

```
streamlit_app.py
  ├── memory/
  │   ├── database.py       ← SQLAlchemy engine & session
  │   ├── models.py         ← ORM: User, Memory, Conversation
  │   ├── embeddings.py     ← SentenceTransformer + FAISS
  │   ├── manager.py        ← CRUD: get_or_create_user, save/retrieve memories
  │   ├── retriever.py      ← HybridRetriever (FAISS + TF-IDF + keyword)
  │   └── consolidator.py   ← MemoryConsolidator (merge + prune)
  └── llm/
      ├── provider.py       ← LLMProvider (OpenAI / Ollama / Gemini)
      ├── prompt.py         ← build_prompt() + extract_facts_prompt()
      ├── query.py          ← QueryAnalyzer (intent + sentiment + expansion)
      └── summarizer.py     ← Conversation summarization
  config.py                 ← Environment configuration
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+** — [Download](https://www.python.org/downloads/)
- **Ollama** (optional, for local inference) — [Download](https://ollama.com)
- **Git** — [Download](https://git-scm.com/downloads)

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/vikrambtech2025-png/MAG-Assistant.git
cd MAG-Assistant

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate      # Linux/macOS
.venv\Scripts\Activate          # Windows PowerShell

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env
```

### Configuration

Edit `.env` with your preferred provider:

**For Ollama (local, recommended):**
```ini
LLM_PROVIDER=ollama
MODEL=llama3.2:1b
```

**For OpenAI:**
```ini
LLM_PROVIDER=openai
MODEL=gpt-4.1-mini
OPENAI_API_KEY=sk-...
```

**For Gemini:**
```ini
LLM_PROVIDER=gemini
MODEL=gemini-2.0-flash
GEMINI_API_KEY=...
```

### Run

```bash
# Pull an Ollama model (if using Ollama)
ollama pull llama3.2:1b

# Start the app
streamlit run streamlit_app.py
```

Open **http://localhost:8501** in your browser.

> 💡 **First-time setup** takes 30–60 seconds while SentenceTransformer downloads the embedding model (`all-MiniLM-L6-v2`). This is cached for subsequent launches.

---

## 📁 Project Structure

```
MAG-Assistant/
│
├── streamlit_app.py          # Main entry point — Streamlit UI + event loop
├── config.py                 # Configuration loader (reads .env)
├── requirements.txt          # Python package dependencies
├── SETUP.md                  # Detailed setup instructions
├── LICENSE                   # MIT License
├── .env.example              # Environment variable template (safe for git)
├── .gitignore                # Git exclusion rules
│
├── .streamlit/
│   └── config.toml           # Streamlit theme & server config
│
├── memory/                   # Memory layer — persistence + retrieval
│   ├── __init__.py
│   ├── models.py             # SQLAlchemy ORM: User, Memory, Conversation
│   ├── database.py           # Engine/Session factory, init_db()
│   ├── embeddings.py         # SentenceTransformer model + FAISS index management
│   ├── manager.py            # MemoryManager — main API for CRUD operations
│   ├── retriever.py          # HybridRetriever — FAISS + TF-IDF + keyword fusion
│   └── consolidator.py       # MemoryConsolidator — deduplication + pruning
│
├── llm/                      # Language model layer — understanding + generation
│   ├── __init__.py
│   ├── provider.py           # LLMProvider — multi-provider client + streaming
│   ├── prompt.py             # Prompt builder with chain-of-thought reasoning
│   ├── query.py              # QueryAnalyzer — intent, sentiment, expansion
│   └── summarizer.py         # Conversation summarization utilities
│
├── tests/                    # Pytest test suite (33 tests)
│   ├── __init__.py
│   ├── test_config.py        # Config defaults validation
│   ├── test_embeddings.py    # Embedding + similarity tests
│   ├── test_integration.py   # MemoryManager integration tests
│   ├── test_manager.py       # MemoryManager unit tests
│   ├── test_models.py        # Database model tests
│   └── test_prompt.py        # Prompt builder tests
│
├── Dockerfile                # Containerized deployment
└── instance/                 # Runtime data (gitignored — auto-created)
    ├── memory.db             # SQLite database
    └── faiss.index           # FAISS vector index
```

### Key File Descriptions

| File | Responsibility | Key Exports |
|---|---|---|
| `streamlit_app.py` | UI rendering, session state, chat loop, sidebar | `st` session, message handler |
| `config.py` | Loads `.env` into typed constants | `Config` class |
| `memory/models.py` | Defines database schema | `User`, `Memory`, `Conversation` |
| `memory/embeddings.py` | Manages SentenceTransformer + FAISS index lifecycle | `embed_text()`, `search_similar()`, `ensure_loaded()` |
| `memory/manager.py` | Main interface for memory operations | `MemoryManager` class |
| `memory/retriever.py` | Hybrid search algorithm | `HybridRetriever` class |
| `memory/consolidator.py` | Memory cleanup pipeline | `MemoryConsolidator` class |
| `llm/provider.py` | Abstraction over LLM APIs | `LLMProvider` class |
| `llm/prompt.py` | Prompt template engine | `build_prompt()`, `extract_facts_prompt()` |
| `llm/query.py` | Natural language understanding | `QueryAnalyzer` class |

---

## ⚙️ Configuration

### Environment Variables (`config.py`)

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `openai` | Backend LLM: `ollama`, `openai`, or `gemini` |
| `MODEL` | `gpt-4.1-mini` | Model identifier (provider-specific) |
| `OPENAI_API_KEY` | — | API key for OpenAI |
| `GEMINI_API_KEY` | — | API key for Google Gemini |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server endpoint |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | SentenceTransformer model name |
| `MEMORY_IMPORTANCE_THRESHOLD` | `0.65` | Min importance score to persist a memory |
| `TOP_K_MEMORIES` | `5` | Max memories retrieved per query |
| `SECRET_KEY` | `mag-secret-key-...` | App secret (used internally) |

### Importance Scoring Algorithm

The importance of a memory is computed by `compute_importance()` in `memory/manager.py`:

| Condition | Score |
|---|---|
| Contains "my name" | 0.95 |
| "i am", "i live", "i work", "i love", "i hate" | 0.75 |
| "i like", "i want", "i need", "remember", "favorite", "never", "always", "born" | 0.40–0.50 |
| Keywords like "i have", "i went", "i visited" | 0.20–0.30 |
| None of the above | 0.05–0.15 (below threshold, not saved) |

---

## 📖 API Reference

### `memory/manager.py` — MemoryManager

```python
class MemoryManager:
    def get_or_create_user(name: str) -> User
    def add_conversation(user_id: int, role: str, message: str) -> Conversation
    def get_conversation_history(user_id: int, limit: int = 10) -> list[Conversation]
    def compute_importance(text: str) -> float
    def save_memory(user_id: int, text: str, importance: float = None) -> Memory | None
    def retrieve_memories(query: str, user_id: int, k: int = 5, expanded_query: str = None) -> list[tuple[float, Memory]]
    def get_important_memories(user_id: int, limit: int = 10) -> list[Memory]
    def get_recent_memories(user_id: int, limit: int = 10) -> list[Memory]
```

### `memory/retriever.py` — HybridRetriever

```python
class HybridRetriever(weights: tuple[float, float, float] = (0.5, 0.3, 0.2)):
    def retrieve(query: str, memories: list[Memory], k: int = 5, expanded_query: str = None) -> list[tuple[float, Memory]]
```

### `memory/embeddings.py` — Embedding & Index

```python
def get_model() -> SentenceTransformer
def get_index() -> faiss.Index
def embed_text(text: str) -> np.ndarray
def embed_batch(texts: list[str]) -> np.ndarray
def add_to_index(embedding: np.ndarray, memory_id: int)
def search_similar(query_embedding: np.ndarray, k: int = 5) -> list[tuple[float, int]]
def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float
def ensure_loaded()  # Pre-load model + index at startup
```

### `llm/provider.py` — LLMProvider

```python
class LLMProvider(provider_name: str = None, model: str = None):
    def reconfigure(provider_name: str, model: str)
    def test_connection() -> tuple[bool, str]
    def list_ollama_models() -> list[str]
    def generate(prompt: str) -> str
    def generate_stream(prompt: str) -> Generator[str, None, None]
```

### `llm/query.py` — QueryAnalyzer

```python
class QueryAnalyzer:
    @staticmethod
    def classify_intent(query: str) -> list[str]
    def is_personal_query(query: str) -> bool
    def extract_key_terms(query: str) -> list[str]
    def expand_query(query: str) -> str
    def analyze_sentiment(query: str) -> dict  # {"label", "score", "positive_words", "negative_words"}
    def analyze(query: str) -> dict  # {"intents", "is_personal", "key_terms", "expanded_query", "sentiment"}
```

### `llm/prompt.py` — Prompt Builder

```python
def build_prompt(memories: list, history: list, question: str, query_analysis: dict = None) -> str
def extract_facts_prompt(conversation: str) -> str
```

### `memory/consolidator.py` — MemoryConsolidator

```python
class MemoryConsolidator(session=None):
    def find_duplicates(user_id: int) -> list[list[Memory]]
    def merge_group(group: list[Memory]) -> Memory
    def consolidate(user_id: int) -> dict  # {"groups_merged", "duplicates_removed", "low_importance_pruned"}
    def auto_consolidate(user_id: int, force: bool = False) -> dict
```

---

## 🧪 Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage report
pytest tests/ --cov=. --cov-report=term

# Run a specific test file
pytest tests/test_integration.py -v

# Run a specific test
pytest tests/test_integration.py::TestMemoryManagerIntegration::test_save_and_retrieve_memory -v
```

**Current test count:** 33 tests covering:
- Configuration defaults
- Text embedding and cosine similarity
- Memory CRUD operations
- User isolation
- Semantic retrieval accuracy
- Prompt construction
- Memory importance scoring
- Database model constraints

---

## 🐳 Docker Deployment

```bash
# Build the image
docker build -t mag-assistant .

# Run the container
docker run -p 8501:8501 \
  -e LLM_PROVIDER=ollama \
  -e MODEL=llama3.2:1b \
  mag-assistant
```

> Note: For Ollama inside Docker, mount the host's Ollama socket: `-v /var/run/docker.sock:/var/run/docker.sock` or use `--network=host`.

---

## 🔧 Troubleshooting

### "[Errno 22] Invalid argument"
Caused by HuggingFace tokenizer multiprocessing on Windows. Already handled in `streamlit_app.py` with:
```python
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["HF_HUB_DISABLE_SYMLINKS"] = "1"
```

### "Ollama not reachable"
```bash
# Verify Ollama is running
ollama list
# Or check the API
curl http://localhost:11434/api/tags
```

### "Model not found"  
```bash
ollama pull llama3.2:1b
```

### Reset all data
```bash
rm -rf instance/
# The instance/ folder will be recreated on next launch.
```

### Streamlit reruns on every interaction
This is expected — Streamlit is designed to re-execute the script on each UI event. Session state (`st.session_state`) prevents data loss across reruns.

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Commit your changes: `git commit -m 'Add my feature'`
4. Push: `git push origin feature/my-feature`
5. Open a Pull Request

### Development Guidelines
- Maintain test coverage — add tests for new features
- Follow existing code style (PEP 8, no docstrings/comments per project convention)
- Update README if adding new configuration or API

---

## 📄 License

[MIT](LICENSE) © 2026 Vikram B Tech

---

<div align="center">
  <p>
    <a href="https://github.com/vikrambtech2025-png/MAG-Assistant/issues">Report Bug</a> ·
    <a href="https://github.com/vikrambtech2025-png/MAG-Assistant/issues">Request Feature</a> ·
    <a href="https://github.com/vikrambtech2025-png/MAG-Assistant">GitHub</a>
  </p>
  <p>
    <sub>Built with ❤️ using Streamlit, SentenceTransformers, FAISS, and Ollama</sub>
  </p>
</div>
