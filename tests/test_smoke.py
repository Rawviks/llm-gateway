"""Smoke tests — no live services required (schema validation runs in-process)."""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from wrapper.main import app

client = TestClient(app)

HEADERS = {
    "Authorization": "Bearer sk-test-key",
    "X-Client-ID": "test-client",
    "X-Service-Name": "test-service",
    "X-Trace-ID": "trace-test-001",
    "X-Environment": "dev",
}


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_schema_rejects_stream_with_async():
    """stream=true is invalid when mode=async — must return 422."""
    resp = client.post(
        "/llm/query",
        headers=HEADERS,
        json={
            "model": "claude-sonnet-router",
            "mode": "async",
            "stream": True,
            "messages": [{"role": "user", "content": "hello"}],
        },
    )
    assert resp.status_code == 422


def test_schema_rejects_empty_messages():
    resp = client.post(
        "/llm/query",
        headers=HEADERS,
        json={
            "model": "claude-sonnet-router",
            "messages": [],
        },
    )
    assert resp.status_code == 422


def test_schema_rejects_temperature_out_of_range():
    resp = client.post(
        "/llm/query",
        headers=HEADERS,
        json={
            "model": "claude-sonnet-router",
            "messages": [{"role": "user", "content": "hi"}],
            "temperature": 3.5,
        },
    )
    assert resp.status_code == 422


def test_schema_rejects_empty_content():
    resp = client.post(
        "/llm/query",
        headers=HEADERS,
        json={
            "model": "claude-sonnet-router",
            "messages": [{"role": "user", "content": ""}],
        },
    )
    assert resp.status_code == 422


def test_missing_required_headers():
    """Missing X-Client-ID should yield 422."""
    headers = {k: v for k, v in HEADERS.items() if k != "X-Client-ID"}
    resp = client.post(
        "/llm/query",
        headers=headers,
        json={
            "model": "claude-sonnet-router",
            "messages": [{"role": "user", "content": "hi"}],
        },
    )
    assert resp.status_code == 422


@patch("wrapper.client.complete", new_callable=AsyncMock)
def test_sync_non_stream_happy_path(mock_complete):
    mock_complete.return_value = {
        "id": "chatcmpl-test",
        "model": "claude-sonnet-router",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    resp = client.post(
        "/llm/query",
        headers=HEADERS,
        json={
            "model": "claude-sonnet-router",
            "mode": "sync",
            "stream": False,
            "messages": [{"role": "user", "content": "ping"}],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["trace_id"] == "trace-test-001"
    assert data["choices"][0]["message"]["content"] == "ok"


@patch("wrapper.client.complete", new_callable=AsyncMock)
def test_async_mode_returns_job_id(mock_complete):
    mock_complete.return_value = {
        "id": "chatcmpl-test",
        "model": "claude-sonnet-router",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "done"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    resp = client.post(
        "/llm/query",
        headers=HEADERS,
        json={
            "model": "claude-sonnet-router",
            "mode": "async",
            "stream": False,
            "messages": [{"role": "user", "content": "async task"}],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "job_id" in data
    assert data["status"] == "queued"
    assert data["poll_url"].startswith("/llm/query/")


@patch("wrapper.client.complete", new_callable=AsyncMock)
def test_job_poll_returns_status(mock_complete):
    mock_complete.return_value = {
        "id": "chatcmpl-test",
        "model": "claude-sonnet-router",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "done"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }
    post = client.post(
        "/llm/query",
        headers=HEADERS,
        json={
            "model": "claude-sonnet-router",
            "mode": "async",
            "stream": False,
            "messages": [{"role": "user", "content": "async task"}],
        },
    )
    job_id = post.json()["job_id"]
    poll = client.get(f"/llm/query/{job_id}")
    assert poll.status_code == 200
    assert poll.json()["job_id"] == job_id


def test_poll_unknown_job_returns_404():
    resp = client.get("/llm/query/job_doesnotexist")
    assert resp.status_code == 404
