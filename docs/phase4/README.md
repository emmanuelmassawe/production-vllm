# Phase 4 — Observability

**Status: VALIDATED on a real pod (2026-12-31, RTX A5000 24564 MiB, vLLM 0.36.0, gateway :8002). All scrape/alert/dashboard evidence collected from live Prometheus + Grafana. Operator-reported cost: $0.51 of the approved $10 cap (includes the two probe pods that could not run the stack: V100 AWQ rejection, RTX 4000 Ada network-volume stall).**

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
- **Real-pod evidence (2026-12-31, A5000):**
  - `up` query: all three targets = 1 — `gateway 127.0.0.1:8002`, `vllm 127.0.0.1:8000`, `prometheus localhost:9090` (script polls up to 36 s for the first 15 s scrape tick).
  - `/api/v1/rules`: rules loaded from `alerts.yml` (`health:"ok"`, all `inactive` — correct on a healthy stack).
  - Gateway metrics sample non-empty through the Prometheus API: `gateway_requests_total{endpoint="chat",model="qwen2.5-7b-instruct",status="200"} 23.0` etc.
  - Grafana provisioning API lists folder **Inference Platform** + dashboards **Gateway - API Traffic** (`gateway-api`) and **vLLM - Engine & GPU** (`vllm-engine`); anonymous Viewer; datasource `prometheus` → `localhost:9090`.
  - Live `vllm:*` names captured and dashboard/alert queries corrected accordingly: **`vllm:kv_cache_usage_perc`** (not `gpu_cache_usage_perc`), `num_requests_running/waiting`, `time_to_first_token_seconds_*`.

## Sessions log (real-scrape validation)

1. **V100 SXM2 pod** — rejected: vLLM refuses AWQ on Volta (cc 7.0 < 7.5) before download; documented in RUNBOOK (GPU compatibility).
2. **RTX 4000 Ada pod** — vLLM install on the `/workspace` network volume stalled >20 min → bootstrap v2.2 moved venvs to pod-local disk (PR #14); pip→uv (PR #15).
3. **A5000 pod (final)** — bootstrap v2.3: uv install 2m33s, smoke 9/9, overhead 6.85 ms; monitoring validated after four fixes merged: tar `--no-same-owner` (PR #16), `kv_cache_usage_perc` + up-poll (PR #17), Grafana readiness wait (PR #19), env-var auth/paths incl. the bash assignment-quoting bug (PRs #18/#20/#21/#22). Full trail in `docs/phase3/RUNBOOK.md` troubleshooting.

## Pod monitoring session (operator, ~15 min, ≈ $0.5–1.5) — COMPLETED as above

## Acceptance mapping

- AC-4.1 gateway metrics — **PASS** (live scrape: `up{job="gateway"}=1` + Prometheus-API sample, 2026-12-31).
- AC-4.2 vLLM metrics — **PASS** (Phase 1 §8 + live scrape 2026-12-31 with exact metric-name capture).
- AC-4.3 GPU metrics (DCGM) — **NOT TESTED**; nvidia-smi is the GPU evidence source in sessions; DCGM exporter optional.
- AC-4.4 Grafana dashboards with real data — **PASS** (provisioning API lists both dashboards under folder `Inference Platform`; datasource validated; anonymous Viewer).
- AC-4.5 structured logs without secrets — **PASS** (Phase 2/3).
