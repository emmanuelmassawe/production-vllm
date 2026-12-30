"""Proxy layer to the internal vLLM OpenAI server.

Streaming is pass-through: chunks are re-emitted as soon as they arrive, with no
buffering of the full response. Failures are normalized; internal details are
never returned to the client.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from gateway.config import Settings
from gateway.errors import (
    InvalidRequestError,
    RateLimitError,
    UpstreamError,
    UpstreamTimeoutError,
    UpstreamUnavailableError,
)


def _raise_for_upstream_status(status_code: int, body: bytes) -> None:
    detail = ""
    try:
        payload = json.loads(body)
        error = payload.get("error", {}) if isinstance(payload, dict) else {}
        if isinstance(error, dict):
            detail = str(error.get("message", ""))[:200]
        elif isinstance(error, str):
            detail = error[:200]
    except Exception:  # noqa: BLE001 - body may not be JSON
        detail = body[:200].decode("utf-8", errors="replace")

    if status_code == 429:
        raise RateLimitError("Upstream is rate limited", retry_after=1.0)
    if status_code >= 500:
        raise UpstreamError(
            f"Inference server error (status {status_code})",
            status_code=502,
            code="upstream_error",
        )
    if status_code in (400, 404, 422):
        raise InvalidRequestError(
            detail or f"Upstream rejected the request (status {status_code})",
            status_code=400 if status_code == 422 else status_code,
            code="upstream_rejected_request",
        )
    raise UpstreamError(
        f"Unexpected upstream status {status_code}",
        status_code=502,
        code="upstream_error",
    )


class ProxyClient:
    """Thin async client for the internal vLLM endpoint."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        if client is not None:
            self._client = client
            self._owns_client = False
        else:
            self._client = httpx.AsyncClient(
                base_url=settings.vllm_base_url,
                timeout=httpx.Timeout(
                    settings.vllm_timeout_seconds,
                    connect=settings.vllm_connect_timeout_seconds,
                ),
                # Upstream traffic is always internal (localhost/pod network):
                # never route it through ambient HTTP(S)_PROXY env vars (RunPod
                # pods set them and they intercept even 127.0.0.1, which breaks
                # gateway->vLLM calls).
                trust_env=False,
            )
            self._owns_client = True

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def health(self) -> tuple[bool, str]:
        """Return ``(ready, detail)`` for the upstream server."""

        try:
            response = await self._client.get(
                "/health", timeout=self._settings.vllm_connect_timeout_seconds
            )
        except httpx.TimeoutException:
            return False, "vLLM health check timed out"
        except httpx.HTTPError as exc:
            return False, f"vLLM unreachable ({type(exc).__name__})"
        if response.status_code == 200:
            return True, "vLLM ready"
        return False, f"vLLM health returned {response.status_code}"

    async def list_models(self) -> dict[str, Any]:
        try:
            response = await self._client.get(
                "/v1/models", timeout=self._settings.vllm_timeout_seconds
            )
        except httpx.TimeoutException as exc:
            raise UpstreamTimeoutError("Timed out waiting for the inference server") from exc
        except httpx.HTTPError as exc:
            raise UpstreamUnavailableError("Cannot reach the inference server") from exc
        if response.status_code >= 400:
            _raise_for_upstream_status(response.status_code, response.content)
        return response.json()

    async def create(self, path: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Non-streaming completion. Returns ``(status_code, json_body)``."""

        try:
            response = await self._client.post(
                path, json=payload, timeout=self._settings.vllm_timeout_seconds
            )
        except httpx.TimeoutException as exc:
            raise UpstreamTimeoutError("Timed out waiting for the inference server") from exc
        except httpx.HTTPError as exc:
            raise UpstreamUnavailableError("Cannot reach the inference server") from exc
        if response.status_code >= 400:
            _raise_for_upstream_status(response.status_code, response.content)
        return response.status_code, response.json()

    @asynccontextmanager
    async def stream(self, path: str, payload: dict[str, Any]) -> AsyncIterator[httpx.Response]:
        """Streaming completion. Yields the raw response for pass-through SSE."""

        timeout = httpx.Timeout(
            connect=self._settings.vllm_connect_timeout_seconds,
            read=self._settings.vllm_stream_idle_timeout_seconds,
            write=self._settings.vllm_stream_idle_timeout_seconds,
            pool=self._settings.vllm_connect_timeout_seconds,
        )
        try:
            async with self._client.stream(
                "POST", path, json=payload, timeout=timeout
            ) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    _raise_for_upstream_status(response.status_code, body)
                yield response
        except httpx.TimeoutException as exc:
            raise UpstreamTimeoutError("Streaming connection timed out") from exc
        except httpx.HTTPError as exc:
            raise UpstreamUnavailableError(
                "Streaming connection to the inference server failed"
            ) from exc


async def iter_sse(response: httpx.Response) -> AsyncIterator[bytes]:
    """Yield raw byte chunks from an SSE response without buffering."""

    async for chunk in response.aiter_bytes():
        if chunk:
            yield chunk
