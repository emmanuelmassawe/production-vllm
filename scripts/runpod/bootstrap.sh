#!/usr/bin/env bash
# RunPod pod bootstrap - Option A (Docker-capable pod, compose stack).
# Runs ON the pod. Prereqs: git, docker compose v2, and HUGGING_FACE_HUB_TOKEN
# exported (pod secret - never commit it or paste it into chat).
set -euo pipefail

: "${HUGGING_FACE_HUB_TOKEN:?Export HUGGING_FACE_HUB_TOKEN first (pod secret)}"
REPO_URL="${REPO_URL:-https://github.com/emmanuelmassawe/production-vllm.git}"
BRANCH="${BRANCH:-main}"
WORKDIR="${WORKDIR:-$HOME/production-vllm}"

cd "$(dirname "$WORKDIR")"
if [ -d "$WORKDIR/.git" ]; then
  git -C "$WORKDIR" fetch origin "$BRANCH"
  git -C "$WORKDIR" checkout "$BRANCH"
  git -C "$WORKDIR" pull --ff-only origin "$BRANCH"
else
  git clone --branch "$BRANCH" "$REPO_URL" "$WORKDIR"
fi
cd "$WORKDIR"

if [ ! -f .env ]; then
  cp .env.example .env
  python3 - <<'PYEOF'
import os
from pathlib import Path

p = Path(".env")
text = p.read_text()
token = os.environ["HUGGING_FACE_HUB_TOKEN"]
text = text.replace("HUGGING_FACE_HUB_TOKEN=", f"HUGGING_FACE_HUB_TOKEN={token}", 1)
p.write_text(text)
print(".env created with HUGGING_FACE_HUB_TOKEN set")
PYEOF
fi

COMPOSE="docker compose -f infrastructure/docker/docker-compose.yml"
$COMPOSE up -d --build

echo "Waiting for gateway /ready (first model load can take a few minutes)..."
ready=0
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8001/ready >/dev/null 2>&1; then
    ready=1
    echo "READY"
    break
  fi
  sleep 10
done
[ "$ready" -eq 1 ] || { echo "Gateway not ready after 10 minutes - check: $COMPOSE logs"; exit 1; }

curl -fsS http://127.0.0.1:8001/health; echo
$COMPOSE ps

echo
echo "Create the admin key (secret is shown once; store it outside the repo):"
$COMPOSE exec gateway gateway-keys create --name phase3-admin
echo
echo "Next: scripts/runpod/smoke.py + scripts/runpod/overhead.py (docs/phase3/RUNBOOK.md section 4)."
