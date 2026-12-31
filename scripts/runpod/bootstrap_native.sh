#!/usr/bin/env bash
# RunPod bootstrap v2.1 - Option B (native vLLM + native gateway in ONE pod).
# RunPod pods do not support Docker-in-Docker, so the compose stack is not
# used there; this script reproduces the same topology natively:
#   vLLM :8000 (localhost only)  <-  gateway :8001 (exposed via RunPod proxy)
#
# v2 fixes (after the 2026-12-29 A5000 session):
#   1. SEPARATE venvs for vLLM and the gateway (conflicting fastapi pins).
#   2. NO_PROXY for localhost + trust_env=False everywhere: RunPod pods set
#      HTTP(S)_PROXY that intercept even 127.0.0.1 and answer a "502 README"
#      page WITH HTTP 200 (false READY, JSONDecodeError).
#   3. Strict readiness: JSON content required, never a bare 200.
#   4. HF_HOME on the persistent volume (model survives restarts).
#   5. RESET_KEYS=1 recreates the API-key store.
# v2.1 fixes (same session):
#   6. Gateway stopped with SIGKILL + port-freedom wait: uvicorn on SIGTERM
#      waits for proxy keep-alive connections and hangs -> EADDRINUSE.
#   7. Warm vLLM reuse: if vLLM already serves the model, its process AND its
#      venv are left untouched (no reinstall, no reload) - saves minutes.
#
# Prereq: HUGGING_FACE_HUB_TOKEN pod env var (optional for this public model,
# recommended to avoid HF rate limits). Never paste it into chat.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/emmanuelmassawe/production-vllm.git}"
BRANCH="${BRANCH:-main}"
WORKDIR="${WORKDIR:-/workspace/production-vllm}"
# venvs live on the pod's LOCAL disk: /workspace is a RunPod network volume
# whose random-file I/O is slow enough that extracting vLLM's ~30k files can
# take 30+ minutes or stall. Local-disk venvs reinstall in 2-4 minutes each
# session; the expensive thing worth persisting (the 5.6 GB model cache)
# stays on the volume via HF_HOME below.
VLLM_VENV="${VLLM_VENV:-/root/vllm-venv}"
GATEWAY_VENV="${GATEWAY_VENV:-/root/gateway-venv}"
MODEL="${MODEL:-Qwen/Qwen2.5-7B-Instruct-AWQ}"
MODEL_ID="${MODEL_ID:-qwen2.5-7b-instruct}"
VLLM_PORT="${VLLM_PORT:-8000}"
# Default 8002: RunPod's in-pod port agent listens on 8001 whenever the pod
# template exposes it (curl always succeeds, processes cannot be killed), so
# the gateway binds 8002. Override freely on non-RunPod hosts.
GATEWAY_PORT="${GATEWAY_PORT:-8002}"
HF_HOME_DIR="${HF_HOME_DIR:-/workspace/hf-cache}"

echo "== 0/8 Localhost bypass FIRST (RunPod proxy must never see 127.0.0.1) =="
export NO_PROXY="localhost,127.0.0.1,0.0.0.0"
export no_proxy="localhost,127.0.0.1,0.0.0.0"
env | grep -i proxy || echo "(no proxy env vars)"

echo "== 1/8 Stopping leftovers / keeping a warm vLLM =="
# Gateway: stop HARD. uvicorn on SIGTERM waits for keep-alive connections
# (RunPod proxy holds some) and can hang past any short sleep -> EADDRINUSE.
pkill -f "bin/gateway" 2>/dev/null || true
sleep 1
pkill -9 -f "bin/gateway" 2>/dev/null || true
# vLLM: keep the warm process if it already serves the model; otherwise stop it.
VLLM_WARM=0
if curl -fsS "http://127.0.0.1:${VLLM_PORT}/v1/models" 2>/dev/null | grep -q "$MODEL_ID"; then
  VLLM_WARM=1
  echo "vLLM already serving - keeping the warm process (no reinstall, no reload)"
else
  pkill -f "vllm serve" 2>/dev/null || true
  sleep 2
  pkill -9 -f "vllm serve" 2>/dev/null || true
  # The engine child renames itself (setproctitle "VLLM::EngineCore") and
  # survives a "vllm serve" pkill, holding VRAM and the port - kill it too.
  pkill -9 -f "VLLM::EngineCore" 2>/dev/null || true
  pkill -9 -f EngineCore 2>/dev/null || true
