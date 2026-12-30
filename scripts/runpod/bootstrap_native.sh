#!/usr/bin/env bash
# RunPod bootstrap - Option B (native vLLM + native gateway in ONE pod).
# RunPod pods do not support Docker-in-Docker, so the compose stack is not
# used there; this script reproduces the same topology natively:
#   vLLM :8000 (localhost only)  <-  gateway :8001 (exposed via RunPod proxy)
#
# Prereq: pod env var HUGGING_FACE_HUB_TOKEN (set in the RunPod console).
# Everything is installed into /workspace (the persistent volume).
set -euo pipefail

: "${HUGGING_FACE_HUB_TOKEN:?Set HUGGING_FACE_HUB_TOKEN as a pod env var in the RunPod console - never paste it in chat}"

REPO_URL="${REPO_URL:-https://github.com/emmanuelmassawe/production-vllm.git}"
BRANCH="${BRANCH:-main}"
WORKDIR="${WORKDIR:-/workspace/production-vllm}"
VENV="${VENV:-/workspace/gateway-venv}"
MODEL="${MODEL:-Qwen/Qwen2.5-7B-Instruct-AWQ}"
VLLM_PORT="${VLLM_PORT:-8000}"
GATEWAY_PORT="${GATEWAY_PORT:-8001}"

echo "== 1/7 GPU check =="
nvidia-smi

echo "== 2/7 Python venv on the volume =="
if ! python3 -m venv --help >/dev/null 2>&1; then
  apt-get update -qq && apt-get install -y -qq python3-venv >/dev/null
fi
python3 -m venv "$VENV"
PIP="$VENV/bin/pip"

echo "== 3/7 Installing vllm==0.36.0 (a few minutes; same pin validated in Phase 1) =="
"$PIP" install --no-cache-dir "vllm==0.36.0"
"$VENV/bin/python" -c "import vllm; print('vllm', vllm.__version__)"

echo "== 4/7 Starting vLLM (Phase 1-validated flags) =="
if ! curl -fsS "http://127.0.0.1:${VLLM_PORT}/health" >/dev/null 2>&1; then
  nohup "$VENV/bin/vllm" serve "$MODEL" \
    --quantization awq --served-model-name qwen2.5-7b-instruct \
    --host 0.0.0.0 --port "$VLLM_PORT" \
    --gpu-memory-utilization 0.85 --max-model-len 8192 --max-num-seqs 8 \
    --enable-prefix-caching --disable-log-requests \
    > /workspace/vllm.log 2>&1 &
  echo $! > /workspace/vllm.pid
  echo "vllm pid $(cat /workspace/vllm.pid); log: /workspace/vllm.log"
else
  echo "vLLM already healthy on :${VLLM_PORT}"
fi

echo "== 5/7 Repo + gateway =="
if [ -d "$WORKDIR/.git" ]; then
  git -C "$WORKDIR" fetch origin "$BRANCH"
  git -C "$WORKDIR" checkout "$BRANCH"
  git -C "$WORKDIR" pull --ff-only origin "$BRANCH"
else
  git clone --branch "$BRANCH" "$REPO_URL" "$WORKDIR"
fi
cd "$WORKDIR"
"$PIP" install -q -r apps/gateway/requirements.txt
"$PIP" install -q -e apps/gateway

cat > /workspace/gateway.env <<EOF
export GATEWAY_VLLM_BASE_URL=http://127.0.0.1:${VLLM_PORT}
export GATEWAY_HOST=0.0.0.0
export GATEWAY_PORT=${GATEWAY_PORT}
export GATEWAY_ENV=production
export GATEWAY_API_KEY_STORE=/workspace/gateway-keys.json
EOF

set -a; . /workspace/gateway.env; set +a
nohup "$VENV/bin/gateway" > /workspace/gateway.log 2>&1 &
echo $! > /workspace/gateway.pid
echo "gateway pid $(cat /workspace/gateway.pid); log: /workspace/gateway.log"

echo "== 6/7 Keys (secrets are shown ONCE - copy them now, do not commit) =="
ADMIN=$("$VENV/bin/gateway-keys" create --name phase3-admin | grep '^vllm_live_' | head -1)
PROBE=$("$VENV/bin/gateway-keys" create --name phase3-probe --rpm 2 | grep '^vllm_live_' | head -1)
echo "ADMIN_KEY: $ADMIN"
echo "PROBE_KEY (rpm=2, for the 429 test): $PROBE"

echo "== 7/7 Waiting for /ready (first model load can take ~2-4 min) =="
ready=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${GATEWAY_PORT}/ready" >/dev/null 2>&1; then ready=1; echo "READY"; break; fi
  sleep 10
done
[ "$ready" -eq 1 ] || { echo "NOT READY - check: tail /workspace/vllm.log /workspace/gateway.log"; exit 1; }
curl -fsS "http://127.0.0.1:${GATEWAY_PORT}/health"; echo
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv

echo "== Evidence: smoke + overhead =="
mkdir -p /workspace/results
"$VENV/bin/python" scripts/runpod/smoke.py \
  --base-url "http://127.0.0.1:${GATEWAY_PORT}" \
  --api-key "$ADMIN" --probe-key "$PROBE" --rate-limit-probe 4 \
  --out /workspace/results/phase3-smoke.json
"$VENV/bin/python" scripts/runpod/overhead.py \
  --gateway "http://127.0.0.1:${GATEWAY_PORT}" \
  --direct "http://127.0.0.1:${VLLM_PORT}" \
  --api-key "$ADMIN" --requests 20 \
  --out /workspace/results/phase3-overhead.json

echo
echo "DONE. Send back to the agent:"
echo "  - /workspace/results/phase3-smoke.json and phase3-overhead.json contents"
echo "  - output of: cat /workspace/results/phase3-smoke.json | head -40"
echo "Next manual step (AC-2.8 graceful shutdown) and the external proxy-URL 401 test: docs/phase3/RUNBOOK.md sections 4-5."
echo "Then STOP the pod (keep the volume)."
