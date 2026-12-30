"""Normalized error model.

Client-facing errors use a stable OpenAI-style shape. Internal details (stack
traces, upstream URLs, raw bodies) are logged server-side only.
"""

from __future__ import annotations

from typing import Any


class GatewayError(Exception):
    """Base class for errors that map to a client response."""

    status_code: int = 500
    error_type: str = "gateway_error"
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        param: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        self.param = param
        self.retry_after = retry_after

    def to_dict(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "error": {
                "message": self.message,
                "type": self.error_type,
                "code": self.code,
                "param": self.param,
            }
        }
        if self.retry_after is not None:
            body["retry_after"] = self.retry_after
        return body


class AuthenticationError(GatewayError):
    status_code = 401
    error_type = "invalid_request_error"
    code = "unauthorized"


class InvalidRequestError(GatewayError):
    status_code = 400
    error_type = "invalid_request_error"
    code = "invalid_request"


class ModelNotAllowedError(InvalidRequestError):
    code = "model_not_allowed"


class PromptTooLongError(InvalidRequestError):
    code = "prompt_too_long"


class OutputTokensTooHighError(InvalidRequestError):
    code = "max_tokens_exceeded"


class PayloadTooLargeError(GatewayError):
    status_code = 413
    error_type = "invalid_request_error"
    code = "payload_too_large"


class RateLimitError(GatewayError):
    status_code = 429
    error_type = "rate_limit_error"
    code = "rate_limit_exceeded"


class ConcurrencyLimitError(GatewayError):
    status_code = 429
    error_type = "capacity_error"
    code = "concurrency_limit_exceeded"


class UpstreamError(GatewayError):
    status_code = 502
    error_type = "upstream_error"
    code = "upstream_error"


class UpstreamTimeoutError(UpstreamError):
    status_code = 504
    code = "upstream_timeout"


class UpstreamUnavailableError(UpstreamError):
    status_code = 503
    code = "upstream_unavailable"
