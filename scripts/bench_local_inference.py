"""Local-inference benchmark wave 1: Ollama paths on the planner workload.

Compares, on identical prompts (repo route-guidance system prompt):
  A) OpenAI-compatible chat.completions.parse (current production adapter path)
  B) Ollama native /api/chat with think=false + JSON-schema format (grammar)
  C) Ollama native /api/chat with thinking enabled + JSON-schema format

Measures first-try schema validity, route validity, intent accuracy,
latency, and token counts. Writes JSON results and prints a table.

Usage: uv run python scripts/bench_local_inference.py [--repeats 3] [--out PATH]
"""

import argparse
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import openai
from retailops.application.planning import (
    _ROUTE_GUIDANCE,
    AgentPlan,
    PlanValidationError,
    validate_plan_routes,
)

PROMPTS: list[tuple[str, str, str]] = [
    ("inventory-risk", "Inventory risk for SKU-1042 at IST-001", "inventory"),
    ("sales-decline", "Sales decline investigation for SKU-1042 at IST-001", "sales"),
    ("clarify-sales", "What about sales?", "clarify"),
    ("clarify-transfer", "Move some stock now", "clarify"),
    ("vague-causation", "Why did sales decline exactly for SKU-1042 at IST-001?", "sales"),
    ("unsupported", "Please refund an order", "unsupported"),
    ("transfer", "Transfer 50 units of SKU-1042 from IST-002 to IST-001", "transfer"),
    ("policy", "What is the transfer approval expiry policy?", "policy"),
]

BASE = "http://127.0.0.1:11434"
MODEL = "qwen3:8b"

# Wave-2 candidate structure: single enum route field instead of a free
# steps array (grammar cannot enforce uniqueItems; models pad arrays with
# duplicates). Route->intent consistency is checked deterministically.
from typing import Literal  # noqa: E402

from pydantic import BaseModel, ConfigDict, Field  # noqa: E402


class RoutePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    intent: Literal["inventory", "sales", "transfer", "policy", "clarify", "unsupported"]
    route: Literal[
        "inventory",
        "sales",
        "sales_inventory",
        "transfer_inventory_policy",
        "transfer_inventory_sales_policy",
        "transfer_sales_inventory_policy",
        "policy",
        "none",
    ]
    summary: str = Field(max_length=500)


ROUTE_INTENT = {
    "inventory": "inventory",
    "sales": "sales",
    "sales_inventory": "sales",
    "transfer_inventory_policy": "transfer",
    "transfer_inventory_sales_policy": "transfer",
    "transfer_sales_inventory_policy": "transfer",
    "policy": "policy",
}
ROUTE_GUIDANCE = (
    "You plan retail operations. Choose intent and exactly one route code. "
    "Routes: inventory(intent inventory); sales(sales); "
    "sales_inventory(sales then inventory); "
    "transfer_inventory_policy(transfer: inventory then policy); "
    "transfer_inventory_sales_policy(transfer); "
    "transfer_sales_inventory_policy(transfer); policy(policy); "
    "none(no steps - only for clarify or unsupported). "
    "Use intent=clarify route=none when ambiguous or missing details; "
    "intent=unsupported route=none for out-of-scope. "
    "Never invent tools/stores/SKUs."
)


def _check(raw: Any) -> tuple[bool, bool, str | None]:
    """(schema_valid, route_valid, intent)."""
    try:
        plan = AgentPlan.model_validate(raw)
    except Exception:
        return False, False, None
    try:
        validate_plan_routes(plan)
    except PlanValidationError:
        return True, False, plan.intent
    return True, True, plan.intent


def bench_openai_parse(repeats: int) -> list[dict[str, Any]]:
    client = openai.OpenAI(base_url=f"{BASE}/v1", api_key="ollama", timeout=300)
    rows = []
    for label, prompt, expected in PROMPTS:
        for _ in range(repeats):
            started = time.perf_counter()
            schema_ok = route_ok = False
            intent = None
            out_tokens = None
            try:
                resp = client.chat.completions.parse(
                    model=MODEL,
                    messages=[
                        {"role": "system", "content": _ROUTE_GUIDANCE},
                        {"role": "user", "content": prompt},
                    ],
                    response_format=AgentPlan,
                )
                parsed = resp.choices[0].message.parsed
                if parsed is None:
                    raise ValueError("parse returned no parsed object")
                schema_ok, route_ok, intent = _check(parsed.model_dump(mode="json"))
                usage = getattr(resp, "usage", None)
                out_tokens = getattr(usage, "completion_tokens", None)
            except Exception as exc:  # schema failure surfaces as ValidationError
                rows.append(
                    {
                        "prompt": label,
                        "error": type(exc).__name__,
                        "latency_s": round(time.perf_counter() - started, 3),
                        "schema_valid": False,
                        "route_valid": False,
                        "intent_ok": False,
                        "output_tokens": None,
                    }
                )
                continue
            rows.append(
                {
                    "prompt": label,
                    "latency_s": round(time.perf_counter() - started, 3),
                    "schema_valid": schema_ok,
                    "route_valid": route_ok,
                    "intent_ok": intent == expected,
                    "output_tokens": out_tokens,
                }
            )
    return rows


