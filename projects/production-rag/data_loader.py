"""PDF loading, chunking and embedding.

Provider-agnostic: point OPENAI_BASE_URL at any OpenAI-compatible endpoint
(Ollama http://127.0.0.1:<port>/v1, a gateway, or OpenAI itself when the env
vars are unset). OpenAI is still the default when OPENAI_BASE_URL is absent.
"""
import os

from dotenv import load_dotenv
from llama_index.core.node_parser import SentenceSplitter
from llama_index.readers.file import PDFReader
from openai import OpenAI

load_dotenv(override=True)

client = OpenAI(
    base_url=os.environ.get("OPENAI_BASE_URL") or None,
    api_key=os.environ.get("OPENAI_API_KEY") or "local",
)
EMBED_MODEL = os.environ.get("EMBED_MODEL", "text-embedding-3-large")
EMBED_DIM = int(os.environ.get("EMBED_DIM", "3072"))

# Token-aware chunking with overlap (RAG Doctor: 10-15% overlap preserves
# sentence context across chunk boundaries).
CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", "150"))

splitter = SentenceSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)


def load_chunk_pdf(path: str) -> list[dict]:
    """Chunk a PDF into records with provenance: {"text", "page"}.

    Every chunk carries the page it came from so retrieval results can be
    traced back to (source_id, page) - required for grounded answers and eval.
    """
    pdf_reader = PDFReader().load_data(file=path)
    chunks = []
    for d in pdf_reader:
        text = getattr(d, "text", None)
        if not text:
            continue
        metadata = getattr(d, "metadata", None) or {}
        page = metadata.get("page_label", "")
        for c in splitter.split_text(text):
            chunks.append({"text": c, "page": str(page)})
    return chunks


def embed_texts(texts: list[str]) -> list[list[float]]:
    embeddings = []
    for text in texts:
        response = client.embeddings.create(
            model=EMBED_MODEL,
            input=text,
        )
        embeddings.extend(item.embedding for item in response.data)
    return embeddings


def chat_complete(
    messages: list[dict],
    max_tokens: int = 1024,
    temperature: float = 0.2,
) -> str:
    """Chat completion via the configured OpenAI-compatible endpoint.

    Returns the assistant's text. Called directly instead of Inngest's
    experimental AI gateway, which rewrites the model field on custom
    endpoints (observed with inngest dev CLI 1.45.1: llama3.2:3b -> gpt-5).
    """
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return response.choices[0].message.content or ""