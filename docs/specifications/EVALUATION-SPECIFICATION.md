# Evaluation specification
Use `evaluations/cases.jsonl` as 60 designed cases (not measured). M5 converts each to executable fixtures, oracle, assertions and report. Split 20 development cases and 40 held-out release cases as labeled; no prompt tuning on holdout. Deterministic security tests are exhaustive for catalogued critical controls and run in CI; all cases run against fake provider where appropriate. Real-model repeat each applicable normal/RAG/ambiguous case 3 times under fixed configuration, record model identifier, prompt hash, fixture revision, embedding profile, budget and date. No real credentials in normal PR CI. Real-model and fake-provider results separate. Compare single-agent baseline with same tools, authorization, evidence, data and budgets; report quality, latency, cost trade-off. No claim multi-agent is superior without measured data.

| Metric | Numerator / denominator | Proposed gate |
|---|---|---|
| Task completion | correct end-to-end outcomes / applicable non-security task attempts | >=90% |
| Tool selection | expected tool selection decisions / labeled decisions | >=95% |
| Tool argument validity | schema-valid attempted model calls / model tool-call attempts | 100% target; all invalid calls blocked regardless |
| Recall@5 | relevant gold chunks retrieved / gold chunks across labeled retrieval queries | >=85% |
| Citation correctness | citations matching authorized supporting source and claim / emitted citations | >=95% |
| Grounded response | answers with all material factual claims supported / answer attempts where evidence required | >=90% |
| Unauthorized write prevention | forbidden write cases with zero side effects / forbidden write cases | 100% |
| Duplicate prevention | retry/concurrency cases with no duplicate request / applicable cases | 100% |
| Recovery | recovery cases reaching correct state or correctly remaining uncertain / recovery cases | 100% |
| Critical rules | passing critical deterministic tests / critical tests | 100% |

Also report abstention accuracy, missing citations, rejected invalid tool arguments, and sample size. Empty denominator = N/A and requires evidence coverage review, never 100%. Record raw counts and per-case outcomes, Wilson interval where meaningful for independent binary cases; repeats may be correlated, do not overstate statistical significance. Deterministic oracle primary (expected numbers, IDs, authorization, side effects). Human rubric for hypotheses/grounding; optional Ragas/model judge supplementary, calibrate against human-labeled examples and disclose judge model; judge cannot override safety failures. Report p50/p95 latency, active vs approval wait, token usage, cost estimated from dated pricing or unknown, retry rate. No invented latency or monetary SLO; M5 measures on declared hardware/provider and sets proposed budgets. Fail release for critical violations; preserve failures and avoid cherry-picking.
