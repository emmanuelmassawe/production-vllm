from __future__ import annotations

import httpx


async def test_health(make_client):
    client = await make_client(lambda request: httpx.Response(200, json={"status": "ok"}))
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_metrics(make_client):
    client = await make_client(lambda request: httpx.Response(200, json={"status": "ok"}))
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert "gateway_active_requests" in response.text


async def test_ready_when_upstream_ok(make_client):
    client = await make_client(lambda request: httpx.Response(200, json={"status": "ok"}))
    response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"


async def test_ready_when_upstream_down(make_client):
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = await make_client(handler)
    response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
