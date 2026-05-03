# LLM Gateway

A unified LLM gateway endpoint (`POST /llm/query`) — a thin FastAPI wrapper over [LiteLLM Proxy](https://docs.litellm.ai/docs/proxy/quick_start) with sync, async, and streaming modes, Pydantic schema validation, cost attribution, and audit logs backed by Postgres.

## Architecture

```
Client → POST /llm/query → FastAPI Wrapper (:8080) → LiteLLM Proxy (:4000) → Anthropic API
                                                              ↓
                                                          Postgres (SpendLogs, VirtualKeys)
                                                              ↓
                                                      LiteLLM Admin UI (:4000/ui)
```

## Quick Start

### 1. Prerequisites

- Python 3.11+
- Docker Desktop (must be running before Step 4)
- An Anthropic API key from [console.anthropic.com](https://console.anthropic.com)

### 2. Clone and set up the environment

```bash
git clone <this-repo> llm-gateway
cd llm-gateway

python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

> If you get a dependency conflict, run:
> `pip install --upgrade pip && pip install -r requirements.txt`

Then install and generate the Prisma client (needed by LiteLLM for Postgres):
```bash
pip install prisma
prisma generate --schema .venv/lib/python3.*/site-packages/litellm/proxy/schema.prisma
```

### 3. Configure secrets

```bash
cp litellm/.env.example litellm/.env
# Edit litellm/.env — fill in your ANTHROPIC_API_KEY
```

`litellm/.env`:
```
ANTHROPIC_API_KEY=sk-ant-...your-key...
LITELLM_MASTER_KEY=sk-master-local-dev
DATABASE_URL=postgresql://litellm:litellm@localhost:5432/litellm
```

```bash
cp wrapper/.env.example wrapper/.env
# wrapper/.env contains: LITELLM_BASE_URL=http://localhost:4000
```

### 4. Start Docker Desktop

Open Docker Desktop (must be running before Postgres can start):
```bash
open -a Docker          # Mac
# Windows: launch Docker Desktop from Start Menu
```

Wait until the Docker whale icon in your menu bar stops animating (~20 seconds).

### 5. Start Postgres

```bash
# Terminal A — keep this running
docker compose up -d
docker compose ps       # wait until STATUS shows "healthy"
```

If status shows `starting`, wait 15 seconds and run `docker compose ps` again.

### 6. Start LiteLLM Proxy

```bash
# Terminal B — keep this running
cd ~/agent-builder/llm-gateway
source .venv/bin/activate
export $(cat litellm/.env | xargs)
litellm --config litellm/config.yaml --port 4000
```

Wait for: `Uvicorn running on http://0.0.0.0:4000`

Verify in a new sub-shell:
```bash
curl http://localhost:4000/health/liveliness
# -> {"status":"healthy"}
```

Open Admin UI in browser: `http://localhost:4000/ui` (login: `sk-master-local-dev`)

### 7. Issue a virtual key

```bash
# Run this once — save the key it returns
curl -s -X POST http://localhost:4000/key/generate \
  -H "Authorization: Bearer sk-master-local-dev" \
  -H "Content-Type: application/json" \
  -d '{
    "models": ["claude-sonnet-router", "claude-haiku-router"],
    "max_budget": 5.0,
    "rpm_limit": 60,
    "metadata": {"team": "ai-platform-demo"}
  }' | python3 -m json.tool

# Copy the "key" field from the output, then:
export DEMO_KEY="sk-XXXXXXXXXXXX"
```

### 8. Start the FastAPI wrapper

```bash
# Terminal C — keep this running
cd ~/agent-builder/llm-gateway
source .venv/bin/activate
export LITELLM_BASE_URL=http://localhost:4000
uvicorn wrapper.main:app --reload --port 8080
```

Wait for: `Application startup complete`

Swagger UI available at: `http://localhost:8080/docs`

### 8. Run the demo

```bash
chmod +x demo.sh
./demo.sh
```

Or use the REST Client file in VS Code: open `demo.http`, set `DEMO_KEY`, and click "Send Request".

## Running Tests

```bash
pytest tests/ -v
```

No live services needed — schema validation tests run fully in-process.

## Endpoint Reference

### `POST /llm/query`

**Required headers:**

| Header | Example |
|---|---|
| `Authorization` | `Bearer sk-XXXX` |
| `X-Client-ID` | `soc-triage-agent` |
| `X-Service-Name` | `incident-triage` |
| `X-Trace-ID` | `trace-001` |
| `X-Environment` | `dev` |

**Body:**

```json
{
  "model": "claude-sonnet-router",
  "messages": [
    {"role": "system", "content": "You are a SOC triage assistant."},
    {"role": "user",   "content": "Analyze this alert..."}
  ],
  "mode": "sync",
  "stream": false,
  "temperature": 0.2,
  "max_tokens": 1024,
  "metadata": {"use_case": "incident_triage"}
}
```

**Modes:**

| mode | stream | Behavior |
|---|---|---|
| `sync` | `false` | Returns full JSON response |
| `sync` | `true` | Returns SSE stream (`text/event-stream`) |
| `async` | `false` | Returns `{job_id, status, poll_url}` — poll via GET |

### `GET /llm/query/{job_id}`

Poll an async job. Status: `queued → running → completed | failed`.

### `GET /health`

Returns `{"status": "ok"}`.

## Cost Attribution

Every call includes these metadata fields in LiteLLM SpendLogs:

| HTTP Header | LiteLLM metadata key |
|---|---|
| `X-Client-ID` | `client_id` |
| `X-Service-Name` | `service_name` |
| `X-Trace-ID` | `trace_id` |
| `X-Environment` | `environment` |

View in Admin UI: `http://localhost:4000/ui` → Usage tab.

Query directly:
```sql
SELECT * FROM "LiteLLM_SpendLogs" ORDER BY "startTime" DESC LIMIT 20;
```

## Project Layout

```
llm-gateway/
├── docker-compose.yml       # Postgres 16
├── litellm/
│   ├── config.yaml          # Model aliases, provider routing, DB connection
│   └── .env.example         # Copy to .env and fill secrets
├── wrapper/
│   ├── main.py              # FastAPI app + routes
│   ├── schemas.py           # Pydantic models
│   ├── client.py            # httpx client to LiteLLM
│   ├── jobs.py              # In-memory async job store
│   ├── config.py            # Env var loading
│   └── .env.example         # Copy to .env
├── tests/
│   └── test_smoke.py        # Schema validation + mock tests
├── demo.sh                  # 5-scenario demo script
├── demo.http                # VS Code REST Client file
├── requirements.txt
└── .vscode/
    └── launch.json          # Debug configs for wrapper + LiteLLM
```

## Models

| Alias | Actual model |
|---|---|
| `claude-sonnet-router` | `anthropic/claude-sonnet-4-20250514` |
| `claude-haiku-router` | `anthropic/claude-haiku-4-5` |

Add more aliases in `litellm/config.yaml` without changing the wrapper.

## Notes

- The in-memory job store resets when the wrapper restarts — fine for demo, use Redis/Celery for prod.
- The `langfuse` success callback in `config.yaml` is commented out — enable it if you have a Langfuse instance.
- To add AWS Bedrock models, add entries to `litellm/config.yaml` with `model: bedrock/anthropic.claude-...` — the wrapper needs no changes.
