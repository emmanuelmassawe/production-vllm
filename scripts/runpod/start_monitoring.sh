#!/usr/bin/env bash
# Phase 4 - start Prometheus + Grafana NATIVELY on the RunPod pod (no Docker).
# Prereq: the inference stack is running (scripts/runpod/bootstrap_native.sh).
# Expose HTTP port 3000 in the pod template to open Grafana from your browser.
#
# Downloads pinned binaries once into /workspace (kept on the volume):
#   prometheus v3.17.0  (github.com/prometheus/prometheus)
#   grafana    v13.4.1  (dl.grafana.com)
set -euo pipefail

WORKDIR="${WORKDIR:-/workspace/production-vllm}"
VLLM_PORT="${VLLM_PORT:-8000}"
GATEWAY_PORT="${GATEWAY_PORT:-8002}"
PROM_VERSION="${PROM_VERSION:-3.17.0}"
GRAFANA_VERSION="${GRAFANA_VERSION:-13.4.1}"
PROM_DIR="/workspace/prometheus-${PROM_VERSION}.linux-amd64"
GRAF_DIR="/workspace/grafana-${GRAFANA_VERSION}"

echo "== 0/6 Localhost bypass (RunPod proxy must not intercept 127.0.0.1) =="
export NO_PROXY="localhost,127.0.0.1,0.0.0.0"
export no_proxy="localhost,127.0.0.1,0.0.0.0"

echo "== 1/6 Sanity: inference stack must be up =="
curl -fsS "http://127.0.0.1:${GATEWAY_PORT}/health" | grep -q '"status":"ok"' || {
  echo "gateway not healthy on :${GATEWAY_PORT} - run bootstrap_native.sh first"; exit 1; }
curl -fsS "http://127.0.0.1:${VLLM_PORT}/v1/models" >/dev/null || {
  echo "vLLM not healthy on :${VLLM_PORT} - run bootstrap_native.sh first"; exit 1; }
echo "inference stack OK (gateway :${GATEWAY_PORT}, vLLM :${VLLM_PORT})"

echo "== 2/6 Prometheus binary =="
if [ ! -x "$PROM_DIR/prometheus" ]; then
  curl -fsSL -o /tmp/prom.tgz "https://github.com/prometheus/prometheus/releases/download/v${PROM_VERSION}/prometheus-${PROM_VERSION}.linux-amd64.tar.gz"
  tar -xzf /tmp/prom.tgz -C /workspace --no-same-owner --no-same-permissions
fi
"$PROM_DIR/prometheus" --version | head -1

echo "== 3/6 Render scrape config for this pod =="
RULES_PATH="$WORKDIR/monitoring/prometheus"
sed -e "s|{{RULES_PATH}}|${RULES_PATH}|" \
    -e "s|{{GATEWAY_TARGET}}|127.0.0.1:${GATEWAY_PORT}|" \
    -e "s|{{VLLM_TARGET}}|127.0.0.1:${VLLM_PORT}|" \
    "$WORKDIR/monitoring/prometheus/prometheus.pod.template.yml" > /workspace/prometheus.yml
grep -E "targets|rule_files" /workspace/prometheus.yml

echo "== 4/6 Grafana binary =="
if [ ! -x "$GRAF_DIR/bin/grafana" ]; then
  curl -fsSL -o /tmp/grafana.tgz "https://dl.grafana.com/oss/release/grafana-${GRAFANA_VERSION}.linux-amd64.tar.gz"
  mkdir -p "$GRAF_DIR"
  tar -xzf /tmp/grafana.tgz -C "$GRAF_DIR" --strip-components=1 --no-same-owner --no-same-permissions
fi
"$GRAF_DIR/bin/grafana" --version || true

echo "== 5/6 Start Prometheus + Grafana =="
pkill -f "prometheus --config" 2>/dev/null || true
pkill -f "grafana server" 2>/dev/null || true
sleep 1
mkdir -p /workspace/grafana-data
nohup "$PROM_DIR/prometheus" \
  --config.file=/workspace/prometheus.yml \
  --storage.tsdb.path=/workspace/prometheus-data \
  --web.listen-address=0.0.0.0:9090 \
  > /workspace/prometheus.log 2>&1 &
