import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from . import client, jobs
from .schemas import (
    ErrorDetail,
    ErrorEnvelope,
    JobStatus,
    QueryRequest,
)

app = FastAPI(
    title="LLM Gateway",
    description="Unified LLM Gateway endpoint — FastAPI wrapper over LiteLLM Proxy",
    version="1.0.0",
)


def _build_payload(req: QueryRequest, client_id: str, service_name: str, trace_id: str, environment: str) -> dict:
    # Attribution fields — nested under spend_logs_metadata so LiteLLM
    # persists them into LiteLLM_SpendLogs.metadata->spend_logs_metadata
    attribution = {
        "client_id": client_id,
        "service_name": service_name,
        "trace_id": trace_id,
        "environment": environment,
        **{k: v for k, v in req.metadata.items() if k not in ("client_id", "service_name", "trace_id", "environment")},
    }
    metadata = {
        "spend_logs_metadata": attribution,  # stored in SpendLogs by LiteLLM
        **attribution,                        # also at top-level for trace_id routing
        "tags": [service_name, environment], # filterable in LiteLLM UI tag search
    }
    payload: dict = {
        "model": req.model,
        "messages": [m.model_dump() for m in req.messages],
        "stream": req.stream,
        "user": client_id,       # → "End User" filter in LiteLLM UI
        "metadata": metadata,
    }
    if req.temperature is not None:
        payload["temperature"] = req.temperature
    if req.max_tokens is not None:
        payload["max_tokens"] = req.max_tokens
    return payload


def _error(status: int, type_: str, message: str, trace_id: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorEnvelope(
            error=ErrorDetail(type=type_, message=message, trace_id=trace_id)
        ).model_dump(),
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/llm/query")
async def query(
    req: QueryRequest,
    bg: BackgroundTasks,
    authorization: str = Header(..., alias="Authorization"),
    x_client_id: str = Header(..., alias="X-Client-ID"),
    x_service_name: str = Header(..., alias="X-Service-Name"),
    x_trace_id: str = Header(..., alias="X-Trace-ID"),
    x_environment: str = Header(..., alias="X-Environment"),
):
    payload = _build_payload(req, x_client_id, x_service_name, x_trace_id, x_environment)

    if req.mode == "sync" and req.stream:
        return StreamingResponse(
            client.stream(payload, authorization),
            media_type="text/event-stream",
        )

    if req.mode == "sync":
        try:
            result = await client.complete(payload, authorization)
            result["trace_id"] = x_trace_id
            return result
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401:
                return _error(401, "auth_error", "Invalid or missing virtual key", x_trace_id)
            return _error(status, "upstream_error", exc.response.text, x_trace_id)
        except Exception as exc:
            return _error(500, "internal_error", str(exc), x_trace_id)

    # async mode
    job_id = jobs.create()
    bg.add_task(_run_job, job_id, payload, authorization)
    return {
        "job_id": job_id,
        "status": "queued",
        "poll_url": f"/llm/query/{job_id}",
    }


@app.get("/llm/query/{job_id}", response_model=JobStatus)
async def poll(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    return job


async def _run_job(job_id: str, payload: dict, authorization: str) -> None:
    jobs.set_running(job_id)
    try:
        result = await client.complete(payload, authorization)
        jobs.set_result(job_id, result)
    except Exception as exc:
        jobs.set_error(job_id, str(exc))


@app.exception_handler(Exception)
async def generic_handler(request: Request, exc: Exception):
    return _error(500, "internal_error", str(exc))
