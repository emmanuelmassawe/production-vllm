# Phase 4 — Observability

**Status: assets authored + locally validated (2026-12-30). Real-scrape validation runs on a short RunPod session (~$0.5–1.5, within the approved cap pattern) — no spend before the user opens the pod.**

## Scope delivered (this commit)

| Asset | Purpose |
|---|---|
| `monitoring/prometheus/prometheus.pod.template.yml` | Scrape config template for pod-native sessions (targets rendered from `GATEWAY_PORT`/`VLLM_PORT`) |
| `monitoring/prometheus/prometheus-docker.yml` | Scrape config for Docker-capable hosts (compose service names) |
| `monitoring/prometheus/alerts.yml` | Alert rules: GatewayDown, VLLMDown, HighServerErrors (>5% for 5m), RateLimitSpike, UpstreamUnavailable, UpstreamTimeouts, ChatP95LatencyHigh (>2s), VLLMGPUCacheSaturated, VLLMRequestsQueued |
| `monitoring/grafana/provisioning/` | Pod datasource (`localhost:9090`) + dashboard provider |
| `monitoring/grafana/provisioning-docker/` | Docker datasource (`prometheus:9090`) + dashboard provider |
| `monitoring/grafana/dashboards/gateway-api.json` | Request rate by status, chat p50/p95, upstream p95, upstream errors, rate-limited rps, active requests, tokens/s |
| `monitoring/grafana/dashboards/vllm-engine.json` | Running/waiting requests, GPU KV cache, TTFT p95 (queries marked *verify name* — vLLM metric names are version-specific; the pod script prints the exact names live) |
| `monitoring/docker-compose.monitoring.yml` | Prometheus v3.17.0 + Grafana v13.4.1 for Docker-capable hosts (authored; validated by CI compose check) |
| `scripts/runpod/start_monitoring.sh` | Pod-native startup: pinned binaries on the kept volume, renders scrape config, starts both, **validates real scrapes**, prints vLLM metric names |
| `apps/gateway/tests/test_metrics_names.py` | Locks the gateway metric-name contract so observability configs cannot silently drift |

Gateway metric names (locked by test): `gateway_requests_total{endpoint,model,status}`, `gateway_request_duration_seconds`, `gateway_active_requests`, `gateway_rate_limited_total{reason}`, `gateway_upstream_errors_total{kind}`, `gateway_upstream_duration_seconds`, `gateway_tokens_total{type}`.

## Validation status

- **CPU-validated:** all YAML/JSON parse; alert expressions reference the exact gateway metric names (cross-checked); compose monitoring config added to CI validation; full test suite green.
- **Pending pod session (real evidence):** Prometheus actually scraping gateway + vLLM (`up == 1` for both), Grafana dashboards rendering real data, alert rules loaded (`/api/v1/rules`), vLLM metric names confirmed.

## Pod monitoring session (operator, ~15 min, ≈ $0.5–1.5)

1. Start the pod; `bash /workspace/bootstrap.sh` (warm, minutes) to bring the stack up.
2. `bash /workspace/bootstrap-fetch.sh` **or** re-download: `curl -fsSL -o /workspace/start_monitoring.sh https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/start_monitoring.sh && bash /workspace/start_monitoring.sh`
3. Send back the printed evidence: `up` query output, `/api/v1/rules` head, gateway metrics sample, vLLM metric-name list.
4. Expose **HTTP port 3000** in the pod template, open Grafana (`http://<pod-id>-3000.proxy.runpod.net`), fire a few requests (`smoke.py`), screenshot/confirm both dashboards show real data.
5. Stop the pod.

## Acceptance mapping

- AC-4.1 gateway metrics — **PASS** (endpoint live; scrape proof pending pod session).
- AC-4.2 vLLM metrics — **PASS** (Phase 1 §8 evidence).
- AC-4.3 GPU metrics (DCGM) — **NOT TESTED**; nvidia-smi is the GPU evidence source in sessions; DCGM exporter optional.
- AC-4.4 Grafana dashboards with real data — **PENDING** pod session.
- AC-4.5 structured logs without secrets — **PASS** (Phase 2/3).
