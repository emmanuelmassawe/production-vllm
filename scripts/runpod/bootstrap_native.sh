#!/usr/bin/env bash
# RunPod bootstrap v2 - Option B (native vLLM + native gateway in ONE pod).
# RunPod pods do not support Docker-in-Docker, so the compose stack is not
# used there; this script reproduces the same topology natively:
#   vLLM :8000 (localhost only)  <-  gateway :8001 (exposed via RunPod proxy)
#
# v2 fixes (after the 2026-12-29 A5000 session):
#   1. SEPARATE venvs for vLLM and the gateway. Sharing one venv made the
#      gateway downgrade fastapi to a version vLLM 0.36.0 does not support
#      (vllm requires fastapi<0.137; gateway pins 0.170.3).
#   2. NO_PROXY for localhost. RunPod pods set HTTP(S)_PROXY env vars that
#      intercept even 127.0.0.1 requests and answer RunPod's "502 README"
#      page WITH HTTP 200, which caused false READY + JSONDecodeError.
#   3. Strict readiness checks: vLLM is up only when /v1/models returns JSON
#      containing the model id; gateway is up only when /health returns the
#      expected JSON (no more trusting bare 200s).
#   4. HF_HOME on the persistent volume so the 5.6 GB model download
#      survives pod restarts.
#   5. RESET_KEYS=1 recreates the API-key store (use it if old keys leaked).
#
# Prereq: pod env var HUGGING_FACE_HUB_TOKEN (optional for this public model,
# recommended to avoid HF rate limits). Never paste it into chat.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/emmanuelmassawe/production-vllm.git}"
BRANCH="${BRANCH:-main}"
WORKDIR="${WORKDIR:-/workspace/production-vllm}"
VLLM_VENV="${VLLM_VENV:-/workspace/vllm-venv}"
GATEWAY_VENV="${GATEWAY_VENV:-/workspace/gateway-venv}"
MODEL="${MODEL:-Qwen/Qwen2.5-7B-Instruct-AWQ}"
MODEL_ID="${MODEL_ID:-qwen2.5-7b-instruct}"
VLLM_PORT="${VLLM_PORT:-8000}"
GATEWAY_PORT="${GATEWAY_PORT:-8001}"
HF_HOME_DIR="${HF_HOME_DIR:-/workspace/hf-cache}"

echo "== 0/8 Proxy env on this pod (for the record) =="
env | grep -i proxy || echo "(no proxy env vars)"

echo "== 1/8 Stopping any leftovers from a previous run =="
for f in /workspace/vllm.pid /workspace/gateway.pid; do
  if [ -f "$f" ]; then
    kill "$(cat "$f")" 2>/dev/null || true
  fi
done
pkill -f "vllm serve" 2>/dev/null || true
sleep 2
echo "done"

echo "== 2/8 GPU check =="
nvidia-smi

if [ -z "${HUGGING_FACE_HUB_TOKEN:-}" ]; then
  echo "NOTE: HUGGING_FACE_HUB_TOKEN is not set. The model is public, so the"
  echo "download can still work, but HF rate limits may interrupt it."
fi

echo "== 3/8 Localhost bypass (RunPod proxy must not intercept 127.0.0.1) =="
export NO_PROXY="localhost,127.0.0.1,0.0.0.0"
export no_proxy="localhost,127.0.0.1,0.0.0.0"

echo "== 4/8 Fresh, SEPARATE venvs (vLLM and gateway have conflicting fastapi pins) =="
rm -rf "$VLLM_VENV" "$GATEWAY_VENV"
python3 -m venv "$VLLM_VENV"
python3 -m venv "$GATEWAY_VENV"

echo "== 5/8 Installing vllm==0.36.0 into its own venv (a few minutes) =="
"$VLLM_VENV/bin/pip" install -q --no-cache-dir "vllm==0.36.0"
"$VLLM_VENV/bin/python" -c "import vllm; print('vllm', vllm.__version__)"

echo "== 6/8 Repo + gateway into its own venv =="
if [ -d "$WORKDIR/.git" ]; then
  git -C "$WORKDIR" fetch origin "$BRANCH"
  git -C "$WORKDIR" checkout "$BRANCH"
  git -C "$WORKDIR" pull --ff-only origin "$BRANCH"