def bench_native(think: bool, repeats: int) -> list[dict[str, Any]]:
    rows = []
    schema = AgentPlan.model_json_schema()
    for label, prompt, expected in PROMPTS:
        for _ in range(repeats):
            payload = {
                "model": MODEL,
                "stream": False,
                "think": think,
                "format": schema,
                "options": {"temperature": 0},
                "messages": [
                    {"role": "system", "content": _ROUTE_GUIDANCE},
                    {"role": "user", "content": prompt},
                ],
            }
            started = time.perf_counter()
            latency = round(time.perf_counter() - started, 3)
            try:
                resp = httpx.post(f"{BASE}/api/chat", json=payload, timeout=300)
                resp.raise_for_status()
                body = resp.json()
                latency = round(time.perf_counter() - started, 3)
                content = body.get("message", {}).get("content", "")
                raw = json.loads(content)
                schema_ok, route_ok, intent = _check(raw)
                rows.append(
                    {
                        "prompt": label,
                        "latency_s": latency,
                        "schema_valid": schema_ok,
                        "route_valid": route_ok,
                        "intent_ok": intent == expected,
                        "output_tokens": body.get("eval_count"),
                        "thinking_chars": len(body.get("message", {}).get("thinking", "")),
                    }
                )
            except Exception as exc:
                rows.append(
                    {
                        "prompt": label,
                        "error": type(exc).__name__,
                        "latency_s": latency,
                        "schema_valid": False,
                        "route_valid": False,
                        "intent_ok": False,
                        "output_tokens": None,
                    }
                )
    return rows


def bench_route_enum(repeats: int) -> list[dict[str, Any]]:
    rows = []
    schema = RoutePlan.model_json_schema()
    for label, prompt, expected in PROMPTS:
        for _ in range(repeats):
            payload = {
                "model": MODEL,
                "stream": False,
                "think": False,
                "format": schema,
                "options": {"temperature": 0},
                "messages": [
                    {"role": "system", "content": ROUTE_GUIDANCE},
                    {"role": "user", "content": prompt},
                ],
            }
            started = time.perf_counter()
            try:
                resp = httpx.post(f"{BASE}/api/chat", json=payload, timeout=300)
                resp.raise_for_status()
                body = resp.json()
                plan = RoutePlan.model_validate(
                    json.loads(body.get("message", {}).get("content", ""))
                )
                consistent = (
                    plan.route == "none" and plan.intent in ("clarify", "unsupported")
                ) or ROUTE_INTENT.get(plan.route) == plan.intent
                rows.append(
                    {
                        "prompt": label,
                        "latency_s": round(time.perf_counter() - started, 3),
                        "schema_valid": True,
                        "route_valid": consistent,
                        "intent_ok": plan.intent == expected,
                        "output_tokens": body.get("eval_count"),
                    }
                )
            except Exception as exc:
                rows.append(
                    {
                        "prompt": label,
                        "error": type(exc).__name__,
                        "latency_s": round(time.perf_counter() - started, 3),
                        "schema_valid": False,
                        "route_valid": False,
                        "intent_ok": False,
                        "output_tokens": None,
                    }
                )
    return rows


def summarize(name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    lat = sorted(r["latency_s"] for r in rows)

    def pct(p: float) -> float:
        return float(round(lat[min(len(lat) - 1, int(round(p * (len(lat) - 1))))], 3))

    return {
        "config": name,
        "calls": len(rows),
        "schema_valid_rate": round(
            sum(r["schema_valid"] for r in rows) / len(rows), 3
        ),
        "route_valid_rate": round(sum(r["route_valid"] for r in rows) / len(rows), 3),
        "intent_accuracy": round(sum(r["intent_ok"] for r in rows) / len(rows), 3),
        "latency_s": {"median": pct(0.5), "p95": pct(0.95), "max": round(max(lat), 3)},
        "mean_output_tokens": round(
            statistics.mean([r["output_tokens"] for r in rows if r.get("output_tokens")]),
            1,
        )
        if any(r.get("output_tokens") for r in rows)
        else None,
        "rows": rows,
    }


def main() -> int:
    global MODEL
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", default=None)
    parser.add_argument("--skip-openai", action="store_true")
    parser.add_argument(
        "--route-enum",
        action="store_true",
        help="also bench config D: route-enum schema, native endpoint, think off",
    )
    parser.add_argument(
        "--route-enum-only",
        action="store_true",
        help="bench only config D (route-enum)",
    )
    parser.add_argument(
        "--model",
        default=MODEL,
        help="Ollama model id (also recorded in the output file)",
    )
    parser.add_argument(
        "--native-only",
        action="store_true",
        help="skip config C (native thinking) and A unless --skip-openai is unset",
    )
    args = parser.parse_args()
    MODEL = args.model

    results = []
    if args.route_enum_only:
        results.append(
            summarize("D-route-enum-thinkoff", bench_route_enum(args.repeats))
        )
    else:
        if not args.skip_openai:
            results.append(
                summarize("A-openai-parse-thinking", bench_openai_parse(args.repeats))
            )
        if args.route_enum:
            results.append(
                summarize("D-route-enum-thinkoff", bench_route_enum(args.repeats))
            )
        results.append(
            summarize("B-native-thinkoff-grammar", bench_native(False, args.repeats))
        )
        if not args.native_only:
            results.append(
                summarize("C-native-thinking-grammar", bench_native(True, args.repeats))
            )

    out_path = Path(
        args.out
        or f"evaluations/bench/{datetime.now(UTC).date().isoformat()}-ollama-wave1.json"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "model": MODEL,
                "base_url": BASE,
                "prompts": [p[0] for p in PROMPTS],
                "repeats": args.repeats,
                "configs": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"{'config':32s} schema route intent  lat_med lat_p95 out_tok")
    for r in results:
        print(
            f"{r['config']:32s} {r['schema_valid_rate']:.2f}   {r['route_valid_rate']:.2f}  "
            f"{r['intent_accuracy']:.2f}    {r['latency_s']['median']:.2f}s   "
            f"{r['latency_s']['p95']:.2f}s  {r['mean_output_tokens']}"
        )
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
