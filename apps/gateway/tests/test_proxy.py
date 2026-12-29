from __future__ import annotations

import httpx
from conftest import auth_header, chat_payload, completion_response


async def test_non_stream_passthrough(make_client, api_key):
    secret, _ = api_key
    client = await make_client(lambda request: httpx.Response(200, json=completion_response()))
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert response.status_code == 200
    assert response.json() == completion_response()
    assert response.headers["X-Request-ID"]


async def test_upstream_500_maps_to_502(make_client, api_key):
    secret, _ = api_key

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "boom"}})

    client = await make_client(handler)
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "upstream_error"


async def test_upstream_400_maps_to_400(make_client, api_key):
    secret, _ = api_key

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "bad prompt"}})

    client = await make_client(handler)
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert response.status_code == 400


async def test_upstream_unreachable_maps_to_503(make_client, api_key):
    secret, _ = api_key

    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = await make_client(handler)
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "upstream_unavailable"


async def test_upstream_timeout_maps_to_504(make_client, api_key):
    secret, _ = api_key

    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("read timed out", request=request)

    client = await make_client(handler)
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "upstream_timeout"


async def test_stream_passthrough(make_client, api_key):
    secret, _ = api_key
    sse = b'data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n'

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=sse, headers={"content-type": "text/event-stream"}
        )

    client = await make_client(handler)
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(stream=True),
        headers=auth_header(secret),
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert b"data: [DONE]" in response.content
    assert response.headers["X-Request-ID"]


async def test_stream_upstream_unreachable_returns_503(make_client, api_key):
    secret, _ = api_key

    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = await make_client(handler)
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(stream=True),
        headers=auth_header(secret),
    )
    assert response.status_code == 503
