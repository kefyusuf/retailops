"""Offline LLM-judge reranking experiment for issue #41.

Question: can a bounded local LLM judge distinguish gold-supporting
chunks from tangential-but-authorized chunks where deterministic
lexical selection (ts_rank + sentence/rank gates) ties?

Pool: chunks matching >=2 query terms (production floor) from the eval
corpus in PostgreSQL. Variants measured per query:
  A) production deterministic selection (RetrievalService, top_k=5)
  B) judge-only: chunks the judge marks relevant
  C) judge-filtered deterministic: A filtered by judge relevance

Metrics are chunk-level like the frozen eval: precision =
gold-doc chunks / emitted chunks, recall = gold docs found / gold docs.

Usage:
  RETAILOPS_DATABASE_URL=... uv run python scripts/bench_reranker.py \
    --base-url http://127.0.0.1:8002/v1 --model Qwen/Qwen3-8B-AWQ
"""

import argparse
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict
from retailops.application.principal import Principal
from retailops.evaluations.binder import bind_case, load_cases
from retailops.rag.retrieval import RetrievalService, matched_term_count
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]

SYSTEM = (
    "You are a relevance judge for policy retrieval. Mark relevant=true ONLY "
    "if the excerpt directly states a rule, number, threshold, or procedure "
    "that answers the query. Mere topical overlap, background definitions "
    "without the asked rule, or related-but-different procedures are "
    "relevant=false. Judge only the excerpt text, not prior knowledge."
)
SYSTEM_STRICT = (
    "You are a strict relevance judge for policy retrieval. Mark "
    "relevant=true ONLY if this excerpt is a DIRECT and COMPLETE answer to "
    "the query: it must contain the exact rule, number, or procedure asked "
    "for, stated as an authoritative instruction. If the excerpt merely "
    "relates to the topic, states a similar rule for a different situation, "
    "or covers only part of the query, mark relevant=false. When in doubt, "
    "mark false. Judge only the excerpt text, not prior knowledge."
)

SCHEMA = {
    "type": "object",
    "properties": {"relevant": {"type": "boolean"}},
    "required": ["relevant"],
    "additionalProperties": False,
}


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relevant: bool


def judge(
    client: httpx.Client,
    base_url: str,
    model: str,
    query: str,
    text: str,
    system: str = SYSTEM,
) -> bool:
    resp = client.post(
        f"{base_url}/chat/completions",
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": f"Query: {query}\n\nExcerpt:\n{text[:800]}",
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "Verdict", "strict": True, "schema": SCHEMA},
            },
            "temperature": 0,
            "max_tokens": 64,
        },
        timeout=300,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return Verdict.model_validate(json.loads(content)).relevant


def metrics(cases: list[dict[str, Any]], key: str) -> dict[str, Any]:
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
    parser.add_argument("--base-url", default="http://127.0.0.1:8002/v1")
    parser.add_argument("--model", default="Qwen/Qwen3-8B-AWQ")
    parser.add_argument(
        "--db-url", default=None, help="defaults to RETAILOPS_DATABASE_URL"
    )
    parser.add_argument("--out", default=None)
    parser.add_argument(
        "--strict", action="store_true", help="use the strict judge prompt"
    )
    args = parser.parse_args()

    import os

    db_url = (args.db_url or os.getenv("RETAILOPS_DATABASE_URL", "")).replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
    engine = create_engine(
        db_url, connect_args={"options": "-csearch_path=eval_app_schema,public"}
    )
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with engine.connect() as conn:
        chunk_rows = conn.execute(
            text("SELECT chunk_id, document_id, text FROM chunks")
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
                for cid, did, txt in chunk_rows
                if matched_term_count(txt, terms) >= 2
            ]
            deterministic = retrieval.search(principal, query, top_k=5)
            det_docs = [c.document_id for c in deterministic.citations]
            judge_docs: list[str] = []
            judge_by_chunk: dict[str, bool] = {}
            for cid, did, txt in pool:
                started = time.perf_counter()
                relevant = judge(
                    client,
                    args.base_url,
                    args.model,
                    query,
                    txt,
                    system=SYSTEM_STRICT if args.strict else SYSTEM,
                )
                latencies.append(time.perf_counter() - started)
                judge_by_chunk[cid] = relevant
                if relevant:
                    judge_docs.append(did)
            filtered_docs = [
                c.document_id
                for c in deterministic.citations
                if judge_by_chunk.get(c.chunk_id, True)
            ]
            cases.append(
                {
                    "id": case.id,
                    "query": query,
                    "gold": gold,
                    "pool_size": len(pool),
                    "deterministic": det_docs,
                    "judge_only": judge_docs,
                    "judge_filtered": filtered_docs,
                    "pool_doc_ids": [d for _, d, _ in pool],
                }
            )
            print(case.id, "gold", gold, "det", det_docs, "judge", judge_docs)

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "judge_model": args.model,
        "judge_base_url": args.base_url,
        "judge_latency_s_median": round(sorted(latencies)[len(latencies) // 2], 3)
        if latencies
        else None,
        "judge_calls": len(latencies),
        "variants": {
            "A_deterministic": metrics(cases, "deterministic"),
            "B_judge_only": metrics(cases, "judge_only"),
            "C_judge_filtered": metrics(cases, "judge_filtered"),
        },
        "cases": cases,
    }
    out = Path(
        args.out
        or f"evaluations/bench/{datetime.now(UTC).date().isoformat()}-reranker-judge.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["variants"], indent=2))
    print(
        f"judge median latency: {result['judge_latency_s_median']}s over {len(latencies)} calls"
    )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
