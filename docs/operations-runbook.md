# Operations runbook (AC-7.2a)

Day-2 operations compiled from the validated Phase 3–7 procedures. The
session-specific bible with full troubleshooting is
[`docs/phase3/RUNBOOK.md`](phase3/RUNBOOK.md) (§8 troubleshooting,
§9 monitoring); this page is the short index.

## Session lifecycle (RunPod pod)

| Task | Command / action |
|---|---|
| Start stack (warm volume) | `bash /workspace/bootstrap.sh` (~5–8 min; smoke 9/9 at the end) |
| Start monitoring | `bash /workspace/start_monitoring.sh` |
| Rotate keys | `RESET_KEYS=1 bash /workspace/bootstrap.sh` |
| Stop session | RunPod console → **Stop pod** (volume kept; model cache persists) |
| Free stale pods | console → **Terminate** (only Stop-able volumes bill storage) |

## Key management

- Keys are minted per session (`gateway-keys create`), shown once, stored as
  salted SHA-256 hashes (`/workspace/gateway-keys.json`).
- Revoke a single key: `/root/gateway-venv/bin/gateway-keys revoke <key_id>`
  (id from `gateway-keys list`); verified live in Phase 6 (401
  "API key revoked").
- Keys never go into chat or git; scripts receive them via env
  (`ADMIN_API_KEY`/`DRILL_KEY`), minted inline when needed.

## Monitoring & alerts

- `up{gateway,vllm,prometheus}` all = 1 is the healthy baseline.
- Alerts (9 rules): GatewayDown, VLLMDown, HighServerErrors (>5% 5m),
  RateLimitSpike (>50/10m), UpstreamUnavailable (>3/5m), UpstreamTimeouts,
  ChatP95LatencyHigh (>2 s 10m), VLLMGPUCacheSaturated
  (`vllm:kv_cache_usage_perc` > 0.95), VLLMRequestsQueued (>8).
- Dashboards: folder "Inference Platform" — `gateway-api` (traffic/p95/
  errors/tokens) and `vllm-engine` (running/waiting, KV cache %, TTFT p95).

## Recovery procedures (AC-6.6, validated)

| Failure | Recovery |
|---|---|
| Gateway port busy (EADDRINUSE) | bootstrap's cleanup loop pkills and rebinds; manual: `pkill -9 -f gateway; sleep 2; bash /workspace/bootstrap.sh` |
| Engine child holds VRAM (VLLM::EngineCore) | `pkill -9 -f EngineCore` (bootstrap does this automatically since PR #29) |
| Session repo drifted/untracked shadowing | bootstrap step 5 runs `git reset --hard origin/main` |
| vLLM version rollback | `pip install vllm==0.35.0` (dry-run validated exit 0) + restart; pin is a one-line revert in `bootstrap_native.sh` |
| Full stack rebuild | `bash /workspace/bootstrap.sh` (warm, redownloads nothing on the kept volume) |
| Monitoring stack | re-run `start_monitoring.sh` (binaries cached) |

## Public demo ops (Phase 7)

- Endpoint `x23pb1evvkmxrg`: workers 0–1 (scale-to-zero, $0 idle); raise the
  idle timeout (Edit → autoscaling) to keep conversations warm.
- Kill switch: delete the endpoint (no code change needed; the Space then
  shows the readable transport error).
- The Space's secrets are the only demo credentials; scoped to this endpoint.
