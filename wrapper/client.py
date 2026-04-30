from typing import AsyncGenerator
import httpx
from . import config


async def complete(payload: dict, authorization: str) -> dict:
    async with httpx.AsyncClient(timeout=120.0) as http:
        resp = await http.post(
            f"{config.LITELLM_BASE_URL}/chat/completions",
            json=payload,
            headers={"Authorization": authorization, "Content-Type": "application/json"},
        )
        resp.raise_for_status()
        return resp.json()


async def stream(payload: dict, authorization: str) -> AsyncGenerator[bytes, None]:
    async with httpx.AsyncClient(timeout=120.0) as http:
        async with http.stream(
            "POST",
            f"{config.LITELLM_BASE_URL}/chat/completions",
            json={**payload, "stream": True},
            headers={"Authorization": authorization, "Content-Type": "application/json"},
        ) as resp:
            resp.raise_for_status()
            async for chunk in resp.aiter_bytes():
                yield chunk
