# Deployment guide (AC-7.1)

Three deployment paths exist. The **pod-native** path is the fully validated
one (Phases 3/5/6 evidence); the **serverless demo** path is live; the
**Docker Compose** path is CI-validated but not yet exercised on a GPU host
(AC-3.7 documented limitation).

## 1. Pod-native stack (validated — use for validation sessions)

Prereqs: RunPod account, Community GPU pod (compute capability ≥ 7.5 — AWQ
does not run on Volta/V100), 30–60 GB volume, HTTP port 8001 exposed in the
template (held by RunPod's port agent; the gateway uses 8002), env var
`HUGGING_FACE_HUB_TOKEN`.

```
curl -fsSL -o /workspace/bootstrap.sh \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/bootstrap_native.sh
bash /workspace/bootstrap.sh
```

- Installs vLLM 0.36.0 (uv, pod-local venv `/root/vllm-venv`) and the gateway
  (separate venv `/root/gateway-venv` — pinned fastapi conflicts).
- Model cache persists on the volume (`HF_HOME=/workspace/hf-cache`, 5.6 GB).
- vLLM flags (Phase-5-adopted, measured): `--gpu-memory-utilization 0.94
  --max-model-len 8192 --max-num-seqs 8 --enable-prefix-caching
  --disable-log-requests`.
- Gateway on :8002 (never 8001 — RunPod's port agent owns it on every pod).
- Prints ADMIN/PROBE keys once (they are never pasted into chat); smoke 9/9
  + overhead evidence lands in `/workspace/results/`.
- `RESET_KEYS=1` rotates the key store (invalidates old keys).

## 2. Monitoring on the pod (Phase 4-validated)

```
curl -fsSL -o /workspace/start_monitoring.sh \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/start_monitoring.sh
bash /workspace/start_monitoring.sh
```

Prometheus 3.17.0 + Grafana 13.4.1 pod-native; binaries cached on the
volume; validates 3 scrape targets and lists the live `vllm:*` names.
Grafana port 3000 optionally exposed in the template.

## 3. Serverless public demo (Phase 7-live)

RunPod Serverless endpoint running the community `runpod/worker-v1-vllm`
template (workers min 0 / max 1, scale-to-zero) + Hugging Face CPU Space
(`space/` in this repo) — full click-by-click:
`infrastructure/runpod-serverless/README.md`. Demo-scoped API key limited
to the single endpoint; zero in-Space GPU.

## 4. Docker Compose (CI-validated; AC-3.7 pending a Docker-capable host)

`infrastructure/docker/docker-compose.yml` builds the gateway image and runs
vLLM with no published engine ports; compose config validated in CI
(`infrastructure/docker/Dockerfile.gateway`, `Dockerfile.vllm`). Production
multi-tenant deployment (D3 target: RTX 4090 24 GB host) must add TLS
termination and the Redis-backed rate limiter (see `docs/security.md`).

## Post-deploy verification (every session)

1. `curl http://127.0.0.1:8002/health` → `{"status":"ok"}`.
2. `curl http://127.0.0.1:8002/v1/models -H "Authorization: Bearer $KEY"`
   → allowlist `qwen2.5-7b-instruct`.
3. One streaming chat completion → SSE chunks + `[DONE]`.
4. `bash /workspace/start_monitoring.sh` → `up` shows 3 targets = 1.
