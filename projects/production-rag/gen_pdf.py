import random
from fpdf import FPDF

random.seed(42)

WORD_BANK = [
    "vector", "retrieval", "embedding", "chunk", "context", "semantic",
    "pipeline", "document", "query", "index", "token", "neural", "search",
    "rank", "latency", "precision", "recall", "metadata", "database",
    "relevance", "encoder", "decoder", "attention", "similarity", "candidate",
    "ingestion", "normalization", "deduplication", "filter", "rerank",
    "hybrid", "sparse", "dense", "corpus", "fragment", "paragraph", "passage",
]

TOPICS = [
    "Vector databases store high-dimensional embeddings and support approximate nearest neighbor search over millions of vectors.",
    "Chunking strategy dramatically affects retrieval quality: too small loses context, too large dilutes relevance.",
    "Hybrid search combines lexical and semantic signals to improve precision and recall on long-tail queries.",
    "Embedding models map text into dense vectors where cosine similarity approximates semantic relatedness.",
    "Metadata filtering narrows the search space before vector scoring, reducing latency and improving accuracy.",
    "Reranking models cross-encode query-document pairs to refine the top-k candidates produced by bi-encoder retrieval.",
    "Ingestion pipelines normalize text, split into chunks, embed, and upsert into the vector store with deduplication.",
    "Query routing decides whether to use full-text search, vector search, or a hybrid blend based on query characteristics.",
]

def make_page(seed, n_paras=6, words_per_para=140):
    rng = random.Random(seed)
    paras = []
    for p in range(n_paras):
        topic = rng.choice(TOPICS)
        words = []
        for _ in range(words_per_para):
            words.append(rng.choice(WORD_BANK))
        # sprinkle the topic sentence in
        text = topic + " " + " ".join(words)
        paras.append(text)
    return paras

pdf = FPDF()
pdf.set_auto_page_break(auto=True, margin=20)
pdf.set_font("Helvetica", size=11)

NUM_PAGES = 40
for i in range(NUM_PAGES):
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, f"Section {i + 1}", ln=True, align="L")
    pdf.ln(4)
    pdf.set_font("Helvetica", size=11)
    for para in make_page(seed=1000 + i):
        pdf.multi_cell(0, 6, para)
        pdf.ln(2)

out = r"D:\AI-Projects\Production Rag\sample_doc.pdf"
pdf.output(out)
print("wrote", out, "pages:", NUM_PAGES)
