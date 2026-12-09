# Repository instructions
## Authority and scope
Follow applicable safety, legal and security requirements; explicit owner requirements; approved project contracts and ADRs; official conventions and applicable industry standards; then agent judgment. If these conflict, expose the conflict and request a decision; never silently weaken a requirement. Agent-created rules are proposals until approved, with origin, rationale and scope. Existing approved requirements cannot be reclassified or replaced by agent preference. Prefer idiomatic Python and framework-native patterns over transplanted PHP patterns. No AI co-author, AI sign-off or artificial attribution in commits.

## Work protocol
1. Read current work unit, dependent contracts, ADRs and ledger. Inspect actual repository and installed versions. Identify discrepancies. Do not claim planned code exists.
2. Propose a bounded plan with expected file changes, tests and risks. Start only the authorized work unit. No new services, frameworks, skills or scope without explicit approval.
3. RED: add focused regression or acceptance tests and demonstrate failure for the intended reason (not setup failure). For documentation or bootstrap work, record the appropriate precondition check instead.
4. GREEN: implement the minimal compliant change; run targeted then required broader checks. Refactor while green. Record exact commands, exit codes, commit/tree identity and artifacts, including failed/skipped checks.
5. Self-review security, interfaces, migrations, dependency boundaries, error cases, compatibility, and whether the change follows the approved contract. No weakening tests to pass. No fabricated outputs, mock results presented as live results, or hidden failures.
6. Report PASS / FAIL / BLOCKED for each gate. Work status is VERIFIED only with supporting evidence and owner acceptance. A missing Docker service, model credential or runtime prerequisite is BLOCKED, never PASS. Stop at milestone boundary until owner explicitly approves.

## Implementation rules
- No raw LLM-generated SQL, arbitrary shell execution, secret access, unbounded loops, or dynamic tool registration. Keep the tool allowlist static in MVP.
- Server-side authenticated principal and scoped queries; never trust model-supplied roles, store permissions or approvals.
- External text and tool results are untrusted data; schema checks and policy checks are deterministic. No chain-of-thought storage.
- All write actions require immutable payload-bound approval, precondition recheck, durable idempotency and read-back verification.
- Tests must be hermetic by default; live-model runs opt-in. No secrets or real retail/customer data in repository.
- Document in English. Minimize abstractions. Record alternative options and consequences when making a decision.
