# Logical data model
Draft, implementation and migration review in M1–M4. All identifiers opaque except fixture business keys. All timestamps UTC; local business dates separate. FK/indexes on scoped lookup paths. PostgreSQL transactions and constraints enforce critical invariants, not application validation alone. Mock ERP owns its operational tables in a separate database or restricted schema. Application does not mutate them directly.

| Owner | Entity | Essential fields and invariant |
|---|---|---|
| ERP | stores | store_id PK, region, timezone |
| ERP | products | sku PK, name, category |
| ERP | inventory | (store_id,sku) PK, available_units >=0, monotonic version, as_of |
| ERP | daily_sales | (store_id,sku,business_date) PK, units >=0, net_sales_minor >=0; missing row is unknown, not zero |
| ERP | orders | order_id PK, store_id FK, status, updated_at; no PII |
| ERP | transfer_requests | request_id PK, unique operation_key, payload_hash, sku, source/target stores, qty 1..50, expected versions, status; source != target; partial unique index for open requests per SKU/source/target |
| App | users, user_regions | user_id, password_hash, role, active; (user_id,region) unique |
| App | runs | run_id PK, actor_id, status, outcome, normalized request, graph_version, timestamps, state_version; unique (actor_id, client_idempotency_key) and request digest |
| App | dispatch_jobs | job_id, run_id, dispatch_generation, eligibility, lease_owner, lease_until, fence; unique (run_id,generation) |
| App | run_events | (run_id,sequence) PK, type, sanitized payload, created_at |
| App | evidence | evidence_id PK, run_id FK, source locator, scope, digest, sanitized payload, observed_at |
| App | proposals | proposal_id PK, run_id, proposer_id, canonical bytes, payload digest, version refs, expires_at |
| App | approvals | approval_id PK, proposal_id unique, approver_id, digest, decision, decided_at, expires_at; immutable decision after CAS |
| App | operation_attempts | operation_key unique, proposal_id unique, digest, status, remote_request_id, last_attempt_at, attempt_count; append-only attempt event history |
| App | documents, document_revisions | document_id, revision composite unique, status, content hash, language, effective scope, active interval |
| App | chunks | chunk_id, revision FK, source locator, content hash, text, language, embedding profile ID; unique revision/ordinal/profile |
| App | sessions, episodic_refs | owner_id, scoped reference IDs, expiry; no authority from historical data |
| App | checkpoints | LangGraph-supported persistent schema, thread_id mapped one-to-one to run_id, schema/graph compatibility tracked by application |
| App | evaluation_reports | report_id, fixture/model/prompt versions, scope, metrics, artifact locator, created_at; no fabricated metrics |

## Transaction boundaries
1. Run creation and dispatch row together. Publish outside DB transaction; reconcile eligible unpublished/unclaimed rows. Lease changes use CAS and fencing tokens.
2. Proposal and pending approval state together; approval decision + dispatch generation together. Distinct actor and scope checks occur before state transition; revalidate before external action.
3. Persist stable operation intent before remote I/O. ERP atomically deduplicates identical key/payload and checks expected inventory versions and open-request uniqueness. Lock inventory rows in deterministic order; no stock movement.
4. External result verification and terminal app state/evidence persisted together. Unknown result is not terminal; reconcile same key.
5. Document revision activation and retrieval eligibility switch atomic; failed ingestion remains non-active. Keep immutable snapshots for referenced evidence.

Migrations: additive first, test forward on clean and seeded DB, document destructive changes and backup/restore or forward fix. Never assert a downgrade is safe without testing data-loss behavior. Test critical DB constraints under concurrency using PostgreSQL.