echo $! > /workspace/prometheus.pid
echo "prometheus pid $(cat /workspace/prometheus.pid); log: /workspace/prometheus.log"

GF_PATHS_DATA=/workspace/grafana-data \
GF_PATHS_LOGS=/workspace/grafana-data/logs \
GF_PATHS_PLUGINS=/workspace/grafana-data/plugins \
GF_PATHS_PROVISIONING="$WORKDIR/monitoring/grafana/provisioning" \
GF_AUTH_ANONYMOUS_ENABLED=true \
GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer \
nohup "$GRAF_DIR/bin/grafana" server \
  --homepath "$GRAF_DIR" \
  --config "$GRAF_DIR/conf/defaults.ini" \
  > /workspace/grafana.log 2>&1 &
echo $! > /workspace/grafana.pid
echo "grafana pid $(cat /workspace/grafana.pid); log: /workspace/grafana.log"

echo "Waiting for Prometheus to start..."
for _ in $(seq 1 20); do
  curl -fsS http://127.0.0.1:9090/-/ready >/dev/null 2>&1 && break
  sleep 2
done
curl -fsS http://127.0.0.1:9090/-/ready >/dev/null && echo "prometheus READY"

echo "Waiting for Grafana to start..."
for _ in $(seq 1 30); do
  curl -fsS http://127.0.0.1:3000/api/health >/dev/null 2>&1 && break
  sleep 2
done
curl -fsS http://127.0.0.1:3000/api/health >/dev/null 2>&1 \
  && echo "grafana READY" \
  || { echo "grafana NOT ready - last log lines:"; tail -8 /workspace/grafana.log; }

echo "== 6/6 Validate real scrapes (this is the AC-4.x evidence) =="
# scrape_interval is 15s: poll until the first scrape tick has landed,
# otherwise the up query returns an empty result and looks like a failure.
echo "targets (up):"
UP_JSON=""
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
  UP_JSON=$(curl -fsS 'http://127.0.0.1:9090/api/v1/query?query=up' 2>/dev/null || true)
  echo "$UP_JSON" | grep -q '"metric"' && break
  sleep 3
done
if echo "$UP_JSON" | grep -q '"metric"'; then
  echo "$UP_JSON" | head -c 1200; echo
else
  echo "(up not populated yet - check: curl -s 'http://127.0.0.1:9090/api/v1/query?query=up')"
fi

echo
echo "Grafana dashboards provisioned (should list the two titles):"
curl -fsS 'http://127.0.0.1:3000/api/search' 2>/dev/null | head -c 1200; echo

echo
echo "Sample gateway metrics (should be non-empty):"
curl -fsS "http://127.0.0.1:${GATEWAY_PORT}/metrics" | grep -E "^gateway_(requests_total|active_requests)" | head -5

echo
echo "vLLM metric names available on this build (for dashboard queries):"
curl -fsS "http://127.0.0.1:${VLLM_PORT}/metrics" | grep -oE "^vllm:[a-zA-Z_:]+" | sort -u | head -80 || echo "(none found)"

echo
echo "DONE. Evidence to send back to the agent:"
echo "  curl -s 'http://127.0.0.1:9090/api/v1/query?query=up'      (all targets up{...}=1)"
echo "  curl -s 'http://127.0.0.1:9090/api/v1/rules' | head -40     (alert rules loaded)"
echo "  curl -s http://127.0.0.1:${GATEWAY_PORT}/metrics | head -20"
echo "  list of vllm: metric names printed above"
echo "Then: fire a few chat requests (smoke.py) and open Grafana:"
echo "  expose HTTP port 3000 in the pod template -> http://<pod-id>-3000.proxy.runpod.net"
echo "  dashboards: 'Gateway - API Traffic' and 'vLLM - Engine & GPU' (folder: Inference Platform)"
echo "  default login: anonymous Viewer (or admin/admin)"
