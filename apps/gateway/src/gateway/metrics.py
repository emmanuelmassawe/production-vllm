"""Prometheus metrics for the gateway.

Single-process design: ``GATEWAY_WORKERS`` defaults to 1. If more than one worker
is ever used, enable prometheus-client multiprocess mode (documented limitation).
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

REQUEST_TOTAL = Counter(
    "gateway_requests_total",
    "Total inference requests handled.",
    ["endpoint", "model", "status"],
)
REQUEST_LATENCY = Histogram(
    "gateway_request_duration_seconds",
    "End-to-end request latency in seconds.",
    ["endpoint", "model"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
)
ACTIVE_REQUESTS = Gauge(
    "gateway_active_requests",
    "Requests currently in flight.",
)
RATE_LIMITED_TOTAL = Counter(
    "gateway_rate_limited_total",
    "Requests rejected by rate limiting.",
    ["reason"],
)
UPSTREAM_ERROR_TOTAL = Counter(
    "gateway_upstream_errors_total",
    "Upstream failures by kind.",
    ["kind"],
)
UPSTREAM_LATENCY = Histogram(
    "gateway_upstream_duration_seconds",
    "Upstream call latency in seconds.",
    ["endpoint", "status"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
)
TOKENS_TOTAL = Counter(
    "gateway_tokens_total",
    "Tokens accounted from upstream usage.",
    ["type"],  # input | output
)
