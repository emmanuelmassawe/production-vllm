# production-vllm

A production-oriented LLM inference and serving platform: a secure FastAPI
gateway in front of a pinned [vLLM](https://github.com/vllm-project/vllm)
OpenAI-compatible inference engine, with GPU-aware configuration, API-key
authentication, rate limiting, streaming, observability, and reproducible
benchmarking.

> **Status: Phase 0 — architecture proposal. No GPU validation has been performed
> yet.** See [`docs/phase0/`](docs/phase0/README.md) for requirements,
> architecture, technology decisions, threat model, risk assessment, cost
> estimate, roadmap, and acceptance criteria. Read [`AGENTS.md`](AGENTS.md)
> before making changes.

## Why this exists

Teams need to serve LLM inference to internal applications without exposing the
inference engine directly. The business problem is **controlled, measurable,
secure access to LLM capacity**: authenticated API keys, enforced limits,
streaming, and evidence-based performance and cost data.

## Intended architecture (proposal)

```
clients ──HTTPS──► FastAPI gateway ──internal HTTP──► vLLM OpenAI server ──► GPU
                     │ auth, validate,          │ continuous batching,
                     │ rate limit, metrics,     │ PagedAttention, KV cache
                     │ streaming, logging      │
                     ▼
              Prometheus ◄── gateway /metrics, vLLM /metrics, DCGM exporter
                     ▼
                  Grafana
```

## Capabilities (target)

- OpenAI-compatible `POST /v1/chat/completions` and `POST /v1/completions`
  (streaming and non-streaming).
- API-key authentication with hashed key storage, per-key rate limits, request
  IDs, and usage tracking.
- Input constraints: body size, prompt length, output token limits, model
  allowlist, concurrency limits, timeouts.
- Health (`/health`), readiness (`/ready`), and Prometheus metrics (`/metrics`).
- Structured logging and a Grafana dashboard fed by real metrics.
- Reproducible benchmark suite (TTFT, TPOT, P50/P95/P99, throughput, GPU).
- Docker Compose single-node deployment (gateway + vLLM + monitoring), with a
  RunPod deployment path and a separate public demo path.

## Technology stack (proposed, pinned)

| Layer | Choice |
|---|---|
| Inference | vLLM `0.36.0` (OpenAI server, continuous batching, PagedAttention) |
| Gateway | Python 3.11+, FastAPI, Pydantic v2, httpx, `prometheus-client` |
| Auth | Salted SHA-256 hashed API keys, constant-time comparison |
| Packaging | Docker (non-root, pinned base images), Docker Compose |
| Observability | Prometheus, Grafana, DCGM exporter, structured JSON logs |
| Testing | pytest, HTTPX/respx, Locust, custom benchmark harness |
| CI | GitHub Actions (lint, format, types, unit, integration, security, build) |

## Repository layout (proposed)

```
apps/gateway/          FastAPI gateway service (src, tests, Dockerfile)
infrastructure/docker/ vLLM + gateway images, compose
infrastructure/runpod/ RunPod deployment assets
monitoring/            Prometheus + Grafana provisioning and dashboards
benchmarks/            scripts, datasets, results
evaluations/           model evaluation framework
tests/                 integration, security, load tests
docs/                  architecture, security, operations, benchmarks, ADRs
scripts/               operational helper scripts
.github/workflows/     CI
```

## Local development (planned)

CPU-only development is supported for gateway logic against a **fake vLLM
upstream**. Real inference requires an NVIDIA GPU (Phase 1 validation on Colab,
production target RunPod).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e apps/gateway
pytest apps/gateway/tests
```

## Deployment

See `docs/phase0/08-roadmap.md`. **Deployment and paid GPU usage require explicit
user approval** and are gated behind validation phases.

## License

MIT — see [LICENSE](LICENSE).
