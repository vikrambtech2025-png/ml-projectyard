import logging
import uuid

import inngest
import inngest.fast_api
from dotenv import load_dotenv
from fastapi import FastAPI

from custom_types import RAGChunkSrc, RAGQueryResult, RAGSearchResult, RagUpsertResult
from data_loader import chat_complete, embed_texts, load_chunk_pdf
from vector_db import QdrantStorage

load_dotenv(override=True)

inngest_client = inngest.Inngest(
    app_id="rag_app",
    logger=logging.getLogger("uvicorn"),
    is_production=False,
    serializer=inngest.PydanticSerializer(),
)


@inngest_client.create_function(
    fn_id="rag-ingest-pdf",
    name="RAG : Ingest PDF",
    trigger=inngest.TriggerEvent(event="rag/ingest_pdf"),
)
async def rag_ingest_pdf(ctx: inngest.Context):
    def _load(ctx: inngest.Context) -> RAGChunkSrc:
        pdf_path = ctx.event.data.get("pdf-path")
        if not pdf_path:
            raise ValueError("missing required event data: 'pdf-path'")
        source_id = ctx.event.data.get("source-id", pdf_path)
        chunked = load_chunk_pdf(pdf_path)  # [{text, page}, ...]
        return RAGChunkSrc(
            chunk=[c["text"] for c in chunked],
            pages=[c["page"] for c in chunked],
            source_id=source_id,
        )

    def _upsert(chunks_and_src: RAGChunkSrc) -> RagUpsertResult:
        chunks = chunks_and_src.chunk
        pages = chunks_and_src.pages or [""] * len(chunks)
        source_id = chunks_and_src.source_id
        # Deterministic ids make ingestion idempotent: re-ingesting the same
        # chunk text upserts the same point instead of duplicating it.
        ids = [str(uuid.uuid5(uuid.NAMESPACE_URL, chunk)) for chunk in chunks]
        payloads = [
            {"source_id": source_id, "chunk": chunk, "page": page}
            for chunk, page in zip(chunks, pages)
        ]
        vecs = embed_texts(chunks)
        QdrantStorage().upsert(ids, vecs, payloads)
        return RagUpsertResult(inngested=len(chunks))

    chunks_and_src = await ctx.step.run(
        "load and chunk", lambda: _load(ctx), output_type=RAGChunkSrc
    )
    inngested = await ctx.step.run(
        "embed-and-upsert", lambda: _upsert(chunks_and_src), output_type=RagUpsertResult
    )
    return inngested.model_dump()


@inngest_client.create_function(
    fn_id="rag-query-pdf",
    trigger=inngest.TriggerEvent(event="rag/query_pdf"),
)
async def rag_query_pdf(ctx: inngest.Context) -> dict:
    def _Search(question: str, top_k: int = 5) -> RAGSearchResult:
        query_vec = embed_texts([question])[0]
        store = QdrantStorage()
        found = store.search(query_vec, top_k=top_k)
        return RAGSearchResult(
            context=found["context"],
            sources=found["sources"],
            pages=found["pages"],
        )

    question = ctx.event.data["question"]
    top_k = int(ctx.event.data.get("top_k", 5))

    found = await ctx.step.run(
        "embed-and-search", lambda: _Search(question, top_k), output_type=RAGSearchResult
    )

    context_block = "\n\n".join([f"- {c}" for c in found.context])
    user_context = (
        "Answer the question using the context below. Keep it concise and accurate; "
        "quote the specific figures from the context.\n\n"
        f"Context:\n{context_block}\n\n"
        f"Question: {question}"
    )

    answer = await ctx.step.run(
        "llm-answer",
        lambda: chat_complete(
            messages=[
                {"role": "system", "content": "You answer questions using only the provided context"},
                {"role": "user", "content": user_context},
            ],
            max_tokens=1024,
            temperature=0.2,
        ),
    )
    return RAGQueryResult(
        answer=answer,
        sources=found.sources,
        pages=found.pages,
        num_context=len(found.context),
    ).model_dump()


app = FastAPI()

inngest.fast_api.serve(app, inngest_client, [rag_ingest_pdf, rag_query_pdf])