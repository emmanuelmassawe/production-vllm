from __future__ import annotations

from conftest import auth_header, chat_payload, completion_handler


async def test_rpm_limit(make_client, api_key):
    secret, _ = api_key
    client = await make_client(
        completion_handler(), rate_limit_rpm=2, rate_limit_tpm=1_000_000
    )
    codes = []
    for _ in range(3):
        response = await client.post(
            "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
        )
        codes.append(response.status_code)
    assert codes == [200, 200, 429]
    assert "Retry-After" in response.headers


async def test_per_key_override(make_client, api_key, store):
    secret, record = api_key
    record.rpm = 1
    store.save()
    client = await make_client(completion_handler(), rate_limit_rpm=100)
    first = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    second = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert first.status_code == 200
    assert second.status_code == 429


async def test_rate_limit_disabled(make_client, api_key):
    secret, _ = api_key
    client = await make_client(
        completion_handler(), rate_limit_enabled=False, rate_limit_rpm=1
    )
    for _ in range(3):
        response = await client.post(
            "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
        )
        assert response.status_code == 200
