"""Cross-encoder reranking experiment for issue #41 (offline, measured).

Standard IR cascade probe: production deterministic selection vs a
local cross-encoder (bge-reranker-v2-m3 via vLLM /rerank) applied to
the same candidate pool (chunks matching >=2 query terms).

Variants (chunk-level precision/recall vs gold docs, like frozen eval):
  A deterministic production selection (RetrievalService top_k=5)
  B cross-encoder top-5 by score
  C cross-encoder, absolute threshold score >= 0.5
  D cross-encoder, relative threshold score >= 0.5 * top score
  E deterministic set filtered by cross score >= 0.5
  F cross-encoder top-1 only

Usage:
  RETAILOPS_DATABASE_URL=... uv run python scripts/bench_cross_encoder.py \
    --base-url http://127.0.0.1:8003 --model BAAI/bge-reranker-v2-m3
"""

import argparse
import json
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from retailops.application.principal import Principal
from retailops.evaluations.binder import bind_case, load_cases
from retailops.rag.retrieval import RetrievalService, matched_term_count
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]


def variant_metrics(cases: list[dict[str, Any]], key: str) -> dict[str, Any]:
    correct = emitted = gold_hit = gold_total = 0
    for case in cases:
        docs = case[key]
        gold = set(case["gold"])
        emitted += len(docs)
        correct += sum(1 for d in docs if d in gold)
        gold_total += len(gold)
        gold_hit += len(gold & set(docs))
    return {
        "precision": round(correct / emitted, 3) if emitted else None,
        "recall": round(gold_hit / gold_total, 3) if gold_total else None,
        "correct": correct,
        "emitted": emitted,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8003")
    parser.add_argument("--model", default="BAAI/bge-reranker-v2-m3")
    parser.add_argument("--db-url", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    db_url = (args.db_url or os.getenv("RETAILOPS_DATABASE_URL", "")).replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
    engine = create_engine(
        db_url, connect_args={"options": "-csearch_path=eval_app_schema,public"}
    )
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with engine.connect() as conn:
        chunk_rows = conn.execute(
            text("SELECT chunk_id, document_id, text, heading_path FROM chunks")
        ).all()
        profile_id = conn.execute(
            text("SELECT DISTINCT embedding_profile_id FROM chunks LIMIT 1")
        ).scalar()

    from retailops.providers.fake import FakeProvider
    from retailops.rag.ingestion import EmbeddingProfile

    retrieval = RetrievalService(
        factory,
        embedding_provider=FakeProvider(responses=[], embedding_dimensions=153),
        profile=EmbeddingProfile(str(profile_id), "eval-corpus", 768),
        use_vector=False,
    )
    principal = Principal("analyst-ist", "analyst", frozenset({"IST"}))

    cases: list[dict[str, Any]] = []
    latencies: list[float] = []
    with httpx.Client() as client:
        for case in load_cases(ROOT / "evaluations" / "cases.jsonl"):
            if case.category != "rag":
                continue
            bound = bind_case(case)
            if bound.kind != "rag_query" or bound.params.get("expect_abstain"):
                continue
            query = str(bound.params["query"])
            gold = list(bound.params.get("expected_document_ids") or [])
            terms = list(dict.fromkeys(re.findall(r"[^\W_]+", query.lower())))
            pool = [
                (cid, did, txt)
                for cid, did, txt, _ in chunk_rows
                if matched_term_count(txt, terms) >= 2
            ]
            deterministic = retrieval.search(principal, query, top_k=5)
            det_docs = [c.document_id for c in deterministic.citations]
            det_ids = [c.chunk_id for c in deterministic.citations]

            scores: dict[str, float] = {}
            if pool:
                started = time.perf_counter()
                resp = client.post(
                    f"{args.base_url}/rerank",
                    json={
                        "model": args.model,
                        "query": query,
                        "documents": [txt for _, _, txt in pool],
                    },
                    timeout=300,
                )
                resp.raise_for_status()
                latencies.append(time.perf_counter() - started)
                for item in resp.json()["results"]:
                    scores[pool[item["index"]][0]] = float(item["relevance_score"])

            ranked = sorted(pool, key=lambda p: -scores.get(p[0], 0.0))
            top_score = scores.get(ranked[0][0], 0.0) if ranked else 0.0
            cases.append(
                {
                    "id": case.id,
                    "query": query,
                    "gold": gold,
                    "pool_size": len(pool),
                    "deterministic": det_docs,
                    "B_top5": [did for _, did, _ in ranked[:5]],
                    "C_abs05": [
                        did for cid, did, _ in ranked if scores.get(cid, 0) >= 0.5
                    ],
                    "D_rel05": [
                        did
                        for cid, did, _ in ranked
                        if scores.get(cid, 0) >= 0.5 * top_score
                    ],
                    "E_det_filtered": [
                        did
                        for cid, did in zip(det_ids, det_docs, strict=True)
                        if scores.get(cid, 0) >= 0.5
                    ],
                    "F_top1": [ranked[0][1]] if ranked else [],
                    "scores": [
                        {
                            "chunk_id": cid,
                            "document_id": did,
                            "score": round(scores.get(cid, 0.0), 4),
                        }
                        for cid, did, _ in ranked
                    ],
                }
            )
            print(
                case.id,
                "gold",
                gold,
                "top:",
                [(did, round(scores.get(cid, 0), 3)) for cid, did, _ in ranked[:4]],
            )

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "reranker_model": args.model,
        "reranker_base_url": args.base_url,
        "rerank_latency_s_median_per_query": round(
            sorted(latencies)[len(latencies) // 2], 3
        )
        if latencies
        else None,
        "variants": {
            key: variant_metrics(cases, key)
            for key in (
                "deterministic",
                "B_top5",
                "C_abs05",
                "D_rel05",
                "E_det_filtered",
                "F_top1",
            )
        },
        "cases": cases,
    }
    out = Path(
        args.out
        or f"evaluations/bench/{datetime.now(UTC).date().isoformat()}-cross-encoder.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["variants"], indent=2))
    print(f"rerank median/query: {result['rerank_latency_s_median_per_query']}s")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
