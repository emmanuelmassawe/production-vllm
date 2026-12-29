"""FastAPI gateway application.

Only the gateway is public. The vLLM server is reached over the internal network
and is never exposed. See docs/phase0/03-architecture.md.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

import httpx
from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from gateway.auth import KeyRecord, KeyStore, authenticate
from gateway.concurrency import ConcurrencyLimiter
from gateway.config import Settings, get_settings, set_settings
from gateway.errors import (
    GatewayError,
    InvalidRequestError,
    PayloadTooLargeError,
    RateLimitError,
)
from gateway.logging import (
    bind_request_id,
    clear_request_context,
    configure_logging,
    get_logger,
    new_request_id,
)
from gateway.metrics import (
    ACTIVE_REQUESTS,
    RATE_LIMITED_TOTAL,
    REQUEST_LATENCY,
    REQUEST_TOTAL,
    TOKENS_TOTAL,
    UPSTREAM_ERROR_TOTAL,
    UPSTREAM_LATENCY,
)
from gateway.proxy import ProxyClient, iter_sse
from gateway.rate_limit import RateLimiter
from gateway.validation import (
    ChatCompletionRequest,
    CompletionRequest,
    estimate_tokens,
    to_upstream_payload,
    validate_chat,
    validate_completion,
)

logger = get_logger(__name__)

STREAM_ERROR_TEMPLATE = "data: {json}\n\n"


def _retry_after_header(exc: GatewayError) -> dict[str, str]:
    if isinstance(exc, RateLimitError) and exc.retry_after is not None:
        return {"Retry-After": str(max(1, int(exc.retry_after)))}
    return {}


async def _read_json(request: Request) -> dict[str, Any]:
    body = await request.body()
    if not body:
        raise InvalidRequestError("Empty request body")
    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        raise InvalidRequestError(f"Invalid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise InvalidRequestError("Request body must be a JSON object")
    return data


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


def _record_usage(data: dict[str, Any]) -> None:
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    if isinstance(prompt_tokens, int):
        TOKENS_TOTAL.labels(type="input").inc(prompt_tokens)
    if isinstance(completion_tokens, int):
        TOKENS_TOTAL.labels(type="output").inc(completion_tokens)


def _extract_usage(chunk: bytes) -> tuple[int, int] | None:
    """Best-effort usage extraction from an SSE chunk (streaming accounting)."""

    text = chunk.decode("utf-8", errors="ignore")
    if '"usage"' not in text:
        return None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            payload = line[len("data:") :].strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                continue
            usage = data.get("usage") if isinstance(data, dict) else None
            if isinstance(usage, dict):
                prompt = usage.get("prompt_tokens")
                completion = usage.get("completion_tokens")
                if isinstance(prompt, int) and isinstance(completion, int):
                    return prompt, completion
    return None


def require_key(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> KeyRecord:
    """FastAPI dependency: resolve the API key or raise 401."""

    settings: Settings = request.app.state.settings
    store: KeyStore = request.app.state.key_store
    return authenticate(authorization, store, auth_required=settings.auth_required)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await app.state.proxy.aclose()


def create_app(
    settings: Settings | None = None,
    client: httpx.AsyncClient | None = None,
) -> FastAPI:
    """Build the gateway app. Inject ``settings``/``client`` in tests."""

    if settings is not None:
        set_settings(settings)
    active = settings or get_settings()
    configure_logging()

    app = FastAPI(
        title="vLLM Inference Gateway",
        version="0.1.0",
        lifespan=_lifespan,
        redoc_url=None if active.is_production else "/redoc",
        openapi_url=None if active.is_production else "/openapi.json",
    )
    app.state.settings = active
    app.state.proxy = ProxyClient(active, client)
    app.state.key_store = KeyStore(active.api_key_store)
    try:
        app.state.key_store.load()
    except Exception as exc:  # noqa: BLE001 - start with an empty store, log it
        logger.warning("key_store_load_failed", error=type(exc).__name__)
    app.state.rate_limiter = RateLimiter(active)
    app.state.concurrency = ConcurrencyLimiter(active.max_concurrent_requests)

    if active.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=active.cors_origin_list,
            allow_credentials=True,
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        )

    @app.middleware("http")
    async def body_size_limit(request: Request, call_next):  # noqa: ANN001
        body = await request.body()
        if len(body) > active.max_body_bytes:
            exc = PayloadTooLargeError(
                f"Request body {len(body)} bytes exceeds limit {active.max_body_bytes}"
            )
            return JSONResponse(status_code=413, content=exc.to_dict())
        response = await call_next(request)
        return response

    @app.middleware("http")
    async def request_context(request: Request, call_next):  # noqa: ANN001
        request_id = request.headers.get("X-Request-ID") or new_request_id()
        request.state.request_id = request_id
        bind_request_id(request_id)
        start = time.perf_counter()
        ACTIVE_REQUESTS.inc()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            ACTIVE_REQUESTS.dec()
            duration_ms = (time.perf_counter() - start) * 1000.0
            logger.info(
                "http_request",
                method=request.method,
                path=request.url.path,
                status=status_code,
                duration_ms=round(duration_ms, 2),
            )
            clear_request_context()

    @app.exception_handler(GatewayError)
    async def _gateway_error_handler(request: Request, exc: GatewayError) -> JSONResponse:
        UPSTREAM_ERROR_TOTAL.labels(kind=exc.code).inc()
        if isinstance(exc, RateLimitError):
            RATE_LIMITED_TOTAL.labels(reason="rate_limit").inc()
        logger.warning("request_failed", status=exc.status_code, code=exc.code)
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_dict(),
            headers=_retry_after_header(exc),
        )

    @app.exception_handler(RequestValidationError)
    async def _request_validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(status_code=400, content=InvalidRequestError(str(exc)).to_dict())

    @app.exception_handler(Exception)
    async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_error", error_type=type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "message": "Internal server error",
                    "type": "gateway_error",
                    "code": "internal_error",
                    "param": None,
                }
            },
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready(request: Request) -> Response:
        ok, detail = await request.app.state.proxy.health()
        if ok:
            return JSONResponse(content={"status": "ready", "upstream": detail})
        return JSONResponse(status_code=503, content={"status": "not_ready", "reason": detail})

    @app.get("/metrics")
    async def metrics(request: Request) -> Response:
        if not request.app.state.settings.metrics_enabled:
            return JSONResponse(status_code=404, content={"error": "metrics disabled"})
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/models")
    async def list_models(
        request: Request, _key: Annotated[KeyRecord, Depends(require_key)]
    ) -> Any:
        return await request.app.state.proxy.list_models()

    @app.post("/v1/chat/completions")
    async def chat_completions(
        request: Request,
        key: Annotated[KeyRecord, Depends(require_key)],
    ) -> Response:
        return await _handle_completion(request, key, kind="chat")

    @app.post("/v1/completions")
    async def completions(
        request: Request,
        key: Annotated[KeyRecord, Depends(require_key)],
    ) -> Response:
        return await _handle_completion(request, key, kind="text")

    async def _handle_completion(request: Request, key: KeyRecord, kind: str) -> Response:
        settings: Settings = request.app.state.settings
        proxy: ProxyClient = request.app.state.proxy
        rate_limiter: RateLimiter = request.app.state.rate_limiter
        concurrency: ConcurrencyLimiter = request.app.state.concurrency

        payload = await _read_json(request)
        validated: ChatCompletionRequest | CompletionRequest
        if kind == "chat":
            validated = validate_chat(payload, settings)
            path = "/v1/chat/completions"
        else:
            validated = validate_completion(payload, settings)
            path = "/v1/completions"

        prompt_text = (
            "\n".join(message.content for message in validated.messages)
            if isinstance(validated, ChatCompletionRequest)
            else (
                validated.prompt
                if isinstance(validated.prompt, str)
                else "\n".join(validated.prompt)
            )
        )
        output_budget = validated.max_tokens or 0
        token_cost = estimate_tokens(prompt_text) + output_budget
        rate_limiter.check(key, token_cost)

        upstream_payload = to_upstream_payload(validated)
        endpoint = "chat" if kind == "chat" else "text"
        start = time.perf_counter()

        async with concurrency.acquire(key.id):
            if validated.stream:
                return await _stream_response(
                    request, proxy, path, upstream_payload, validated, endpoint, start
                )
            status, data = await proxy.create(path, upstream_payload)
            REQUEST_TOTAL.labels(
                endpoint=endpoint, model=validated.model, status=str(status)
            ).inc()
            REQUEST_LATENCY.labels(endpoint=endpoint, model=validated.model).observe(
                time.perf_counter() - start
            )
            UPSTREAM_LATENCY.labels(endpoint=endpoint, status=str(status)).observe(
                time.perf_counter() - start
            )
            _record_usage(data)
            return JSONResponse(
                content=data,
                status_code=status,
                headers={"X-Request-ID": _request_id(request)},
            )

    async def _stream_response(
        request: Request,
        proxy: ProxyClient,
        path: str,
        payload: dict[str, Any],
        validated: ChatCompletionRequest | CompletionRequest,
        endpoint: str,
        start: float,
    ) -> Response:
        stream_cm = proxy.stream(path, payload)
        try:
            response = await stream_cm.__aenter__()
        except GatewayError:
            REQUEST_TOTAL.labels(endpoint=endpoint, model=validated.model, status="error").inc()
            raise

        usage_counted: dict[str, bool] = {"done": False}

        async def event_generator() -> AsyncIterator[bytes]:
            try:
                async for chunk in iter_sse(response):
                    if not usage_counted["done"]:
                        usage = _extract_usage(chunk)
                        if usage is not None:
                            TOKENS_TOTAL.labels(type="input").inc(usage[0])
                            TOKENS_TOTAL.labels(type="output").inc(usage[1])
                            usage_counted["done"] = True
                    yield chunk
            except GatewayError as exc:
                yield STREAM_ERROR_TEMPLATE.format(json=json.dumps(exc.to_dict())).encode()
                logger.warning("stream_error", code=exc.code)
            finally:
                REQUEST_TOTAL.labels(
                    endpoint=endpoint, model=validated.model, status="stream"
                ).inc()
                REQUEST_LATENCY.labels(endpoint=endpoint, model=validated.model).observe(
                    time.perf_counter() - start
                )
                await stream_cm.__aexit__(None, None, None)

        headers = {
            "X-Request-ID": _request_id(request),
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
        return StreamingResponse(event_generator(), media_type="text/event-stream", headers=headers)

    return app


app = create_app()


def run() -> None:
    """Console entry point."""

    import uvicorn

    settings = get_settings()
    configure_logging()
    uvicorn.run(
        "gateway.main:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        log_config=None,
    )


if __name__ == "__main__":
    run()
