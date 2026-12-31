# Phase 3 — Infrastructure & Deployment Plan (RunPod)

**Status: APPROVED by the user (2026-12-29).** Deployment assets are written and validated locally (§8). The pod itself is created by the operator following `docs/phase3/RUNBOOK.md` — the agent sandbox cannot reach runpod.io, and no spend happens until the user launches a pod.
**Date:** 2026-12-29 · Author context: sandbox has no GPU/Docker and runpod.io is unreachable, so pricing/availability below is **indicative** (from `docs/phase0/07-cost-estimate.md`) and must be verified live at deployment time.

## 1. Objectives

1. Deploy the Phase 1-validated stack (vLLM 0.36.0 + Qwen2.5-7B-Instruct-AWQ behind the Phase 2 gateway) to a real GPU host.
2. Validate the authored Docker assets (`Dockerfile.gateway`, `Dockerfile.vllm`, `docker-compose.yml`) — AC-3.6/AC-3.7.
3. Close CPU-sandbox gaps: real `/v1/completions` (AC-1.4), graceful-shutdown runbook evidence (AC-2.8), gateway→vLLM proxy-hop overhead measurement.
4. Establish runbook: start/stop/teardown, restart policy, rollback, cost control.

## 2. Target environment (per Phase 0 decisions D2/D3)

| Item | Value |
|---|---|
| Provider | RunPod (user account; API token stored as a pod secret, **never** in the repo) |
| GPU | 1× RTX 4090 24 GB (production target D3) — Phase 1 showed 11.9/15.4 GB used on T4, so 24 GB gives headroom. Any single GPU ≥ 16 GB **with compute capability ≥ 7.5 (Turing+)** is valid for validation — AWQ does not run on Volta (V100, cc 7.0); multi-GPU is not needed for a 7B model. |
| vCPU/RAM | ≥ 8 vCPU / ≥ 32 GB RAM |
| Disk/volume | 60 GB persistent volume (model ~5.6 GB + torch/runtime + HF cache headroom) |
| Mode | **On-demand sessions only** (start → validate → stop), no 24/7 |
| Runtime | Docker-capable pod running the Compose stack (gateway + vLLM), vLLM network internal, gateway port published |
| TLS | Terminated at RunPod edge proxy; gateway remains plain HTTP internally |

## 3. Cost estimate (indicative — verify live pricing before approving)

| Scenario | Basis | Estimate |
|---|---|---|
| One validation session (2–4 h: boot, model pull on cached volume, smoke + overhead benchmarks) | ~$0.30–0.60/h + volume/storage | **~$1–4 per session** |
| Idle volume between sessions | GB-month fee | small, only if volume retained |
| Continuous 24/7 (NOT recommended now) | 720 h × $0.30–0.60 | ~$220–430/month |

Recommended budget cap: **$10 total for Phase 3 validation** (several sessions + redeploys). Hard stop rule: if live pricing exceeds the approved cap, pause and re-confirm.

## 4. Deployment steps (runbook)

1. **Verify live** RunPod RTX 4090 pricing/availability + storage fee; confirm budget cap with user.
2. **Create pod** (RTX 4090, 60 GB volume, Docker runtime) with env secret `HUGGING_FACE_HUB_TOKEN`.
3. **Sync repo** to pod; `cd infrastructure/docker` and bring up:
   `docker compose up -d --build` (first build validates AC-3.6).
4. **Wait for vLLM health** (`start_period: 300s` covers model load ~140 s on T4; 4090 faster). `curl localhost:8001/ready` until `ready`.
5. **Create the first gateway key** on the pod: `gateway-keys create --name phase3-admin` (secret shown once; store JSON lives on the volume, never in git).
6. **Smoke suite (recorded as evidence):**
   - `GET /health` → 200; `GET /ready` → 200 with upstream status.
   - `GET /v1/models` with key → model list contains `qwen2.5-7b-instruct`.
   - `POST /v1/chat/completions` non-streaming → `finish_reason stop`, usage reported.
   - `POST /v1/completions` (AC-1.4, untested in Phase 1) → completion returned.
   - Streaming chat → SSE chunks + `[DONE]`.
   - Negative: no key → 401; bad model → 400; burst beyond RPM → 429 + `Retry-After`.
7. **Proxy-hop overhead:** 20 short requests direct-to-vLLM (`:8000` on pod) vs via gateway (`:8001`); report median/p95 delta. No claims before this measurement.
8. **Graceful shutdown evidence (AC-2.8):** start a streaming request, `docker compose stop gateway`; confirm in-flight response completes or client sees clean closure, then `up` again.
9. **Teardown:** `docker compose down` (volume retained) → `pod stop` (not terminate) if volume will be reused; `terminate` only on user instruction.

## 5. Rollback plan

