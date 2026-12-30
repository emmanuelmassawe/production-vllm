"""Lock the Prometheus metric-name contract.

monitoring/prometheus/alerts.yml and the Grafana dashboards query these exact
names; if a name changes here, the observability configs must change too.
Note: prometheus_client strips the ``_total`` suffix from Counter._name (it
re-appends it when exposing), so exported counters are ``_name + "_total"``.
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

from gateway import metrics


def _exported_name(collector: Counter | Gauge | Histogram) -> str:
    name = collector._name  # noqa: SLF001 - contract test by design
    if isinstance(collector, Counter):
        return f"{name}_total"
    return name


def test_metric_names_contract():
    expected = {
        metrics.REQUEST_TOTAL: "gateway_requests_total",
        metrics.REQUEST_LATENCY: "gateway_request_duration_seconds",
        metrics.ACTIVE_REQUESTS: "gateway_active_requests",
        metrics.RATE_LIMITED_TOTAL: "gateway_rate_limited_total",
        metrics.UPSTREAM_ERROR_TOTAL: "gateway_upstream_errors_total",
        metrics.UPSTREAM_LATENCY: "gateway_upstream_duration_seconds",
        metrics.TOKENS_TOTAL: "gateway_tokens_total",
    }
    for collector, name in expected.items():
        assert _exported_name(collector) == name


def test_metric_label_contract():
    assert set(metrics.REQUEST_TOTAL._labelnames) == {"endpoint", "model", "status"}  # noqa: SLF001
    assert set(metrics.UPSTREAM_ERROR_TOTAL._labelnames) == {"kind"}  # noqa: SLF001
    assert set(metrics.RATE_LIMITED_TOTAL._labelnames) == {"reason"}  # noqa: SLF001
    assert set(metrics.TOKENS_TOTAL._labelnames) == {"type"}  # noqa: SLF001
