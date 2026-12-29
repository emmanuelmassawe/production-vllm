from __future__ import annotations

from conftest import auth_header, chat_payload, models_handler


async def test_missing_key(make_client):
    client = await make_client(models_handler)
    response = await client.post("/v1/chat/completions", json=chat_payload())
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_malformed_scheme(make_client):
    client = await make_client(models_handler)
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(),
        headers={"Authorization": "Token abc"},
    )
    assert response.status_code == 401


async def test_invalid_key(make_client):
    client = await make_client(models_handler)
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(),
        headers={"Authorization": "Bearer vllm_live_000000000000000000000000000000"},
    )
    assert response.status_code == 401


async def test_valid_key(make_client, api_key):
    secret, _ = api_key
    client = await make_client(models_handler)
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert response.status_code == 200


async def test_revoked_key(make_client, api_key, store):
    secret, record = api_key
    record.enabled = False
    store.save()
    client = await make_client(models_handler)
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert response.status_code == 401


async def test_auth_disabled(make_client):
    client = await make_client(models_handler, auth_required=False)
    response = await client.post("/v1/chat/completions", json=chat_payload())
    assert response.status_code == 200
