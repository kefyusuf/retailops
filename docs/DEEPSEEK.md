# DeepSeek (hosted, opt-in)

DeepSeek can choose the route of a request in place of the default fake
provider. Stock, sales and transfer numbers still come from deterministic
tools.

**Data:** the full text of every request is sent to DeepSeek's servers. Tool
results, policy documents and user names are not. Use synthetic data only.

**Cost:** metered. On 2026-12-22 the listed peak price of `deepseek-flash` was
$0.30 per million input tokens (cache miss) and $1.20 per million output
tokens. A run makes one call, or two when the first answer is invalid. Check
the [current prices](https://api-docs.deepseek.com/quick_start/pricing).

## Setup (Compose)

Add to `.env` in the repository root. The file is git-ignored.

```dotenv
RETAILOPS_LLM_PROVIDER=deepseek
RETAILOPS_DEEPSEEK_API_KEY=<your key>
```

Then run `docker compose up -d`. Only the worker receives the key. To go back,
remove both lines and run the command again.

| Variable | Default | Meaning |
|---|---|---|
| `RETAILOPS_DEEPSEEK_API_KEY` | none | required |
| `RETAILOPS_DEEPSEEK_MODEL` | `deepseek-flash` | or `deepseek-v4-pro` |
| `RETAILOPS_DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | not passed through by `compose.yaml` |
| `RETAILOPS_EMBEDDING_PROVIDER` | `fake` in Compose, otherwise required | `fake`, `ollama` or `openai`; DeepSeek lists no embeddings endpoint |

After changing the embedding provider, seed the policy documents again:
retrieval only sees documents that were embedded with the same model.
`compose.yaml` passes settings for `fake` and `ollama` embeddings only.

## Behavior

- DeepSeek documents only the `text` and `json_object` formats, so the schema
  is sent in the prompt and the answer is validated locally. An empty or
  invalid answer gets one repair attempt.
- Thinking mode is switched off: it is billed as output and planning is a short
  classification.
- A rejected key, an empty balance or an outage fails the run. There is no
  silent fallback to the fake provider.

## Live smoke test

Three planner calls with synthetic text; it prints the token usage and is
skipped without a key.

```bash
uv run --env-file .env pytest -m live tests/live/test_deepseek_live.py -q -s
```
