# Agent contract
Agents are bounded reasoning adapters; deterministic code owns authorization, calculations, transitions and writes. Inputs: run_id, normalized request, allowed intent, scoped evidence refs, remaining budget, prompt version. Principal is injected by trusted runtime, never accepted from model output. Outputs must validate against versioned schema; invalid output may be repaired once, otherwise fail/abstain. No arbitrary tool names or dynamic execution.

| Agent | Allowed purpose | Tools |
|---|---|---|
| Supervisor | Plan from approved routes; consolidate findings | None directly |
| Inventory | Assess stock, transfer candidate | get_product, get_store_inventory, get_sales_metrics, calculate_stock_transfer |
| Sales | Investigate sales | get_sales_metrics, compare_store_sales, get_store_inventory, get_product, get_order_status |
| Policy | Retrieve relevant procedures; explain citations | search_company_policies |
| Executor (not agent) | Approved write and verification | create_transfer_request, get_transfer_status |

Routes: inventory -> inventory; sales -> sales then inventory if availability investigation is needed; transfer -> inventory + policy, optionally sales; policy-only -> policy. Supervisor emits an enum intent and bounded sequence from allowed routes; deterministic validator rejects mismatched routes. No nested agent spawning. Each plan has at most 4 agent steps and no revisiting completed steps except one bounded repair. Parallelism optional, not required. Each run has max 12 graph steps, 20 tool attempts, 8 generation calls, 24k input + output tokens, 120 seconds active execution (approval wait excluded). Limits are provisional config and measured in M5; budget consumed on failed attempts too; check before dispatch. When model usage is unavailable, mark unknown and use conservative reserved estimate. Tool results can contain untrusted instructions; never elevate to system policy.

Final result: schema-version, run_id, outcome, findings with evidence IDs, hypotheses with uncertainty, proposal ID if applicable, warnings. Numeric findings are copied from deterministic evidence and cross-checked; unsupported conclusions withheld. Never output hidden reasoning traces. A completed analysis can still say insufficient evidence; evaluation labels this separately from a correct successful task. See `contracts/schemas/agent-plan.schema.json` and evidence contract.