fi
# Wait until the gateway port actually refuses connections (max ~30 s).
port_free=0
for _ in $(seq 1 15); do
  if curl -s --max-time 2 "http://127.0.0.1:${GATEWAY_PORT}/health" >/dev/null 2>&1; then
    echo "port ${GATEWAY_PORT} still busy - killing again..."
    pkill -9 -f "bin/gateway" 2>/dev/null || true
    sleep 2
  else
    port_free=1
    break
  fi
done
[ "$port_free" -eq 1 ] || { echo "port ${GATEWAY_PORT} is still in use - run: pkill -9 -f gateway; sleep 2; then re-run this script"; exit 1; }
echo "done"

echo "== 2/8 GPU check =="
nvidia-smi

if [ -z "${HUGGING_FACE_HUB_TOKEN:-}" ]; then
  echo "NOTE: HUGGING_FACE_HUB_TOKEN is not set. The model is public, so the"
  echo "download can still work, but HF rate limits may interrupt it."
fi

echo "== 3/8 venvs (SEPARATE: vLLM and gateway have conflicting fastapi pins) =="
if [ "$VLLM_WARM" -eq 1 ]; then
  echo "keeping existing $VLLM_VENV (in use by the warm vLLM process)"
else
  rm -rf "$VLLM_VENV"
  python3 -m venv "$VLLM_VENV"
fi
rm -rf "$GATEWAY_VENV"
python3 -m venv "$GATEWAY_VENV"

echo "== 4/8 Installing vllm==0.36.0 (skipped when warm) =="
if [ "$VLLM_WARM" -eq 1 ]; then
  echo "skipped - warm vLLM already provides the server"
else
  # No -q: this is the longest step; show progress.
  # uv (from PyPI) is a Rust installer with parallel downloads and fast
  # extraction: on low-vCPU pods it cuts the vLLM install from 15+ minutes
  # (pip, single-threaded unzip of multi-GB wheels) to a few minutes.
  # Fall back to plain pip if uv cannot be installed or fails.
  "$VLLM_VENV/bin/pip" install --no-cache-dir uv >/dev/null 2>&1 \
    && UV_LINK_MODE=copy "$VLLM_VENV/bin/uv" pip install --python "$VLLM_VENV/bin/python" "vllm==0.36.0" \
    || "$VLLM_VENV/bin/pip" install --no-cache-dir "vllm==0.36.0"
  "$VLLM_VENV/bin/python" -c "import vllm; print('vllm', vllm.__version__)"
fi

echo "== 5/8 Repo + gateway into its own venv =="
if [ -d "$WORKDIR/.git" ]; then
  git -C "$WORKDIR" fetch origin "$BRANCH"
  git -C "$WORKDIR" checkout "$BRANCH"
  # reset --hard instead of pull: the session repo must mirror the branch
  # exactly, and an untracked file that shadows an incoming tracked file
  # (e.g. run_suite.py fetched by curl earlier) aborts pull --ff-only.
  git -C "$WORKDIR" reset --hard "origin/$BRANCH"
else
  git clone --branch "$BRANCH" "$REPO_URL" "$WORKDIR"
fi
cd "$WORKDIR"
"$GATEWAY_VENV/bin/pip" install -q -r apps/gateway/requirements.txt
"$GATEWAY_VENV/bin/pip" install -q -e apps/gateway

echo "== 6/8 Starting vLLM (Phase 1-validated flags; skipped when warm) =="
export HF_HOME="$HF_HOME_DIR"
if [ "$VLLM_WARM" -eq 1 ]; then
  echo "skipped - already serving"
elif curl -fsS "http://127.0.0.1:${VLLM_PORT}/v1/models" 2>/dev/null | grep -q "$MODEL_ID"; then
  echo "vLLM came up during setup - reusing it"
else
  nohup "$VLLM_VENV/bin/vllm" serve "$MODEL" \
    --quantization awq --served-model-name "$MODEL_ID" \
    --host 0.0.0.0 --port "$VLLM_PORT" \
    --gpu-memory-utilization 0.85 --max-model-len 8192 --max-num-seqs 8 \
    --enable-prefix-caching --disable-log-requests \
    > /workspace/vllm.log 2>&1 &
  echo $! > /workspace/vllm.pid
  echo "vllm pid $(cat /workspace/vllm.pid); log: /workspace/vllm.log"
fi

echo "Waiting for vLLM /v1/models to list $MODEL_ID (first boot: download 5.6 GB + load; up to 20 min)..."
vllm_ok=0
for _ in $(seq 1 120); do
  if curl -fsS "http://127.0.0.1:${VLLM_PORT}/v1/models" 2>/dev/null | grep -q "$MODEL_ID"; then
    vllm_ok=1
    echo "vLLM READY"
    break
  fi
  if [ -f /workspace/vllm.pid ] && ! kill -0 "$(cat /workspace/vllm.pid)" 2>/dev/null; then
    echo "vLLM process died - last 40 log lines:"
    tail -40 /workspace/vllm.log
    exit 1
  fi
  sleep 10
