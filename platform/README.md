# Backend

FastAPI service with PostgreSQL and Keycloak, run with Docker Compose; documents are stored in Cloudflare R2.

## Layout

| Path | Contents |
| --- | --- |
| `services/backend/src/platform_backend/api` | HTTP routes |
| `…/security` | Token validation, staff identity, business membership |
| `…/domain`, `…/application`, `…/repositories` | Domain model, services and data access |
| `…/tools` | The ten business tools and the executor that validates and runs them |
| `…/agents` | Sales, Support and Analytics runtime, prompts, LLM providers (Claude, Gemini, Ollama) |
| `…/brain`, `…/knowledge`, `…/rag` | Business Brain context assembly and document retrieval |
| `…/channels` | WhatsApp webhook and staff inbox |
| `…/demo` | Demo shop seed data |
| `infra/compose` | `compose.yaml` (core stack), `compose.p5i.yaml` (Keycloak sign-in for the frontend), `compose.demo.yaml` (WhatsApp demo) |
| `infra/migrations` | Alembic migrations |
| `implementation_handoff/…/physical_schema.sql` | Approved database schema, applied by the first migration (hash-pinned) |
| `tests` | Unit, integration, security and contract tests |

## Run

```bash
cp .env.example .env          # replace every CHANGE_ME_* value
docker compose -f infra/compose/compose.yaml --env-file .env up -d --wait
curl http://127.0.0.1:8000/health/ready
```

The stack starts PostgreSQL, Redis, Keycloak, runs migrations and starts the API on port 8000. For the WhatsApp demo, see [docs/WHATSAPP_DEMO.md](../docs/WHATSAPP_DEMO.md).

## Local Python environment

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]" -c requirements.lock
```

## Test

```bash
docker compose -f infra/compose/compose.yaml --env-file .env --profile test run --rm db-tests \
  pytest -q tests/unit tests/integration tests/security tests/contract

ruff check . && mypy
```

Tests that call a real LLM are opt-in through the `llm-test` Compose profile and need a provider key.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DEV_LLM_PROVIDER` | `claude` or `gemini` |
| `DEV_LLM_MODEL` | Model name, e.g. `claude-opus-5-5` or `gemini-3.8-flash` |
| `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` | Provider key, read from the environment only |
| `OIDC_*`, `KEYCLOAK_PUBLIC_ORIGIN`, `HTTP_CORS_ORIGINS` | Frontend sign-in |
| `WHATSAPP_*` | WhatsApp demo channel |

All variables are listed in [`.env.example`](.env.example).

## API

- `GET /health/live`, `GET /health/ready`
- `GET /me` (with the person's own `display_name`, null until set), `/products`, `/products/{id}`, `/inventory`, `/customers/{id}`, `/orders/{id}`, `/analytics/sales`, `/conversations`, `/conversations/{id}` — require a staff token
- `PATCH /me` — change your own profile name (`{"display_name": "Дана"}`, 1–80 characters); nobody can change another person's
- `GET /catalog` — products with price and stock together (`q`, `stock=low|out`, `product_id`, `limit`, `offset`), with counts of each group
- `GET /attention` — how many conversations and orders wait for a person
- `POST /orders/{id}/confirm`, `POST /orders/{id}/cancel` — settle an order; the body carries the version on screen (`{"version": 1}`), and a stale version, a shortage or an already settled order gives 409 with a `code`
- `POST /customers/{id}/conversation` — open the customer's conversation (sends nothing)
- `POST /assistant/ask` — the owner's AI chat, owner only: `{"question", "path", "locale": "en|ru|kk", "thread_id"?}`. `path` is the open screen's address with its filters; the server works out the screen from a fixed list and reads every figure itself. Returns `answer`, `thread_id`, `screen`, `links`, `tools`, `data_through`, `latency_ms`; 503 when the AI service does not answer
- `POST /webhooks/whatsapp` — WhatsApp Cloud API webhook (signature-checked)
- `/integrations/1c/…` — 1C import (CommerceML upload, OData sync), sync runs, connection settings and order export; owner only. See [docs/integrations/1C.md](../docs/integrations/1C.md)

## Safety rules

- Never commit `.env`, `.venv` or provider keys.
- Use isolated Compose project names; don't reuse or delete unrelated volumes.
- Keep exactly ten trusted business tools. An `OUTCOME_UNKNOWN` write is reconciled, never blindly retried. `update_order` stays blocked by policy.
