"""Retrieval evaluation for production-rag (RAG Doctor: measure first).

Golden queries -> hit@3/5/10, mrr@10, ndcg@5 against the (source_id, page)
of the first retrieved chunk that matches. Reuses the metric implementation
from the colpali-rag eval so numbers are comparable across the two repos.

Run:
    .venv\\Scripts\\python evals\\run.py --out evals\\results\\local.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data_loader import embed_texts
from vector_db import QdrantStorage

DEFAULT_GOLDEN = Path(__file__).resolve().parent / "golden_queries.json"
RECALL_K = (3, 5, 10)


def ndcg_at_k(relevant: list[int], k: int = 5) -> float:
    """Binary relevance, IDCG from the ideal ordering of the same labels."""
    if not relevant:
        return 0.0
    dcg = sum((1.0 / math.log2(i + 2)) for i, r in enumerate(relevant[:k]) if r)
    ideal = sorted(relevant, reverse=True)[:k]
    idcg = sum((1.0 / math.log2(i + 2)) for i, r in enumerate(ideal) if r)
    return dcg / idcg if idcg else 0.0


def _retrieve_ranked(store: QdrantStorage, query: str, top_k: int) -> list[tuple[str, str]]:
    """Ordered (source_id, page) list of the top-k retrieved points."""
    qv = embed_texts([query])[0]
    res = store.client.query_points(
        collection_name=store.collection_name,
        query=qv,
        with_payload=True,
        limit=top_k,
    )
    ranked = []
    for r in res.points:
        payload = getattr(r, "payload", None) or {}
        ranked.append((str(payload.get("source_id", "")), str(payload.get("page", ""))))
    return ranked


def evaluate(golden: list[dict[str, Any]], top_k: int = 10) -> dict[str, Any]:
    store = QdrantStorage()
    max_k = min(top_k, max(RECALL_K))
    hits = {k: 0 for k in RECALL_K}
    rr_sum = 0.0
    ndcg5_sum = 0.0
    per_query: list[dict[str, Any]] = []

    for item in golden:
        expected_src = item["expected_src"]
        expected_page = int(item["expected_page"])
        ranked = _retrieve_ranked(store, item["query"], max_k)
        rank = next(
            (i for i, (src, page) in enumerate(ranked)
             if src == expected_src and page == str(expected_page)),
            None,
        )
        for k in RECALL_K:
            if rank is not None and rank < k:
                hits[k] += 1
        relevant = [1 if i == rank else 0 for i in range(len(ranked))] if rank is not None else []
        rr_sum += 1.0 / (rank + 1) if rank is not None else 0.0
        ndcg5_sum += ndcg_at_k(relevant, 5)
        per_query.append({
            "query": item["query"],
            "expected": f"{expected_src} p{expected_page}",
            "rank": rank,
            "hit@5": bool(rank is not None and rank < 5),
        })

    n = float(len(golden))
    return {
        "n": n,
        "top_k": max_k,
        "hit@3": hits[3] / n,
        "hit@5": hits[5] / n,
        "hit@10": hits[10] / n,
        "mrr@10": rr_sum / n,
        "ndcg@5": ndcg5_sum / n,
        "per_query": per_query,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="production-rag-eval", description="Run retrieval evaluation")
    parser.add_argument("--golden", default=str(DEFAULT_GOLDEN), help="golden queries JSON")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--out", help="write results JSON to this path (e.g. evals/results/local.json)")
    args = parser.parse_args(argv)

    with Path(args.golden).open("r", encoding="utf-8") as fh:
        golden = json.load(fh)

    metrics = evaluate(golden, top_k=args.top_k)
    print(f"n        : {metrics['n']}")
    print(f"top_k    : {metrics['top_k']}")
    print(f"hit@3    : {metrics['hit@3']:.3f}")
    print(f"hit@5    : {metrics['hit@5']:.3f}")
    print(f"hit@10   : {metrics['hit@10']:.3f}")
    print(f"mrr@10   : {metrics['mrr@10']:.3f}")
    print(f"ndcg@5   : {metrics['ndcg@5']:.3f}")
    print("per-query:")
    for pq in metrics["per_query"]:
        tag = "HIT" if pq["hit@5"] else "miss"
        print(f"  [{tag:4}] rank={pq['rank']}  {pq['expected']}  {pq['query']}")

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())