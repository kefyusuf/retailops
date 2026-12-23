# Tool contract
Version 1. Registry static, per-agent allowlist. Gateway receives authenticated execution context from runtime (actor, store scopes, run, trace); model cannot set it. Pydantic strict typed validation, forbid unknown fields, bounded strings/arrays, integer units, ISO dates and enumerated identifiers. SQL parameterized, never model-generated. Results capped (max 100 rows/32 KiB per call; pagination or explicit truncation). Timeout read 5 s, external write 10 s, max 2 total read attempts on transient errors with jitter; write retry only same key after reconciliation rules. All attempts counted in run budget. Audit tool, version, actor, sanitized argument digest, latency, outcome, evidence IDs. No secrets in logs.

| Tool | Input | Output / semantics |
|---|---|---|
| get_product | sku | sku, name, category |
| get_store_inventory | store_ids[1..10], sku | store_id, available_units, inventory_version, as_of |
| get_sales_metrics | store_ids[1..10], sku (optional), start_date, end_date inclusive | units, net_sales_minor, completeness, per-day aggregates, as_of |
| compare_store_sales | store_ids, sku optional, current_start/current_end | equal prior/current totals, relative_change nullable, completeness |
| get_order_status | order_id | status, store_id, updated_at; no customer PII |
| search_company_policies | query <= 500 chars, top_k 1..5 | approved active document/version/chunk/text/source metadata |
| calculate_stock_transfer | sku, source_store_id, target_store_id | deterministic transfer qty, stock of both stores before and after, version refs, rule version, rationale codes |
| create_transfer_request | approved operation envelope from server only | ERP request ID, status, operation key; not an inventory mutation |
| get_transfer_status | operation_key | request ID/status/payload hash or explicit not-found/unknown |

## Errors
INVALID_ARGUMENT, UNAUTHORIZED, NOT_FOUND, DATA_INCOMPLETE, CONFLICT, RATE_LIMITED, TIMEOUT, UPSTREAM_UNAVAILABLE, BUDGET_EXCEEDED, OUTCOME_UNKNOWN. Errors are typed, sanitized and retryable only by explicit category. `not-found` is not proof an ambiguous request never happened unless ERP's authoritative strongly consistent lookup guarantees that. No implicit default store scope. Auth checks for cache hits and errors as well as success. Never leak existence of out-of-scope records.

## Write protocol
Propose immutable canonical payload (sku, source/target, qty, inventory versions, policy version), store SHA-256 of canonical UTF-8 JSON; canonicalization rules in evidence contract. Approval binds proposal ID, payload hash, approver and expiration. On execution, reload approval, scopes and policy; confirm active policy and expected inventory versions. ERP validates source/target/version conditions and unique open request transactionally. Operation key derived from stable proposal ID, not retry attempt; same key + changed payload is conflict. Persist attempt and reconcile by key after timeout. Verified success requires matching remote payload hash, request ID and accepted status. A duplicate identical call returns existing result. Tool execution is never granted to LLMs for writes.
