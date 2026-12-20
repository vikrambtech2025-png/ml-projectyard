# MAG Assistant — Setup Guide

## Prerequisites

- **Python 3.10+** installed on your system
- **Ollama** (if using local models) — download from [ollama.com](https://ollama.com)
- **Git** (optional, for cloning the repo)

---

## Step 1: Get the project

```bash
git clone <repo-url> MAG-Flask
cd MAG-Flask
```

Or simply unzip/extract the project folder and open a terminal in `MAG-Flask/`.

---

## Step 2: Create a virtual environment

### Windows (PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
```

---

## Step 3: Install dependencies

```bash
pip install -r requirements.txt
```

This installs: Streamlit, SQLAlchemy, SentenceTransformers, FAISS, OpenAI client, scikit-learn, python-dotenv.

---

## Step 4: Configure environment

Copy the example env file:

```bash
copy .env.example .env        # Windows
cp .env.example .env          # macOS / Linux
```

Edit `.env` and set your configuration:

```ini
# For Ollama (local, no API key needed):
LLM_PROVIDER=ollama
MODEL=llama3.2:1b

# For OpenAI (requires API key):
# LLM_PROVIDER=openai
# MODEL=gpt-4.1-mini
# OPENAI_API_KEY=sk-...

# For Gemini (requires API key):
# LLM_PROVIDER=gemini
# MODEL=gemini-2.0-flash
# GEMINI_API_KEY=...
```

> **Recommended for first use:** Ollama with `llama3.2:1b` — no API key, fully local.

---

## Step 5: Pull an Ollama model (if using Ollama)

```powershell
# Windows
"C:\Users\<YOUR_USER>\AppData\Local\Programs\Ollama\ollama.exe" pull llama3.2:1b

# macOS / Linux
ollama pull llama3.2:1b
```

Verify Ollama is running:
```powershell
curl http://localhost:11434/api/tags
```

---

## Step 6: Run the app

```bash
streamlit run streamlit_app.py
```

Or specify a port:
```bash
streamlit run streamlit_app.py --server.port=8501 --server.headless=true
```

Open **http://localhost:8501** in your browser.

---

## Step 7: First chat

1. Set your **Username** in the sidebar
2. Ensure the **Provider** is set to `ollama` (or your chosen provider)
3. Verify the **green connection status** indicator shows "Ollama connected"
4. Type a message like _"Hi, my name is Alex and I love Python"_
5. The app will remember this and recall it in future conversations

---

## Using Different LLM Providers

### Ollama (recommended for local use)
- Free, private, no internet needed
- Set `LLM_PROVIDER=ollama` in `.env`
- Run `ollama serve` in the background
- Model names: `llama3.2`, `llama3.2:1b`, `mistral`, `gemma2`, etc.

### OpenAI
- Set `OPENAI_API_KEY` in `.env`
- Set `LLM_PROVIDER=openai`
- Popular models: `gpt-4.1-mini`, `gpt-4o`

### Gemini
- Set `GEMINI_API_KEY` in `.env`
- Set `LLM_PROVIDER=gemini`
- Popular models: `gemini-2.0-flash`, `gemini-2.0-pro`

---

## Project Structure

```
MAG-Flask/
├── streamlit_app.py        # Main Streamlit app
├── config.py               # Configuration from .env
├── requirements.txt        # Python dependencies
├── SETUP.md                # This guide
├── .env                    # Your local config (not in git)
├── .env.example            # Example config (in git)
├── .streamlit/             # Streamlit theme config
├── memory/
│   ├── models.py           # SQLAlchemy models
│   ├── database.py         # Database session management
│   ├── embeddings.py       # SentenceTransformer + FAISS
│   ├── manager.py          # Memory CRUD operations
│   ├── retriever.py        # Hybrid FAISS/TF-IDF retrieval
│   └── consolidator.py     # Duplicate merge + pruning
├── llm/
│   ├── provider.py         # LLM clients (OpenAI/Ollama/Gemini)
│   ├── prompt.py           # Prompt builder with chain-of-thought
│   ├── query.py            # Query analysis + sentiment
│   └── summarizer.py       # Conversation summarization
├── tests/                  # Pytest test suite
└── instance/
    └── memory.db           # SQLite database (auto-created)
```

---

## Troubleshooting

### "[Errno 22] Invalid argument"
Set these environment variables before running:
```powershell
$env:TOKENIZERS_PARALLELISM = "false"
$env:HF_HUB_DISABLE_SYMLINKS = "1"
```
These are already set automatically in `streamlit_app.py`.

### "Ollama not reachable"
Ensure Ollama is running in the background:
```powershell
# Start Ollama if not running
ollama serve
```

### "Model not found"
If `llama3.2:1b` isn't pulled:
```powershell
ollama pull llama3.2:1b
```

### Database or FAISS errors
Delete the `instance/` folder to reset all data:
```powershell
rm -r -Force instance
```
The folder will be recreated on next launch.
