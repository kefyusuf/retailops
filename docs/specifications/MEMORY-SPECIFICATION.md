# Memory and lifecycle
| Class | Store | Authority / lifecycle |
|---|---|---|
| Working | graph state | transient references and bounded plan; no secrets |
| Session | PostgreSQL | actor-owned conversation summaries; not authority; default 30 days |
| Execution | durable checkpointer | workflow state, schema version, graph version; active runs retained until resolved, terminal default 30 days |
| Semantic | PostgreSQL/pgvector | only approved document revisions; active retrieval excludes retired records |
| Episodic | PostgreSQL | past verified findings/operation refs, actor-scoped; default 90 days |
| Audit | append-only logical events | operational accountability, default 90 days; no raw prompt or PII |

Retention values are demo defaults, not regulatory compliance. Owner can configure bounded retention; never delete unresolved operation state. Foreign-key retention dependencies and evidence snapshots must be addressed before deletion. Store only necessary typed state; no arbitrary model memory writes. Session recall cannot authorize a write or supply current stock. Revalidate actor, policy, version, evidence age and business preconditions. Cache keys include principal scope and active policy/profile version or cache disabled initially. No raw reasoning logs. Checkpoint migration strategy: version graph/schema; do not resume incompatible runs with changed graph silently; mark BLOCKED operationally, reconcile or migrate under reviewed procedure. Verify restart and isolation tests. Business outcome and approval are authoritative in application DB, not checkpoint contents.
