# Phase 3 — RunPod Deployment Runbook (operator steps)

Companion to `docs/phase3/README.md` (plan). **Budget guard: stop and re-confirm
with the user if live pricing exceeds the approved cap ($10 indicative).**

**Recorded decisions (2026-12-29):** Community Cloud class · 60 GB volume is
**kept between sessions** · the **user is the operator** (the agent sandbox
cannot reach runpod.io) — the user runs steps 1–2 and pastes the outputs from
step 4 back to the agent, who writes `benchmarks/results/phase3-report.md`.

**Topology note:** RunPod pods do not support Docker-in-Docker, so the compose
stack (Option A) is not used on RunPod. The pod runs vLLM and the gateway
natively (Option B) with the same topology: vLLM on localhost:8000, gateway on
:8002 (default; 8001 is held by RunPod's port agent when exposed). Compose/Dockerfile evidence comes from the CI
`docker` job instead.

## 0. Preconditions

- RunPod account funded; `HUGGING_FACE_HUB_TOKEN` ready to paste **only** into
  the RunPod env-var field (never in chat, never committed).

## 1. Create the pod (RunPod console → Pods → Deploy)

| Setting | Value |
|---|---|
| Cloud type | **Community** |
| GPU | 1× RTX 4090 (24 GB) — verify live price (indicative ~$0.30–0.46/h). **Any single NVIDIA GPU ≥ 16 GB works** (AWQ 7B used 11.9 GB on a T4); if a different GPU is used, record it in the report — the D3 production target stays RTX 4090. |
| Template | Any CUDA 12.x template with Python ≥ 3.10 (e.g. RunPod's official PyTorch/CUDA template). Alternative: custom image `vllm/vllm-openai:v0.36.0` with the entrypoint overridden to a shell — then edit `bootstrap_native.sh` to skip its vLLM install step. |
| Volume (disk) | 60 GB, mounted at `/workspace` |
| Ports | Expose **HTTP port 8001** (RunPod's in-pod agent binds it internally; the gateway therefore binds **8002** — override with `GATEWAY_PORT`) |
| Env vars | `HUGGING_FACE_HUB_TOKEN=<token>` |
| Session length | Validate, collect evidence, then **Stop the pod** (volume kept) |

## 2. Run the bootstrap (one command, in the pod's web terminal / SSH)

```bash
export BRANCH=arena/0c1de908-production-vllm   # or main after PR #2 is merged
bash <(curl -fsSL "https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/$BRANCH/scripts/runpod/bootstrap_native.sh")
```

If raw.githubusercontent.com is blocked from the pod:

```bash
git clone --branch "$BRANCH" https://github.com/emmanuelmassawe/production-vllm.git /workspace/production-vllm
bash /workspace/production-vllm/scripts/runpod/bootstrap_native.sh
```

The script: checks GPU → venv on `/workspace` → installs `vllm==0.36.0` →
starts vLLM with the Phase 1-validated flags → clones the repo → installs the
gateway → creates two keys (admin + a `--rpm 2` probe key, **shown once**) →
waits for `/ready` → runs `smoke.py` (9 checks) and `overhead.py` (n=20) →
writes `/workspace/results/phase3-smoke.json` and `phase3-overhead.json`.

## 3. Verify the pod

```bash
nvidia-smi                                   # record GPU + memory used
curl -s http://127.0.0.1:8002/health         # {"status":"ok"}
curl -s http://127.0.0.1:8002/ready          # {"status":"ready", ...}
# External check (from your laptop): the RunPod proxy URL must answer
# 401 for POST /v1/chat/completions without a key, and 200 with it.
```

## 4. Evidence to paste back to the agent

1. `cat /workspace/results/phase3-smoke.json` (full JSON)
2. `cat /workspace/results/phase3-overhead.json` (full JSON)
3. `tail -20 /workspace/gateway.log` and `tail -5 /workspace/vllm.log`
4. **Graceful shutdown (AC-2.8)** — run exactly this and report what you saw:
   ```bash
   ADMIN=<admin-key>
   curl -Ns http://127.0.0.1:8002/v1/chat/completions \
     -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' \
     -d '{"model":"qwen2.5-7b-instruct","messages":[{"role":"user","content":"Write a long story"}],"max_tokens":256,"stream":true}' &
   sleep 2; kill -TERM $(cat /workspace/gateway.pid); sleep 3
   tail -5 /workspace/gateway.log
   # restart the gateway:
   set -a; . /workspace/gateway.env; set +a
   nohup /workspace/gateway-venv/bin/gateway >> /workspace/gateway.log 2>&1 &
   echo $! > /workspace/gateway.pid
   curl -s http://127.0.0.1:8002/health      # must be 200 again
   ```
5. The external proxy-URL 401/200 result and the proxy URL host (no token in it)
6. Pod cost shown by RunPod + session duration
7. `nvidia-smi` output taken while a request was in flight

## 5. Cost control / teardown (volume is KEPT per decision)

- In the RunPod console: **Pod → Stop** (keeps the 60 GB volume; small storage
  fee applies). **Terminate** only destroys the pod itself — confirm with the
  agent before terminating anything.
- Next session: start the pod, re-run step 2 (it reuses the venv + HF cache and
  only pulls new commits).

## 6. Rollback

- vLLM: `0.35.0` is the pre-approved rollback pin — change the `pip install`
  line in `bootstrap_native.sh` and rerun.
- Gateway: `git -C /workspace/production-vllm checkout <previous-commit>` and
  rerun the install + start lines; the key store file is untouched.

## 8. Troubleshooting (learned from the 2026-12-29 A5000 session)

**Symptom: requests to `127.0.0.1:8000/8001` return RunPod's "502 README"
HTML page (with HTTP 200), smoke fails with `JSONDecodeError`, `READY` prints
immediately, GPU shows ~1 MiB used.**
Cause: RunPod pods export `HTTP_PROXY`/`HTTPS_PROXY` env vars that intercept
even localhost HTTP; the proxy answers its README page with status 200, so
naive status-code checks become false positives.
Fix (all in bootstrap v2): `NO_PROXY=localhost,127.0.0.1,0.0.0.0` exported
before curl checks; `trust_env=False` in the gateway's upstream httpx client
and in smoke/overhead clients; readiness requires JSON content, not a bare 200.

**Symptom: pip reports `vllm 0.36.0 requires fastapi[standard]<0.137.0,>=0.133.0,
but you have fastapi 0.170.3`.**
Cause: the first bootstrap version installed vLLM and the gateway into one
venv; the gateway's pinned fastapi replaced vLLM's.
Fix: bootstrap v2 uses **separate venvs** (`/workspace/vllm-venv`,
`/workspace/gateway-venv`). The compose path never had this issue (separate
containers).

**Keys leaked (e.g. pasted into chat)?** Re-run with `RESET_KEYS=1 bash
/workspace/bootstrap.sh` - the old store is removed and fresh keys are issued.

**Symptom: port 8001 "busy" although `pkill -9 -f gateway` runs repeatedly and
no gateway process exists.** Cause: the pod template exposed port 8001, so
RunPod's own in-pod port-forwarding agent listens on it and always answers
curl. Do not fight it - move the gateway:
`GATEWAY_PORT=8002 RESET_KEYS=1 bash /workspace/bootstrap.sh`
(all URLs in gateway.env, smoke and overhead follow `GATEWAY_PORT`). If the
external proxy URL is needed, expose the same port in the pod template.

**GPU compatibility: AWQ requires compute capability ≥ 7.5 (Turing or newer).**
Volta GPUs (Tesla V100, cc 7.0) are NOT usable with the AWQ quantization pin —
vLLM fails at engine-config time with
`The quantization method auto_awq is not supported for the current GPU.
Minimum capability: 75. Current capability: 70.` The bootstrap detects the
dead process and prints this log tail. Valid GPUs: T4, RTX 20/30/40 series,
A5000/A10/L4/A100 (i.e. the "any single GPU ≥ 16 GB" note below the table
must read "≥ 16 GB **and compute capability ≥ 7.5**"). The FP16 unquantized
7B does not fit usefully on a V100-16GB either (~15 GB weights alone).

**Bootstrap crawls or stalls >10 min at the venv/install step.**
Cause: `/workspace` is a RunPod **network volume** — its random-file I/O is
slow, and extracting vLLM's ~30k files there can take 30+ minutes or hang
(observed twice: A5000 and RTX 4000 Ada pods). Fix (bootstrap v2.2 default):
venvs live on the pod's **local disk** (`/root/vllm-venv`,
`/root/gateway-venv`) and reinstall in 2–4 minutes each session; the 5.6 GB
model cache stays on the volume (`HF_HOME=/workspace/hf-cache`) because
sequential writes are fine and it is the thing worth persisting. Override
still possible via `VLLM_VENV`/`GATEWAY_VENV`.

**Grafana /api/search returns 401 Unauthorized.**
Cause 1: the pod-native startup passed provisioning paths but no auth
config (anonymous Viewer existed only in the docker-compose variant).
Cause 2 (after the first fix): `cfg:default.*` only edits the *defaults*
layer, which is overridden by the config file itself — the launch passes
`--config conf/defaults.ini`, whose `[auth.anonymous]` says
`enabled = false` and whose `[paths]` also wins over
`cfg:default.paths.provisioning` (that second loss made /api/search return
`[]` — zero dashboards — after auth was fixed). Working fix (2026-12-31,
A5000 pod): pass everything as env vars on the launch — `GF_PATHS_*`,
`GF_AUTH_ANONYMOUS_ENABLED=true`, `GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer` —
env vars beat the config-file layer and mirror docker-compose exactly.

**start_monitoring.sh aborts at the Prometheus/Grafana tar step.**
Cause: RunPod volumes deny `chown`; running as root, tar tries to restore
the archive's uid (1001 in the Prometheus release tarball) and exits
non-zero after extracting. Fixed (2026-12-31, A5000 pod) with
`--no-same-owner --no-same-permissions` on both tar invocations. Re-download
the script from main and re-run; partial extractions are redone because the
binary-existence checks did not pass.

**Model cache location:** bootstrap v2 sets `HF_HOME=/workspace/hf-cache` so
the 5.6 GB download persists on the kept volume across sessions.

## 9. Monitoring session (Phase 4)

Start the stack, then run `scripts/runpod/start_monitoring.sh` (see
`docs/phase4/README.md` for the full steps). It downloads pinned Prometheus
(v3.17.0) and Grafana (v13.4.1) binaries onto the kept volume, renders the
scrape config from the pod's actual ports, starts both services, and validates
real scrapes. Evidence to send back: `up` query output, `/api/v1/rules`,
gateway metrics sample, and the vLLM metric-name list. Expose HTTP port 3000
to open Grafana (folder: Inference Platform).

## 7. Report transcription

The agent writes `benchmarks/results/phase3-report.md` from the pasted outputs
using: date/pod/GPU/class → vLLM version + flags → smoke X/Y with failures
verbatim → overhead medians + delta → shutdown observation → external URL
result → cost incurred → limitations/deviations.