- vLLM version: pin rollback to `0.35.0` (pre-approved in Phase 0) if 0.36.0 misbehaves on 4090.
- Images: retag to previous working image; `docker compose up -d` again (volume untouched).
- Gateway: keys store is file-based — rolling back the gateway image never loses keys.

## 6. Phase 3 acceptance mapping

| AC | Evidence planned |
|---|---|
| AC-3.6 images build | compose build log on pod |
| AC-3.7 compose up | compose ps + smoke suite outputs |
| AC-1.4 `/v1/completions` | real request/response pair |
| AC-2.8 graceful shutdown | runbook step 8 output |
| AC-4.1 gateway metrics scraped | local curl of `/metrics` on pod (Prometheus wiring stays Phase 4) |

## 7. Decisions (resolved 2026-12-29)

1. ~~Approval of this plan and the $10 indicative budget cap~~ — **approved**.
2. Cloud class: **Community** (user decision).
3. Volume: **keep the 60 GB volume between sessions** (user decision).
4. Execution: **the user is the operator** — the agent provides commands and processes the pasted outputs into the Phase 3 report (the agent sandbox cannot reach runpod.io).
5. RunPod token stays user-managed as a pod env var (never pasted into chat or committed).

**Topology correction found while preparing execution:** RunPod pods do not
support Docker-in-Docker, so the compose stack cannot run on the pod. The pod
runs vLLM + gateway natively (`scripts/runpod/bootstrap_native.sh`, RUNBOOK
Option B); Docker/compose evidence (AC-3.6 + config validation, container
`/health` boot) moved to the CI `docker` job, where Docker actually runs.

## 8. Deployment assets (written + locally validated)

| Asset | Purpose |
|---|---|
| `docs/phase3/RUNBOOK.md` | Operator steps for RunPod (Option B native primary), evidence capture, shutdown test, teardown, rollback |
| `scripts/runpod/bootstrap_native.sh` | On-pod bootstrap (RunPod primary path): venv → vLLM 0.36.0 → vLLM serve (Phase 1 flags) → gateway → keys → wait ready → smoke + overhead |
| `scripts/runpod/bootstrap.sh` | Compose-stack bootstrap for hosts where Docker-in-Docker works (not RunPod) |
| `scripts/runpod/smoke.py` | Acceptance suite: health, ready, models, chat, **`/v1/completions` (AC-1.4)**, streaming, 401/400/429+Retry-After; JSON output |
| `scripts/runpod/overhead.py` | Gateway vs direct-vLLM latency (median/p95/mean + delta); JSON output |
| `tools/fake_vllm.py` | Fake vLLM OpenAI server for CPU-only end-to-end validation |
| CI `docker` job | Builds `Dockerfile.gateway`, validates compose config, boots the container and checks `/health` — **PASS run 52683832953 (22 s)** = AC-3.6 evidence |
| compose change | `gateway-keys` named volume + writable `/etc/gateway` in the image — key store persists and works as non-root |
| gateway fix | `KeyStore` reloads when the file changes on disk: CLI-created keys are picked up by a running gateway **without restart** (found by local E2E run; regression test added — 36 tests pass) |

**Local end-to-end validation (CPU sandbox, 2026-12-29; script validation only — NOT GPU evidence):**
fake vLLM (`tools/fake_vllm.py`, :8000) + real gateway (:8001): `smoke.py` **9/9 checks passed**
(health, ready, models, chat non-stream, `/v1/completions`, streaming SSE+`[DONE]`, 401, 400, 429+Retry-After);
`overhead.py` gateway median 14.57 ms vs direct 11.44 ms → **3.13 ms median proxy-hop delta** (n=15, local CPU —
production numbers must be measured on the GPU pod per RUNBOOK §4).

## 9. Execution outcome (2026-12-30)

1. ✅ Pod created and bootstrapped (RTX A5000, Community; gateway on :8002 — 8001 is held by RunPod's port agent).
2. ✅ Smoke **9/9 on the real pod** (AC-1.4 closed; live 429 + Retry-After); overhead **7.72 ms** median (n=20); GPU 19.7/24.6 GiB.
3. ✅ Results transcribed into `benchmarks/results/phase3-report.md`; AC-1.4 → PASS; AC-3.7 stays NOT TESTED (no DinD — native stack validated instead).
4. ✅ **Graceful shutdown (AC-2.8) validated on the real pod:** SIGTERM during a live 256-token stream → stream drained to completion (`[DONE]`), clean shutdown logs, restarted gateway `/health` ok.
5. ✅ **Cost: $0.41 actual spend** (operator-reported) vs the $10 cap — 96% under budget. Pod stopped (volume kept). Optional leftover only: external proxy-URL 401/200 test (needs port 8002 exposed in the template) — deferrable to the Phase 4/5 session.

