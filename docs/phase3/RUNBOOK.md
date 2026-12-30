# Phase 3 — RunPod Deployment Runbook (operator steps)

Companion to `docs/phase3/README.md` (plan + budget). **Budget guard: stop and
re-confirm with the user if live pricing exceeds the approved cap ($10 indicative
for Phase 3 validation sessions).**

The agent sandbox cannot reach runpod.io, so steps below are executed by the
operator in the RunPod console / pod terminal. The agent records the outputs
into `benchmarks/results/phase3-report.md`.

## 0. Preconditions

- RunPod account funded; RTX 4090 available in the chosen cloud class.
- `HUGGING_FACE_HUB_TOKEN` stored as a **pod secret/env var** (never in chat,
  never committed).
- Decisions recorded: community vs secure cloud; volume retained or terminated.

## 1. Create the pod

| Setting | Value |
|---|---|
| GPU | 1× RTX 4090 (24 GB) |
| vCPU/RAM | ≥ 8 vCPU / ≥ 32 GB |
| Volume | 60 GB mounted at `/workspace` (or pod default) |
| Ports | Expose HTTP port **8001** (RunPod gives you a proxy URL) |
| Image | Option A or B below |

### Option A — Docker-capable pod (compose stack, matches repo assets)

Image: any Ubuntu/Debian template with **Docker + docker compose v2** (e.g.
"docker:dind" style templates or `nvidia/cuda` + Docker installed, privileged
mode). Then open the web terminal / SSH:

```bash
export HUGGING_FACE_HUB_TOKEN=<pod-secret-value>
bash <(curl -fsSL https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/<branch>/scripts/runpod/bootstrap.sh) \
  || { git clone https://github.com/emmanuelmassawe/production-vllm.git ~/production-vllm && \
       cd ~/production-vllm && bash scripts/runpod/bootstrap.sh; }
```

The bootstrap script clones the repo, writes `.env` (token stays on the pod),
builds both images, starts the stack, waits for `/ready`, and creates the first
admin key (`gateway-keys create --name phase3-admin`).

### Option B — native vLLM template (no Docker-in-Docker)

Pod image: `vllm/vllm-openai:v0.36.0` (override entrypoint to a shell). In the
pod terminal:

```bash
export HUGGING_FACE_HUB_TOKEN=<pod-secret-value>

# 1) vLLM with the Phase 1-validated flags (background)
nohup vllm serve Qwen/Qwen2.5-7B-Instruct-AWQ \
  --quantization awq --served-model-name qwen2.5-7b-instruct \
  --host 0.0.0.0 --port 8000 --gpu-memory-utilization 0.85 \
  --max-model-len 8192 --max-num-seqs 8 --enable-prefix-caching \
  --disable-log-requests > /workspace/vllm.log 2>&1 &

# 2) gateway (native python)
git clone https://github.com/emmanuelmassawe/production-vllm.git /workspace/production-vllm
cd /workspace/production-vllm
python3 -m venv /workspace/gateway-venv
/workspace/gateway-venv/bin/pip install -r apps/gateway/requirements.txt
/workspace/gateway-venv/bin/pip install -e apps/gateway
export GATEWAY_VLLM_BASE_URL=http://127.0.0.1:8000 GATEWAY_PORT=8001 \
       GATEWAY_ENV=production GATEWAY_API_KEY_STORE=/workspace/keys.json
/workspace/gateway-venv/bin/gateway-keys create --name phase3-admin   # shown once
nohup /workspace/gateway-venv/bin/gateway > /workspace/gateway.log 2>&1 &
```

## 2. Verify the pod

```bash
curl -s http://127.0.0.1:8001/health     # {"status":"ok"}
curl -s http://127.0.0.1:8001/ready      # {"status":"ready", ...} after model load
nvidia-smi                               # record GPU model + memory used
```

## 3. Create keys

Option A keeps keys in the `gateway-keys` compose volume; Option B in
`/workspace/keys.json` (volume-backed). Create one admin key plus one low-RPM
probe key for the 429 test:

```bash
# Option A:
docker compose -f infrastructure/docker/docker-compose.yml exec gateway \
  gateway-keys create --name phase3-probe --rpm 2
```

Store both secrets outside the repo. The store only contains salted hashes.

## 4. Evidence collection (run from the pod or any machine that can reach the gateway)

```bash
python3 scripts/runpod/smoke.py \
  --base-url http://127.0.0.1:8001 --api-key <ADMIN_KEY> \
  --probe-key <PROBE_KEY_RPM2> --rate-limit-probe 4 \
  --out benchmarks/results/phase3-smoke.json

python3 scripts/runpod/overhead.py \
  --gateway http://127.0.0.1:8001 --direct http://127.0.0.1:8000 \
  --api-key <ADMIN_KEY> --requests 20 \
  --out benchmarks/results/phase3-overhead.json
```

`smoke.py` covers: `/health`, `/ready`, `/v1/models`, non-streaming chat,
**`/v1/completions` (AC-1.4)**, streaming (SSE + `[DONE]`), 401 without key,
400 for non-allowlisted model, 429 + `Retry-After` (AC-2.3).

**Graceful shutdown test (AC-2.8):** start a streaming request in one shell,
then `docker compose ... stop gateway` (Option A) or kill the gateway process
(Option B). Record whether the in-flight response completes cleanly. Then
restart (`up -d` / rerun `gateway`) and confirm `/health` recovers.

Also record: `nvidia-smi` during load, gateway/vLLM logs tail, and the external
RunPod proxy URL responding with 401 without a key.

## 5. Cost control / teardown

```bash
docker compose -f infrastructure/docker/docker-compose.yml down   # keep volumes
# then in RunPod console: Pod -> Stop (keep volume) or Terminate (ask user first)
```

Never leave a pod running unattended. Stopped pods may still incur storage fees
for retained volumes.

## 6. Rollback

- vLLM: `vllm/vllm-openai:v0.35.0` (pre-approved pin) or compose
  `VLLM_VERSION=0.35.0` build arg; volumes unaffected.
- Gateway: previous image tag / `git checkout <previous commit>`; key store is
  external to the image, no key loss.

## 7. Report transcription

Copy the two JSON outputs + observations into
`benchmarks/results/phase3-report.md` using this skeleton:

```markdown
# Phase 3 validation report
- Date / pod type / GPU / cloud class:
- vLLM version + flags:
- smoke.py: X/Y checks passed (list any failures verbatim)
- overhead.py: median gateway X ms vs direct Y ms -> delta Z ms (n=20)
- graceful shutdown: observed behaviour
- cost incurred: $..., session duration
- limitations / deviations from runbook
```
