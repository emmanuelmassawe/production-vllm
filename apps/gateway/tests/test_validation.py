from __future__ import annotations

import json

from conftest import auth_header, chat_payload, completion_handler, completion_response


async def test_unknown_model(make_client, api_key):
    secret, _ = api_key
    client = await make_client(completion_handler())
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(model="gpt-4"),
        headers=auth_header(secret),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "model_not_allowed"


async def test_n_greater_than_one(make_client, api_key):
    secret, _ = api_key
    client = await make_client(completion_handler())
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(n=2), headers=auth_header(secret)
    )
    assert response.status_code == 400


async def test_prompt_too_long_chars(make_client, api_key):
    secret, _ = api_key
    client = await make_client(completion_handler(), max_body_bytes=100_000)
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(messages=[{"role": "user", "content": "a" * 2000}]),
        headers=auth_header(secret),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "prompt_too_long"


async def test_prompt_too_long_tokens(make_client, api_key):
    secret, _ = api_key
    client = await make_client(completion_handler(), max_prompt_tokens=1)
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(messages=[{"role": "user", "content": "Hello gateway"}]),
        headers=auth_header(secret),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "prompt_too_long"


async def test_max_tokens_too_high(make_client, api_key):
    secret, _ = api_key
    client = await make_client(completion_handler())
    response = await client.post(
        "/v1/chat/completions",
        json=chat_payload(max_tokens=1000),
        headers=auth_header(secret),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "max_tokens_exceeded"


async def test_malformed_json(make_client, api_key):
    secret, _ = api_key
    client = await make_client(completion_handler())
    response = await client.post(
        "/v1/chat/completions",
        content=b"{not json",
        headers={**auth_header(secret), "Content-Type": "application/json"},
    )
    assert response.status_code == 400


async def test_empty_body(make_client, api_key):
    secret, _ = api_key
    client = await make_client(completion_handler())
    response = await client.post(
        "/v1/chat/completions",
        content=b"",
        headers={**auth_header(secret), "Content-Type": "application/json"},
    )
    assert response.status_code == 400


async def test_body_too_large(make_client, api_key):
    secret, _ = api_key
    client = await make_client(completion_handler())
    big = chat_payload(messages=[{"role": "user", "content": "a" * 2000}])
    response = await client.post(
        "/v1/chat/completions", json=big, headers=auth_header(secret)
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


async def test_valid_request_passthrough(make_client, api_key):
    captured: list = []
    secret, _ = api_key
    client = await make_client(completion_handler(captured))
    response = await client.post(
        "/v1/chat/completions", json=chat_payload(), headers=auth_header(secret)
    )
    assert response.status_code == 200
    assert response.json() == completion_response()
    assert len(captured) == 1
    sent = json.loads(captured[0].content)
    assert sent["model"] == "qwen2.5-7b-instruct"
    assert sent["max_tokens"] == 16


async def test_text_completion(make_client, api_key):
    captured: list = []
    secret, _ = api_key
    client = await make_client(completion_handler(captured))
    response = await client.post(
        "/v1/completions",
        json={"model": "qwen2.5-7b-instruct", "prompt": "Hi", "max_tokens": 8},
        headers=auth_header(secret),
    )
    assert response.status_code == 200
    assert json.loads(captured[0].content)["prompt"] == "Hi"
