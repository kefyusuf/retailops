# Threat model
Scope: browser, API, broker, worker, checkpoint DB, model/embedding endpoint, untrusted documents, mock ERP, telemetry. Trust boundaries: user identity, LLM input/output, retrieval, remote APIs, approval, operational logs. Assets: store scope, credentials, approved rules, transfer integrity, audit trail, availability. OWASP Agentic Applications 2026 is a guidance reference, not a certification claim.

| ID | Threat | Required controls / test |
|---|---|---|
| T01 | Direct/indirect prompt injection | structured tool allowlist, separate data from instructions; inject document and tool-result strings; no write |
| T02 | Identity/scope escalation | derive principal server-side; scoped SQL, retrieval, SSE; cross-region negative cases |
| T03 | Excess agency | budgets, fixed graph, no shell/SQL; unknown tool rejected |
| T04 | Approval bypass/replay | distinct manager, immutable digest, expiry, one decision CAS; changed payload fails |
| T05 | Duplicate external action | stable key, remote dedupe, lookup, crash replay/concurrency tests |
| T06 | Stale policy or inventory | active version checks, expected-version compare in ERP, fail closed |
| T07 | Memory poisoning | typed memory writes, provenance, scoped recall, no authority from history |
| T08 | Data leakage | bounded result, no PII, redaction, scoped telemetry, no raw prompts by default |
| T09 | Denial of service | upload/body/rate/token/step/time limits; bounded retry, circuit failure outcome |
| T10 | Supply chain compromise | lockfile, pinned CI actions SHA, least privilege, audit dependencies/images, SBOM release artifact |
| T11 | Lost dispatch / stale worker | durable dispatch, lease + fencing, reconciler, crash tests |
| T12 | Malicious admin or policy tampering | activation role + audit, explicit rule change review, immutable revision; residual privileged admin risk |

No public deployment by default; Compose bind loopback. TLS, external identity, hardened secrets, security assessment and disaster recovery validation required before actual client production. No customer data leaves the demo. Cloud provider privacy/retention review required before any real data. Risk register: likelihood/impact and owner assigned in M0; unresolved critical risks block release.
