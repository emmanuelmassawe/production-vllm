"""Request validation and input constraints.

The gateway validates the OpenAI-shaped request, enforces the model allowlist,
prompt limits, and output-token cap, then forwards a normalized payload to vLLM.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from gateway.config import Settings
from gateway.errors import (
    InvalidRequestError,
    ModelNotAllowedError,
    OutputTokensTooHighError,
    PromptTooLongError,
)


class Message(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str
    messages: list[Message] = Field(min_length=1)
    max_tokens: int | None = None
    temperature: float | None = None
    top_p: float | None = None
    stream: bool = False
    stop: str | list[str] | None = None
    n: int | None = None
    user: str | None = None


class CompletionRequest(BaseModel):
    model: str
    prompt: str | list[str]
    max_tokens: int | None = None
    temperature: float | None = None
    top_p: float | None = None
    stream: bool = False
    stop: str | list[str] | None = None
    n: int | None = None
    user: str | None = None


def estimate_tokens(text: str) -> int:
    """Cheap character-based token estimate (used only for pre-flight limits)."""

    return max(1, len(text) // 4)


def _format_pydantic_error(exc: Exception) -> str:
    parts: list[str] = []
    for error in getattr(exc, "errors", lambda: [])():
        loc = ".".join(str(item) for item in error.get("loc", ()))
        parts.append(f"{loc}: {error.get('msg', 'invalid')}" if loc else str(error.get("msg")))
    return "; ".join(parts) if parts else "invalid request"


def _check_model(model: str, settings: Settings) -> None:
    if model not in settings.allowed_model_list:
        raise ModelNotAllowedError(
            f"Model '{model}' is not served by this gateway",
            param="model",
        )


def _check_output_tokens(max_tokens: int | None, settings: Settings) -> int:
    effective = settings.max_output_tokens if max_tokens is None else max_tokens
    if effective > settings.max_output_tokens:
        raise OutputTokensTooHighError(
            f"max_tokens {effective} exceeds the platform limit "
            f"{settings.max_output_tokens}",
            param="max_tokens",
        )
    return effective


def _check_prompt_chars(text: str, settings: Settings) -> None:
    if len(text) > settings.max_prompt_chars:
        raise PromptTooLongError(
            f"prompt is {len(text)} characters; limit is {settings.max_prompt_chars}",
            param="prompt",
        )
    estimated = estimate_tokens(text)
    if estimated > settings.max_prompt_tokens:
        raise PromptTooLongError(
            f"prompt is about {estimated} tokens; limit is {settings.max_prompt_tokens}",
            param="prompt",
        )


def validate_chat(payload: dict[str, Any], settings: Settings) -> ChatCompletionRequest:
    try:
        request = ChatCompletionRequest.model_validate(payload)
    except Exception as exc:  # pydantic.ValidationError
        raise InvalidRequestError(f"Invalid request: {_format_pydantic_error(exc)}") from exc

    if request.n is not None and request.n > 1:
        raise InvalidRequestError("n > 1 is not supported by this gateway", param="n")

    _check_model(request.model, settings)
    prompt_text = "\n".join(message.content for message in request.messages)
    _check_prompt_chars(prompt_text, settings)
    request.max_tokens = _check_output_tokens(request.max_tokens, settings)
    return request


def validate_completion(payload: dict[str, Any], settings: Settings) -> CompletionRequest:
    try:
        request = CompletionRequest.model_validate(payload)
    except Exception as exc:  # pydantic.ValidationError
        raise InvalidRequestError(f"Invalid request: {_format_pydantic_error(exc)}") from exc

    if request.n is not None and request.n > 1:
        raise InvalidRequestError("n > 1 is not supported by this gateway", param="n")

    _check_model(request.model, settings)
    prompt_text = request.prompt if isinstance(request.prompt, str) else "\n".join(request.prompt)
    _check_prompt_chars(prompt_text, settings)
    request.max_tokens = _check_output_tokens(request.max_tokens, settings)
    return request


def to_upstream_payload(request: ChatCompletionRequest | CompletionRequest) -> dict[str, Any]:
    """Serialize a validated request for vLLM, dropping gateway-only fields."""

    data = request.model_dump()
    data.pop("n", None)
    data.pop("user", None)
    return data
