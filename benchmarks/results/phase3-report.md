# Phase 3 Validation Report — RunPod Deployment (native stack)

**Date:** 2026-12-30 · **Pod:** still_green_chipmunk (`bmcd3pbr69w8fs`), RunPod **Community** cloud
**GPU:** 1× **NVIDIA RTX A5000 24 GB** (19679/24564 MiB used during load) — validation-grade GPU; the D3 production target remains RTX 4090.
**Stack:** vLLM **0.36.0** (native, own venv) + gateway (main @ `dfc2db4`, bootstrap v2.1) on one pod: vLLM localhost:8000 → gateway 0.0.0.0:**8002**.
**Model:** `Qwen/Qwen2.5-7B-Instruct-AWQ` (served name `qwen2.5-7b-instruct`), Phase 1-validated flags: `--quantization awq --gpu-memory-utilization 0.85 --max-model-len 8192 --max-num-seqs 8 --enable-prefix-caching --disable-log-requests`.

## 1. Smoke suite — 9/9 PASSED (real model, real gateway)

Source: `/workspace/results/phase3-smoke.json` (2026-12-30T17:58:58Z):

| Check | Result | Evidence |
|---|---|---|
| health | PASS | `GET /health` → 200 |
| ready_upstream | PASS | `GET /ready` → `{"status":"ready","upstream":"vLLM ready"}` |
| models_allowlist | PASS | `/v1/models` lists only `qwen2.5-7b-instruct` |
| chat_non_streaming | PASS | `finish_reason=stop`, `total_tokens=33` (real generation) |
| **text_completions_ac14** | **PASS** | `/v1/completions` returned real completion text (`finish=stop`) |
| chat_streaming | PASS | SSE `content-type: text/event-stream`, `[DONE]` received, first chunk **0.079 s** |
| auth_401 | PASS | unauthenticated POST → 401 `unauthorized` |
| model_not_allowed_400 | PASS | `gpt-4` → 400 `model_not_allowed` |
| rate_limit_429 | PASS | rpm-2 probe key burst → **429 + Retry-After** |

`text_completions_ac14` closes **AC-1.4**, which Phase 1 could not test (chat only).

## 2. Gateway proxy-hop overhead (real GPU pod)

Source: `/workspace/results/phase3-overhead.json` (n=20 short completions, `max_tokens=16`, 20/20 ok both sides):

| Endpoint | median_ms | p95_ms | mean_ms |
|---|---|---|---|
| via gateway (:8002) | **45.02** | 55.21 | 46.59 |
| direct vLLM (:8000) | **37.30** | 38.89 | 37.33 |
| **overhead (median delta)** | **7.72 ms** | | |

All requests through the gateway returned 200 with structured JSON logs carrying `request_id`. vLLM engine reported 45 finished requests in the window, generation throughput 11.9 tok/s, KV cache 0% after completion.

> Measured on localhost within one pod; the external RunPod proxy hop and internet RTT are not part of this number.

## 3. Session anomalies found and fixed (documented in RUNBOOK §8)

1. **RunPod proxy env intercepts localhost** — pods set HTTP(S)_PROXY that hijacks even `127.0.0.1:8000/8001` and answers the "502 README" page with HTTP 200 → false READY, JSONDecodeError, GPU idle (1 MiB). **Fix (v2):** `NO_PROXY=localhost,127.0.0.1,0.0.0.0` + `trust_env=False` on the gateway's upstream httpx client and on smoke/overhead clients; readiness now requires JSON content, not a bare 200. (Locally verified: smoke 8/8 with a hostile dead proxy in env.)
2. **Shared venv broke vLLM's fastapi pin** (`vllm 0.36.0 requires fastapi<0.137, gateway pins 0.170.3`). **Fix (v2):** separate `/workspace/vllm-venv` and `/workspace/gateway-venv`.
3. **Gateway SIGTERM hang → EADDRINUSE** — uvicorn waits on RunPod-proxy keep-alive connections. **Fix (v2.1):** SIGKILL after grace + loop until the port actually refuses connections.
4. **Port 8001 held by RunPod's in-pod port-forwarding agent** (template exposed 8001) — cannot be freed by killing processes. **Fix:** gateway moved via `GATEWAY_PORT=8002` (all config/scripts follow the variable).
5. **Keys rotated:** first-session keys were exposed in chat; `RESET_KEYS=1` removed the old store. Final keys were created on the pod and never shared.

## 4. Security / acceptance evidence from the live deployment

- AC-2.1 (auth): 401 `unauthorized` on missing key — **confirmed on real pod**.
- AC-2.3 (rate limiting): real 429 + `Retry-After` on the rpm-2 key — **confirmed on real pod**.
- AC-2.4 (input limits): 400 `model_not_allowed` — **confirmed on real pod**.
- AC-2.5 (request IDs): every log line carries `request_id` — **confirmed in gateway.log**.
- AC-2.6 (error normalization): OpenAI-style error codes in responses — **confirmed**.
- AC-2.7 (health/ready): ready reflects upstream state — **confirmed**.
- AC-2.8 (graceful shutdown): **PASS** — SIGTERM was sent **during an in-flight 256-token streaming request**; uvicorn drained the stream to completion (`finish_reason=length`, `data: [DONE]` reached the client), logged `Waiting for application shutdown → Application shutdown complete → Finished server process`, and the restarted gateway answered `/health` → `{"status":"ok"}` (2026-12-30, real pod). An earlier no-traffic stop showed the same clean sequence.
- AC-3.6 (images build): **PASS via CI docker job** (run 52683832953 / 52807373223).
- AC-3.7 (compose up on GPU host): **NOT TESTED** — RunPod has no Docker-in-Docker; the equivalent **native stack** is what this report validates. Compose up remains for a Docker-capable host.

## 5. Cost / runtime

- **Actual spend: $0.41** (operator-reported, RunPod billing, 2026-12-30) for the full validation session — including model download/load, all debug iterations, smoke + overhead + graceful-shutdown evidence. Approved cap: $10 → **96% under budget**. A5000 Community pricing ≈ $0.29–0.40/h.

## 6. Limitations

1. A5000 ≠ RTX 4090: performance numbers here are **validation-grade**, not production-target benchmarks (full benchmark suite is Phase 5 on the production GPU).
2. Overhead measured on in-pod localhost only; external proxy hop unmeasured.
3. Single-node, no HA; per-replica in-memory rate limiting (D5).
4. AC-2.8 evidence pending (shutdown test); AC-3.7 (compose up) untested on GPU host.
5. External proxy-URL 401/200 test pending (port 8001 is occupied by RunPod's agent; would need exposing 8002 in the template).
