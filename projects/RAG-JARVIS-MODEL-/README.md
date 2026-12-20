# RAG-JARVIS Model

A **voice-enabled JARVIS-style AI assistant** built on Retrieval-Augmented Generation with persistent **ChromaDB vector memory** — LangChain + Hugging Face embeddings for document grounding, plus speech input/output and a Streamlit dashboard.

## Components

| File | Description |
|---|---|
| `agent.py` | Assistant agent orchestration (tools + memory) |
| `rag.py` | RAG pipeline over ChromaDB with sentence embeddings |
| `llm.py` | LLM wiring (LangChain / Hugging Face) |
| `tools.py` | Assistant tools (retrieval, utilities) |
| `voice.py` | Speech-to-text + text-to-speech |
| `streamlit_app.py` · `app.py` | UI / API entry points |
| `db/chroma.sqlite3` | Local ChromaDB vector store |

## Quick start

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Configure API keys via environment variables (e.g. `.env`) before starting.

## Stack

ChromaDB · LangChain (community, huggingface) · sentence-transformers · pypdf · Streamlit · SpeechRecognition · pyttsx3

## License

No license specified — for learning/reference use.