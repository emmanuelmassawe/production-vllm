"""Shared fixtures: settings, key store, and a mock vLLM upstream."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from gateway.auth import KeyRecord, KeyStore, generate_key
from gateway.config import Settings, set_settings
from gateway.main import create_app

Handler = Callable[[httpx.Request], httpx.Response | Awaitable[httpx.Response]]


@pytest.fixture
def settings(tmp_path):
    cfg = Settings(
        env="development",
        auth_required=True,
        api_key_store=tmp_path / "keys.json",
        vllm_base_url="http://vllm:8000",
        max_body_bytes=1024,
        max_prompt_chars=1000,
        max_prompt_tokens=250,
        max_output_tokens=64,
        max_concurrent_requests=2,
        rate_limit_rpm=10,
        rate_limit_tpm=100_000,
        allowed_models="qwen2.5-7b-instruct",
        cors_origins="",
        metrics_enabled=True,
    )
    set_settings(cfg)
    return cfg


@pytest.fixture
def api_key() -> tuple[str, KeyRecord]:
    return generate_key(name="test-key")


@pytest.fixture
def store(settings, api_key) -> KeyStore:
    _, record = api_key
    key_store = KeyStore(settings.api_key_store)
    key_store.add(record)
    key_store.save()
    return key_store


@pytest.fixture
async def make_client(settings, store):
    """Factory: build the app with a mock upstream and return an ASGI client.

    Pass ``**overrides`` to tweak settings for a single test.
    """

    async def _make(handler: Handler, **overrides) -> httpx.AsyncClient:
        cfg = settings
        if overrides:
            cfg = settings.model_copy(update=overrides)
            set_settings(cfg)
        mock = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="http://vllm"
        )
        app = create_app(settings=cfg, client=mock)
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    return _make


def auth_header(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


def chat_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": "qwen2.5-7b-instruct",
        "messages": [{"role": "user", "content": "Hello"}],
        "max_tokens": 16,
    }
    payload.update(overrides)
    return payload


def upstream_json(body: dict[str, Any], status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=body)


def completion_response() -> dict[str, Any]:
    return {
        "id": "cmpl-1",
        "object": "chat.completion",
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": "hi"}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
    }


def completion_handler(captured: list[httpx.Request] | None = None):
    async def handler(request: httpx.Request) -> httpx.Response:
        if captured is not None:
            captured.append(request)
        return httpx.Response(200, json=completion_response())

    return handler


def models_handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200, json={"object": "list", "data": [{"id": "qwen2.5-7b-instruct"}]}
    )
