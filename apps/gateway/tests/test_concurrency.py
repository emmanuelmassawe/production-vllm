from __future__ import annotations

import asyncio

import httpx
from conftest import auth_header, chat_payload, completion_response


async def test_saturated_returns_429(make_client, api_key):
    secret, _ = api_key

    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.2)
        return httpx.Response(200, json=completion_response())

    client = await make_client(handler, max_concurrent_requests=1)
    results = await asyncio.gather(
        client.post("/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)),
        client.post("/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)),
    )
    assert sorted(item.status_code for item in results) == [200, 429]
