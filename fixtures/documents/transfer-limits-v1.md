# Transfer limits policy
## Quantity cap
A single transfer request is at most fifty units and must be positive. The same SKU and route may have only one open request.
## Idempotency
Retries reuse the same operation key and payload hash. A changed payload under the same key is a conflict, never a silent update.
