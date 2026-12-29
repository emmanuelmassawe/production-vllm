from __future__ import annotations

from conftest import auth_header, chat_payload, completion_handler, models_handler


async def test_error_does_not_echo_key(make_client):
    client = await make_client(models_handler)
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(),
        headers={"Authorization": "Bearer vllm_live_supersecretvalue"},
    )
    assert response.status_code == 401
    assert "supersecretvalue" not in response.text


async def test_key_not_logged(make_client, api_key, capfd):
    secret, _ = api_key
    client = await make_client(completion_handler())
    await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    captured = capfd.readouterr()
    assert secret not in captured.out
    assert secret not in captured.err