else
  git clone --branch "$BRANCH" "$REPO_URL" "$WORKDIR"
fi
cd "$WORKDIR"
"$GATEWAY_VENV/bin/pip" install -q -r apps/gateway/requirements.txt
"$GATEWAY_VENV/bin/pip" install -q -e apps/gateway

echo "== 7/8 Starting vLLM (Phase 1-validated flags) =="
export HF_HOME="$HF_HOME_DIR"
if ! curl -fsS "http://127.0.0.1:${VLLM_PORT}/v1/models" 2>/dev/null | grep -q "$MODEL_ID"; then
  nohup "$VLLM_VENV/bin/vllm" serve "$MODEL" \
    --quantization awq --served-model-name "$MODEL_ID" \
    --host 0.0.0.0 --port "$VLLM_PORT" \
    --gpu-memory-utilization 0.85 --max-model-len 8192 --max-num-seqs 8 \
    --enable-prefix-caching --disable-log-requests \
    > /workspace/vllm.log 2>&1 &
  echo $! > /workspace/vllm.pid
  echo "vllm pid $(cat /workspace/vllm.pid); log: /workspace/vllm.log"
else
  echo "vLLM already serving on :${VLLM_PORT}"
fi

echo "Waiting for vLLM /v1/models to list $MODEL_ID (download 5.6 GB + load; up to 20 min)..."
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
  sleep 2
done
[ "$gateway_ok" -eq 1 ] || { echo "gateway not ready - tail:"; tail -20 /workspace/gateway.log; exit 1; }
curl -fsS "http://127.0.0.1:${GATEWAY_PORT}/health"; echo

echo "== 8/8 Keys =="
if [ "${RESET_KEYS:-0}" = "1" ] && [ -f /workspace/gateway-keys.json ]; then
  rm -f /workspace/gateway-keys.json
  echo "(RESET_KEYS=1 - old key store removed; old keys no longer work)"
fi
if [ ! -f /workspace/gateway-keys.json ] || ! grep -q '"keys"' /workspace/gateway-keys.json 2>/dev/null; then
  ADMIN=$("$GATEWAY_VENV/bin/gateway-keys" create --name phase3-admin | grep '^vllm_live_' | head -1)
  PROBE=$("$GATEWAY_VENV/bin/gateway-keys" create --name phase3-probe --rpm 2 | grep '^vllm_live_' | head -1)
  echo "ADMIN_KEY: $ADMIN"
  echo "PROBE_KEY (rpm=2, for the 429 test): $PROBE"
else
  echo "Key store already exists - reusing previously created keys."
  echo "(If you lost them, run: RESET_KEYS=1 bash $0  - or create one: $GATEWAY_VENV/bin/gateway-keys create --name extra)"
fi

echo "== Evidence: smoke + overhead =="
mkdir -p /workspace/results
"$GATEWAY_VENV/bin/python" scripts/runpod/smoke.py \
  --base-url "http://127.0.0.1:${GATEWAY_PORT}" \
  --api-key "${ADMIN:-}" --probe-key "${PROBE:-}" --rate-limit-probe "${RATE_LIMIT_PROBE:-4}" \
  --out /workspace/results/phase3-smoke.json || true
"$GATEWAY_VENV/bin/python" scripts/runpod/overhead.py \
  --gateway "http://127.0.0.1:${GATEWAY_PORT}" \
  --direct "http://127.0.0.1:${VLLM_PORT}" \
  --api-key "${ADMIN:-}" --requests 20 \
  --out /workspace/results/phase3-overhead.json || true

nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv

echo
echo "DONE. Send back to the agent:"
echo "  cat /workspace/results/phase3-smoke.json"
echo "  cat /workspace/results/phase3-overhead.json"
echo "  tail -20 /workspace/gateway.log && tail -5 /workspace/vllm.log"
echo "Then: graceful-shutdown test (docs/phase3/RUNBOOK.md section 4) and STOP the pod (keep the volume)."
