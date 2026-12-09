# Operations runbook (design; validate in M5/M6)
| Symptom | Inspect | Safe action |
|---|---|---|
| Run stuck PENDING | dispatch row, broker, worker lease | restore broker/worker; reconcile durable dispatch; never create a new operation key |
| Run stuck RUNNING | lease/fencing, checkpoint, trace | revoke stale lease via coordinator; resume eligible run, inspect prior operation |
| Waiting approval | approval state, expiry, scope | manager decides via API; expire stale proposal; never manually edit approval DB |
| RECONCILING | operation key, ERP authoritative status | query by key, compare hash; if unresolved escalate and keep uncertain, no manual duplicate send |
| Provider failures | error class, budget, provider availability | bounded retry; fail/abstain; no automatic unreviewed provider fallback |
| RAG quality regression | active revision, ACL, profile, retrieval traces | deactivate bad draft/revision per policy; rebuild profile in isolation; rerun eval |
| DB failure | readiness, backups, logs | restore coordinated snapshots, reconcile before allowing writes |
| Security incident | scoped audit, suspicious tool attempts | disable writes, revoke credentials, preserve evidence, assess scope |

Incident template: UTC start, affected runs, impact, evidence, mitigation, owner, root cause, corrective work and verification. Demo drills: worker restart during approval, lost ERP response, duplicate delivery, denied manager, stale stock. Log correlation run_id/trace_id, sanitized only. Document actual recovery time and data-loss behavior during drills, no invented RTO/RPO.

## Validated procedures (M6.3)

- **Restore drill (validated 2026-12-09):** `bash evaluations/drill_restore.sh`
  dumps both databases (pg_dump), destroys the volume (`down -v`), restores
  into a fresh cluster and verifies row counts — PASS
  (`evaluations/reports/restore-summary.json`). Run it after any migration
  rehearsal; it waits for a stable healthy PostgreSQL (the entrypoint's
  temporary init server must not receive restore traffic).
- **Lost worker / stale lease:** claims are CAS+fenced; a stale worker's
  renew/persist attempts fail closed. Reconciler republishes unpublished or
  stale-leased dispatches (`reconcile_dispatches`) — duplicate delivery is
  safe by claim CAS. Evidence: `planning/evidence-M2.3-2026-12-09.md`.
- **ERP ambiguity:** never invent success — the run stays RECONCILING until
  `ExecutorService.reconcile_operation` verifies by operation key
  (`planning/evidence-M4.2-2026-12-09.md`).
- **Checkpoint incompatibility:** a checkpoint whose graph_version differs
  from the running graph fails closed (recorded, not resumed) —
  `planning/evidence-M3.3-2026-12-09.md`.
