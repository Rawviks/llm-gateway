import asyncio
import uuid
from typing import Optional
from .schemas import JobStatus

_store: dict[str, JobStatus] = {}
_lock = asyncio.Lock()


def create() -> str:
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    _store[job_id] = JobStatus(
        job_id=job_id,
        status="queued",
        poll_url=f"/llm/query/{job_id}",
    )
    return job_id


def get(job_id: str) -> Optional[JobStatus]:
    return _store.get(job_id)


def set_running(job_id: str) -> None:
    if job_id in _store:
        _store[job_id] = _store[job_id].model_copy(update={"status": "running"})


def set_result(job_id: str, result: dict) -> None:
    if job_id in _store:
        _store[job_id] = _store[job_id].model_copy(
            update={"status": "completed", "result": result}
        )


def set_error(job_id: str, message: str) -> None:
    if job_id in _store:
        _store[job_id] = _store[job_id].model_copy(
            update={"status": "failed", "error": message}
        )
