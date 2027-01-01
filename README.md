# 	Production vLLM Inference Platform
<img width="1360" height="716" alt="image" src="https://github.com/user-attachments/assets/47323872-477b-41a8-b5d7-1632dc84ec10" />

<img width="1366" height="643" alt="image" src="https://github.com/user-attachments/assets/a3d992e8-5271-4d95-bb05-18258082a308" />
<img width="1364" height="718" alt="image" src="https://github.com/user-attachments/assets/1eb7f9a9-46e3-4e37-a222-9db280eb4cd1" />
<img width="1362" height="721" alt="image" src="https://github.com/user-attachments/assets/643bb1ff-bc1c-4efb-beeb-75908be13f33" />
<img width="1359" height="723" alt="image" src="https://github.com/user-attachments/assets/be596898-4487-4357-b9e2-f351e10d06eb" />





A production-oriented LLM inference and serving platform: a secure FastAPI
gateway in front of a pinned [vLLM](https://github.com/vllm-project/vllm)
OpenAI-compatible inference engine, with API-key authentication, per-key
rate limiting, streaming, observability, and reproducible benchmarking —
all validated on real GPUs (Phases 0–8, signed off 2026-12-31).

> **Status: Phases 0–8 COMPLETE.** Review: [`docs/phase8/README.md`](docs/phase8/README.md)
> (35 PASS / 0 FAIL / 0 BLOCKED; 3 acknowledged NOT TESTED carried on the
> production-launch checklist). Read [`AGENTS.md`](AGENTS.md) before making changes.

**Live public demo:** https://emmanuelelo-qwen-awq-demo.hf.space

---

## Architecture

### Production path (pod / validated)

```mermaid
flowchart LR
    C["Clients<br/>Bearer vllm_live_* keys"] --> GW["FastAPI Gateway :8002<br/>auth (SHA-256 hashed keys)<br/>per-key RPM/TPM token buckets<br/>model allowlist + validation<br/>streaming · JSON logs · /metrics"]
    GW -->|"internal HTTP :8000"| V["vLLM 0.36.0<br/>Qwen2.5-7B-Instruct-AWQ (INT4)<br/>continuous batching · PagedAttention<br/>gmem 0.94 · mns 8 · prefix caching"]
    V --> GPU[("Single GPU 16–24 GB<br/>compute capability ≥ 7.5")]
    GW -.->|"/metrics scrape"| P["Prometheus 3.17 :9090<br/>9 alert rules"]
    V -.->|"/metrics scrape"| P
    P --> G["Grafana 13.4 :3000<br/>folder Inference Platform<br/>gateway-api + vllm-engine"]
    KS[("Key store JSON<br/>salted hashes only")] --- GW
```

### Public demo path (serverless, scale-to-zero)

```mermaid
flowchart LR
    U["Visitor browser"] --> S["Hugging Face Space<br/>Gradio UI — CPU tier, $0<br/>DEMO-labeled, isolated"]
    S -->|"POST /runsync + OpenAI SSE<br/>demo-scoped API key<br/>(limited to this endpoint)"| RS["RunPod Serverless<br/>runpod/worker-v1-vllm<br/>workers min 0 / max 1"]
    RS -->|"cold start ~78 s<br/>(volume-cached weights)"| VG[("GPU 24 GB<br/>billed per ms while running")]
    RS --- VOL[("Network volume<br/>/runpod-volume/hf-cache<br/>5.6 GB model, reused")]
```

### Program flow (how this was built)

```mermaid
flowchart TD
    P0["Phase 0 — architecture, threat model, ADRs, $10 cap"] --> P1["Phase 1 — Colab T4: TTFT/TPOT measured"]
    P1 --> P2["Phase 2 — gateway + 38 tests + CI"]
    P2 --> P3["Phase 3 — RunPod pod: smoke 9/9, overhead 5.4–7.7 ms"]
    P3 --> P4["Phase 4 — Prometheus + Grafana live (3 targets up)"]
    P4 --> P5["Phase 5 — ramp 1→16; gmem 0.94 ADOPTED (s4 p95 −51%)"]
    P5 --> P6["Phase 6 — drills: auth/revocation/429/upstream-503 (0 failed)"]
    P6 --> P7["Phase 7 — demo LIVE (CPU Space + serverless)"]
    P7 --> P8["Phase 8 — readiness review + operator sign-off"]
```

---

## Quickstart (RunPod pod — the validated path)

**Prereqs:** a RunPod pod with a **single GPU of compute capability ≥ 7.5**
(T4 / RTX 20-30-40 / A5000 / A10 / L4 — **V100 does NOT work with AWQ**),
a 30–60 GB volume, HTTP port **8001** exposed in the template (RunPod's
port agent owns it; the gateway uses 8002), and env var
`HUGGING_FACE_HUB_TOKEN`.

**1. Deploy the stack** (gateway + vLLM + smoke evidence, ~5–8 min):

```bash
curl -fsSL -o /workspace/bootstrap.sh \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/bootstrap_native.sh
bash /workspace/bootstrap.sh
```

Prints ADMIN + PROBE keys **once** (never paste them into chat), runs
smoke 9/9, overhead, and saves evidence to `/workspace/results/`.
Flags used (Phase-5-adopted): `--gpu-memory-utilization 0.94
--max-model-len 8192 --max-num-seqs 8 --enable-prefix-caching
--disable-log-requests`.

**2. Monitoring** (Prometheus + Grafana, live-validated):

```bash
curl -fsSL -o /workspace/start_monitoring.sh \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/start_monitoring.sh
bash /workspace/start_monitoring.sh
```

Validates 3 scrape targets (`up` = 1), lists live `vllm:*` metric names,
starts Grafana (anonymous Viewer) on :3000. Optionally expose HTTP 3000
in the pod template for the dashboards.

**3. Verify:**

```bash
curl http://127.0.0.1:8002/health                 # {"status":"ok"}
curl -s http://127.0.0.1:8002/v1/models -H "Authorization: Bearer $ADMIN_KEY"
```

**4. Stop the session:** RunPod console → **Stop pod** (volume kept —
model cache + evidence JSONs persist). Terminate stale pods to stop
storage billing.

---

## Keys

```bash
set -a; . /workspace/gateway.env; set +a                 # gateway config (no raw keys here)
/root/gateway-venv/bin/gateway-keys create --name my-key             # default rpm=60/tpm=100k
/root/gateway-venv/bin/gateway-keys create --name load-test --rpm 1200 --tpm 500000
/root/gateway-venv/bin/gateway-keys list                             # ids + prefixes only
/root/gateway-venv/bin/gateway-keys revoke <key_id>                  # immediate 401
```

- Keys are shown once and stored **only** as salted SHA-256 hashes.
- Rotate everything: `RESET_KEYS=1 bash /workspace/bootstrap.sh`.
- Load tests / benchmarks need the high-limit overrides — the default
  per-key limiter will throttle them by design (429 + Retry-After).

---

## Benchmarks (Phase 5 suite)

```bash
set -a; . /workspace/gateway.env; set +a
BENCH_KEY=$(/root/gateway-venv/bin/gateway-keys create --name bench --rpm 1200 --tpm 500000 | grep '^vllm_live_' | head -1) && \
ADMIN_API_KEY="$BENCH_KEY" nohup /root/gateway-venv/bin/python \
  /workspace/production-vllm/benchmarks/run_suite.py \
  --base http://127.0.0.1:8002 --model qwen2.5-7b-instruct \
  --tag baseline --out /workspace/results/phase5-bench-baseline.json \
  > /workspace/bench.log 2>&1 &
tail -f /workspace/bench.log        # ~10–20 min; add --quick for a fast run
```

Measures TTFT, TPOT (SSE-chunk estimate), e2e P50/P95/P99, exact-token
throughput (non-streaming s5), `errors_by_kind` per level, GPU avg/peak —
ramp 1→16, deterministic corpus (seed 42, temperature 0). Methodology:
[`docs/benchmarking.md`](docs/benchmarking.md); results:
[`benchmarks/results/phase5-report.md`](benchmarks/results/phase5-report.md).
Tuning protocol: change **one** flag → identical suite → adopt only if p95
(conc ≥ 8) improves ≥ 5% with < 2% errors (seqs16 was REJECTED, gmem094
ADOPTED this way).

---

## Security drills (Phase 6)

```bash
curl -fsSL -o /workspace/production-vllm/scripts/runpod/phase6_drills.py \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/scripts/runpod/phase6_drills.py
set -a; . /workspace/gateway.env; set +a
/root/gateway-venv/bin/python /workspace/production-vllm/scripts/runpod/phase6_drills.py \
  --base http://127.0.0.1:8002 --tag security    # add --allow-destructive for the upstream-down drill
bash /workspace/bootstrap.sh                     # restore after the destructive drill (warm)
```

Covers auth (missing/bad/revoked → 401), oversized prompt (400), model
allowlist (400), CORS deny, rate-limit storm (429 + Retry-After),
upstream-down (structured 503), rollback dry-run, GPU-OOM (accepted in
writing). Evidence → `/workspace/results/phase6-drills-<tag>.json`.

---

## Public demo (serverless + Space)

Full click-by-click: [`infrastructure/runpod-serverless/README.md`](infrastructure/runpod-serverless/README.md).
Summary:

```mermaid
flowchart LR
    A["RunPod → Serverless → Deploy LLM API<br/>model Qwen/Qwen2.5-7B-Instruct-AWQ<br/>24 GB tier · workers 0–1 · idle timeout ↑<br/>env: MODEL_NAME, HF token,<br/>HF_HOME=/runpod-volume/hf-cache,<br/>MAX_MODEL_LEN=8192, MAX_NUM_SEQS=8,<br/>GPU_MEMORY_UTILIZATION=0.94<br/>Download dir: /runpod-volume/hf-cache"] --> B["copy Endpoint ID"]
    B --> C["RunPod → Settings → API Keys<br/>create key scoped to this endpoint"]
    C --> D["HF: New Space → Gradio<br/>add space/app.py + requirements.txt + README.md<br/>Settings → secrets: RUNPOD_ENDPOINT_ID,<br/>RUNPOD_API_KEY"]
    D --> E["https://emmanuelelo-qwen-awq-demo.hf.space"]
```

Cost: Space $0 · endpoint $0 idle · warm request ~$0.0005 · cold start
~$0.02 (once per idle gap). Kill switch: delete the endpoint.

---

## Docker Compose (CI-validated; GPU-host validation pending — AC-3.7)

```bash
cd infrastructure/docker
cp .env.example .env 2>/dev/null || true   # see compose file for required vars
docker compose up -d --build
```

`gateway` is the only published edge (8001); the vLLM service publishes no
ports. Status: images build + compose config validated in CI; a full
compose-up on a Docker-capable GPU host is the last unchecked box
(`docs/phase8/README.md` §2).

---

## Local development (CPU-only, no GPU needed)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r apps/gateway/requirements.txt -r apps/gateway/requirements-dev.txt
pip install -e apps/gateway

python tools/fake_vllm.py --port 8000 &                  # OpenAI-shaped stub upstream
GATEWAY_VLLM_BASE_URL=http://127.0.0.1:8000 \
GATEWAY_PORT=8002 \
GATEWAY_API_KEY_STORE=/tmp/keys.json gateway             # run the gateway

pytest apps/gateway/tests -q                             # 38 tests
ruff check apps/gateway && mypy apps/gateway/src         # lint + types
python tools/secret_scan.py --history                    # CI-equivalent secret scan
python tools/secret_scan.py                              # tracked files only
```

CI runs all of this on every push (GitHub Actions): **Gateway** (ruff,
mypy, pytest, pip-audit), **Docker** (gateway image + compose config),
**Security** (secret scan with full history).

---

## Operations quick reference

| Task | How |
|---|---|
| Rotate all keys | `RESET_KEYS=1 bash /workspace/bootstrap.sh` |
| Revoke one key | `gateway-keys revoke <key_id>` |
| Monitoring restart | `bash /workspace/start_monitoring.sh` (binaries cached on the volume) |
| Engine rollback | `pip install vllm==0.35.0` (dry-run validated) + restart; pin is one line in `bootstrap_native.sh` |
| Stuck port 8002 | `pkill -9 -f gateway; sleep 2; bash /workspace/bootstrap.sh` |
| Engine child holds VRAM | `pkill -9 -f EngineCore` (bootstrap does it automatically) |
| Full troubleshooting | [`docs/troubleshooting.md`](docs/troubleshooting.md) |
| Day-2 runbook | [`docs/operations-runbook.md`](docs/operations-runbook.md) |

---

## Measured performance & cost (A5000 24 GB, real runs)

| Metric | Value | Source |
|---|---|---|
| Smoke | 9/9 × 3 sessions | `/workspace/results/phase3-smoke.json` |
| Proxy-hop overhead | 5.4–7.7 ms median | `phase3-overhead.json` |
| TTFT @ conc 1 | 34–59 ms | Phase 5 suite |
| TPOT | 7.8–8.5 ms (stable across ramp) | Phase 5 suite |
| Aggregate ceiling | ~850 est tok/s (693 exact) at conc 8–16 | Phase 5 suite |
| Config win | long-prompt s4 p95 1647→800 ms (gmem 0.94) | phase5 report |
| Errors | 0 across 528 benchmark requests | suite JSONs |
| Project cost | ≈ **$1.31** of the $10 cap | [`docs/cost-analysis.md`](docs/cost-analysis.md) |

---

## Documentation map

| Topic | Page |
|---|---|
| Requirements, architecture, threat model, ADR decisions, roadmap, acceptance criteria | [`docs/phase0/`](docs/phase0/README.md) |
| Per-phase reports | [`docs/phase2..8/README.md`](docs/phase8/README.md) + RUNBOOK [`docs/phase3/RUNBOOK.md`](docs/phase3/RUNBOOK.md) |
| Deployment | [`docs/deployment.md`](docs/deployment.md) |
| Runbook / troubleshooting | [`docs/operations-runbook.md`](docs/operations-runbook.md) / [`docs/troubleshooting.md`](docs/troubleshooting.md) |
| Cost | [`docs/cost-analysis.md`](docs/cost-analysis.md) |
| Benchmark methodology | [`docs/benchmarking.md`](docs/benchmarking.md) |
| Model evaluation | [`docs/model-evaluation.md`](docs/model-evaluation.md) |
| Security (threat model T1–T10) | [`docs/security.md`](docs/security.md) |
| Architecture decisions | [`docs/adr/`](docs/adr/) |
| Readiness review (sign-off) | [`docs/phase8/README.md`](docs/phase8/README.md) |

## Honesty constraints (agent.md §21)

No fabricated benchmarks or screenshots; no GPU claims without GPU runs; no
scalability/HA claims beyond measured evidence; no paid infrastructure
without approval. Known gaps (compose-on-GPU-host, DCGM, model-quality
evals, in-memory limiter, in-pod TLS) are listed openly in
[`docs/phase8/README.md`](docs/phase8/README.md) §2 with the
production-launch checklist in §3.
MDEOF
wc -c /home/user/production-vllm/README.md
