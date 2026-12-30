#!/usr/bin/env python3
"""Minimal fake vLLM OpenAI-compatible server for CPU-only end-to-end tests.

Implements /health, /v1/models, /v1/chat/completions and /v1/completions with
streaming (SSE) and non-streaming responses. Dev/test tool only - it performs
no real inference and must never be used in production.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import uuid

from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse

MODEL = "qwen2.5-7b-instruct"
LATENCY_S = float(os.environ.get("FAKE_VLLM_LATENCY_S", "0.01"))

app = FastAPI(title="fake-vllm", docs_url=None, redoc_url=None, openapi_url=None)


def _sse(obj: dict) -> bytes:
    return b"data: " + json.dumps(obj).encode() + b"\n\n"


def _usage(prompt: int, completion: int) -> dict:
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
    }


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/v1/models")
async def models() -> dict:
    return {
        "object": "list",
        "data": [{"id": MODEL, "object": "model", "owned_by": "fake-vllm"}],
    }


@app.post("/v1/chat/completions", response_model=None)
async def chat_completions(body: dict) -> JSONResponse | StreamingResponse:
    await asyncio.sleep(LATENCY_S)
    completion_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"
    model = body.get("model", MODEL)
    if body.get("stream"):
        chunk = {"id": completion_id, "object": "chat.completion.chunk", "model": model}

        async def events():
            yield _sse({**chunk, "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]})
            yield _sse({**chunk, "choices": [{"index": 0, "delta": {"content": "Hello from fake vLLM."}, "finish_reason": None}]})
            yield _sse({**chunk, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            if (body.get("stream_options") or {}).get("include_usage"):
                yield _sse({"id": completion_id, "object": "chat.completion.chunk", "model": model, "choices": [], "usage": _usage(5, 5)})
            yield b"data: [DONE]\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")
    return JSONResponse(
        {
            "id": completion_id,
            "object": "chat.completion",
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "Hello from fake vLLM."},
                    "finish_reason": "stop",
                }
            ],
            "usage": _usage(5, 5),
        }
    )


@app.post("/v1/completions", response_model=None)
async def completions(body: dict) -> JSONResponse:
    await asyncio.sleep(LATENCY_S)
    return JSONResponse(
        {
            "id": f"cmpl-{uuid.uuid4().hex[:12]}",
            "object": "text_completion",
            "model": body.get("model", MODEL),
            "choices": [{"index": 0, "text": "OK", "finish_reason": "stop"}],
            "usage": _usage(3, 1),
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    import uvicorn

    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
