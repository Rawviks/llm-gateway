#!/usr/bin/env bash
# LLM Gateway demo script — run all 5 scenarios from the spec (§9)
# Prerequisites: DEMO_KEY env var set, wrapper running on :8080, LiteLLM on :4000
set -euo pipefail

BASE="http://localhost:8080"
KEY="${DEMO_KEY:-}"

if [[ -z "$KEY" ]]; then
  echo "ERROR: Set DEMO_KEY to your LiteLLM virtual key first."
  echo "  export DEMO_KEY=sk-XXXXXXXXXXXX"
  exit 1
fi

COMMON_HEADERS=(
  -H "Authorization: Bearer $KEY"
  -H "Content-Type: application/json"
)

echo "========================================"
echo "9.1  SYNC, NON-STREAMING (happy path)"
echo "========================================"
curl -s "$BASE/llm/query" \
  "${COMMON_HEADERS[@]}" \
  -H "X-Client-ID: soc-triage-agent" \
  -H "X-Service-Name: incident-triage" \
  -H "X-Trace-ID: trace-001" \
  -H "X-Environment: dev" \
  -d '{
    "model": "claude-sonnet-router",
    "mode": "sync",
    "stream": false,
    "messages": [
      {"role":"system","content":"You are a SOC triage assistant. Be terse."},
      {"role":"user","content":"Severity of: failed login spike from 1 IP, 200 attempts in 60s?"}
    ]
  }' | jq .

echo ""
echo "========================================"
echo "9.2  SYNC, STREAMING (SSE chunks)"
echo "========================================"
curl -N "$BASE/llm/query" \
  "${COMMON_HEADERS[@]}" \
  -H "X-Client-ID: soc-triage-agent" \
  -H "X-Service-Name: incident-triage" \
  -H "X-Trace-ID: trace-002" \
  -H "X-Environment: dev" \
  -d '{"model":"claude-sonnet-router","mode":"sync","stream":true,
       "messages":[{"role":"user","content":"Stream a 3-line haiku about firewalls."}]}'

echo ""
echo "========================================"
echo "9.3  ASYNC (job submit + poll)"
echo "========================================"
JOB=$(curl -s "$BASE/llm/query" \
  "${COMMON_HEADERS[@]}" \
  -H "X-Client-ID: detection-eng" \
  -H "X-Service-Name: detection-engineering" \
  -H "X-Trace-ID: trace-003" \
  -H "X-Environment: dev" \
  -d '{"model":"claude-sonnet-router","mode":"async","stream":false,
       "messages":[{"role":"user","content":"Draft a Sigma rule for SSH brute force."}]}' \
  | jq -r .job_id)

echo "  job_id: $JOB"
echo "  polling..."
sleep 2
curl -s "$BASE/llm/query/$JOB" | jq .

echo ""
echo "========================================"
echo "9.4  SCHEMA VALIDATION FAILURE (stream+async → 422)"
echo "========================================"
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/llm/query" \
  "${COMMON_HEADERS[@]}" \
  -H "X-Client-ID: x" \
  -H "X-Service-Name: x" \
  -H "X-Trace-ID: x" \
  -H "X-Environment: dev" \
  -d '{"model":"claude-sonnet-router","mode":"async","stream":true,
       "messages":[{"role":"user","content":"x"}]}')
echo "  HTTP status: $HTTP_CODE  (expected 422)"

echo ""
echo "========================================"
echo "9.5  COST ATTRIBUTION — check LiteLLM UI"
echo "========================================"
echo "  Open: http://localhost:4000/ui"
echo "  Usage tab → filter by metadata.client_id = soc-triage-agent"
echo "  Logs tab → trace_id links each call"
echo "  SQL: SELECT * FROM \"LiteLLM_SpendLogs\" ORDER BY \"startTime\" DESC LIMIT 20;"

echo ""
echo "Done."