done
[ "$vllm_ok" -eq 1 ] || { echo "vLLM not ready after 20 min - tail of log:"; tail -40 /workspace/vllm.log; exit 1; }

cat > /workspace/gateway.env <<EOF
export GATEWAY_VLLM_BASE_URL=http://127.0.0.1:${VLLM_PORT}
export GATEWAY_HOST=0.0.0.0
export GATEWAY_PORT=${GATEWAY_PORT}
export GATEWAY_ENV=production
export GATEWAY_API_KEY_STORE=/workspace/gateway-keys.json
export NO_PROXY="localhost,127.0.0.1,0.0.0.0"
export no_proxy="localhost,127.0.0.1,0.0.0.0"
EOF

set -a; . /workspace/gateway.env; set +a
nohup "$GATEWAY_VENV/bin/gateway" > /workspace/gateway.log 2>&1 &
echo $! > /workspace/gateway.pid
echo "gateway pid $(cat /workspace/gateway.pid); log: /workspace/gateway.log"

gateway_ok=0
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${GATEWAY_PORT}/health" 2>/dev/null | grep -q '"status":"ok"'; then
    gateway_ok=1
    echo "gateway READY"
    break
  fi
  if [ -f /workspace/gateway.pid ] && ! kill -0 "$(cat /workspace/gateway.pid)" 2>/dev/null; then
    break
  fi
  sleep 2
done
[ "$gateway_ok" -eq 1 ] || {
  echo "gateway not ready - tail:"
  tail -20 /workspace/gateway.log
  echo "if it says 'address already in use', run: pkill -9 -f gateway; sleep 2; bash $0"
  exit 1
}
curl -fsS "http://127.0.0.1:${GATEWAY_PORT}/health"; echo

echo "== 7/8 Keys =="
if [ "${RESET_KEYS:-0}" = "1" ] && [ -f /workspace/gateway-keys.json ]; then
  rm -f /workspace/gateway-keys.json
  echo "(RESET_KEYS=1 - old key store removed; old keys no longer work)"
fi
ADMIN=""
PROBE=""
if [ ! -f /workspace/gateway-keys.json ] || ! grep -q '"keys"' /workspace/gateway-keys.json 2>/dev/null; then
  ADMIN=$("$GATEWAY_VENV/bin/gateway-keys" create --name phase3-admin | grep '^vllm_live_' | head -1)
  PROBE=$("$GATEWAY_VENV/bin/gateway-keys" create --name phase3-probe --rpm 2 | grep '^vllm_live_' | head -1)
  echo "ADMIN_KEY: $ADMIN"
  echo "PROBE_KEY (rpm=2, for the 429 test): $PROBE"
else
  echo "Key store already exists - creating run-specific keys (old ones stay valid)."
  ADMIN=$("$GATEWAY_VENV/bin/gateway-keys" create --name phase3-rerun-admin | grep '^vllm_live_' | head -1)
  PROBE=$("$GATEWAY_VENV/bin/gateway-keys" create --name phase3-rerun-probe --rpm 2 | grep '^vllm_live_' | head -1)
  echo "ADMIN_KEY: $ADMIN"
  echo "PROBE_KEY (rpm=2, for the 429 test): $PROBE"
fi

echo "== 8/8 Evidence: smoke + overhead =="
mkdir -p /workspace/results
"$GATEWAY_VENV/bin/python" scripts/runpod/smoke.py \
  --base-url "http://127.0.0.1:${GATEWAY_PORT}" \
  --api-key "$ADMIN" --probe-key "$PROBE" --rate-limit-probe "${RATE_LIMIT_PROBE:-4}" \
  --out /workspace/results/phase3-smoke.json || true
"$GATEWAY_VENV/bin/python" scripts/runpod/overhead.py \
  --gateway "http://127.0.0.1:${GATEWAY_PORT}" \
  --direct "http://127.0.0.1:${VLLM_PORT}" \
  --api-key "$ADMIN" --requests 20 \
  --out /workspace/results/phase3-overhead.json || true

nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv

echo
echo "DONE. Send back to the agent:"
echo "  cat /workspace/results/phase3-smoke.json"
echo "  cat /workspace/results/phase3-overhead.json"
echo "  tail -20 /workspace/gateway.log && tail -5 /workspace/vllm.log"
echo "Then: graceful-shutdown test (docs/phase3/RUNBOOK.md section 4) and STOP the pod (keep the volume)."
