# Multi-Doc RAG

A **multi-document Retrieval-Augmented Generation** chat app — upload several documents (PDF, DOCX) and ask questions across all of them at once. Built with LangChain, FAISS, and Hugging Face embeddings, with a Streamlit interface.

## How it works

```
Upload PDFs/DOCX → chunk → embed (sentence-transformers) → store (FAISS)
    ↓
Query → retrieve top-k across ALL documents → answer
```

## Quick start

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Project structure

| File | Description |
|---|---|
| `app.py` | Streamlit UI |
| `rag/loader.py` | Document loaders (PDF, DOCX) |
| `rag/embedder.py` | Hugging Face embedding wrapper |
| `rag/pipeline.py` | Chunking + FAISS retrieval pipeline |

## Stack

LangChain (community, text-splitters) · FAISS · sentence-transformers · transformers · PyTorch · pypdf · python-docx · Streamlit

## License

No license specified — for learning/reference use.