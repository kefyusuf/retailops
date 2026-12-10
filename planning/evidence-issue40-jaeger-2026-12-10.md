# Evidence — Issue #40 Jaeger demo on clean Compose setup (2026-12-10)

Issue: https://github.com/kefyusuf/retailops/issues/40
Branch: `fix/jaeger-demo-docs`.

## Precondition (RED)

`tests/unit/test_release_artifacts.py::test_jaeger_demo_documents_collector_endpoint_and_verification`
failed before the fix: RELEASE/README quickstart started the telemetry
profile without `OTEL_EXPORTER_OTLP_ENDPOINT`, leaving the API/worker
exporter endpoint empty (`compose.yaml` default `${OTEL_EXPORTER_OTLP_ENDPOINT:-}`).

## Commands run (clean local stack, exit 0 unless noted)

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 docker compose --profile telemetry up -d --build
docker compose exec -T api sh -c 'echo $RETAILOPS_OTEL_EXPORTER_ENDPOINT'      # http://otel-collector:4318
docker compose exec -T worker sh -c 'echo $RETAILOPS_OTEL_EXPORTER_ENDPOINT'   # http://otel-collector:4318
docker compose exec -T api alembic upgrade head                                # 0001..0008 applied
docker compose exec -T -e RETAILOPS_SEED_PASSWORD=change-me-local-seed-password api python -m retailops.infrastructure.seed  # seeded 7 users
docker compose exec -T -e RETAILOPS_SEED_PASSWORD=change-me-local-seed-password api python -m retailops.rag.seed             # ingested=17 failed=0
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/token -H 'Content-Type: application/json' \
  -d '{"user_id":"analyst-ist","password":"change-me-local-seed-password"}' | jq -r .access_token)
curl -s -X POST http://127.0.0.1:8000/runs -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"request_text":"Inventory risk for SKU-1042 at IST-001","client_idempotency_key":"jaeger-verify-20261210-1"}'
# -> 202 run_1288bb55d396483bb336de76a1b4573e PENDING; polled GET /runs/{id} -> COMPLETED (worker executed)
sleep 8
curl -s "http://127.0.0.1:16686/api/traces?service=retailops-ai&limit=30"
```

Note: two documented-path corrections were needed live — API routes are
root-mounted (`/auth/token`, `/runs`; `/api/v1` is the web-proxy prefix),
and the idempotency key is the body field `client_idempotency_key`
(min 8 chars), not a header. Both are recorded in RELEASE.md.

## Trace evidence (Jaeger API, service retailops-ai)

TraceID `601b714e154a48879a8d78bc0937f933` contains, in ONE trace:

| Process (service.instance.id) | Spans |
|---|---|
| API `cb2da6a6-dd0d-40bc-aabb-c5dd8345db61` | `POST /runs http receive`, `POST /runs http send` ×3, `POST /runs` |
| Worker `ea02b56c-02f5-49a3-963c-97d5e7363b11` | `retailops.run.execute`, `gen_ai.chat` (model fake-model-1), `tool.get_store_inventory`, `tool.get_sales_metrics` |

API→worker correlation across the Redis dispatch is therefore verified end
to end (queue context propagation), not just "Jaeger UI loads".

## Docs changed

- `docs/RELEASE.md`: exact bash/PowerShell opt-in commands, endpoint
  confirmation for BOTH api and worker, seeded-request verification via
  Jaeger API (`/api/traces?service=retailops-ai`), instance-id guidance,
  and a "Jaeger opens but shows no spans" troubleshooting list.
- `README.md`: traces line now carries the endpoint command.
- `.env.example`: documented `OTEL_EXPORTER_OTLP_ENDPOINT` (commented).

Telemetry remains optional (unset = no exporter) and loopback-only
(host ports bound to 127.0.0.1 in compose.yaml).

## Gates

```bash
uv run pytest tests/unit/test_release_artifacts.py -q   # pass (post-fix)
uv run pytest tests/unit -q                             # 127 passed
uv run ruff check .                                     # clean
```
