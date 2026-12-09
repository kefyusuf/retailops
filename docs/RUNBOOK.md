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
