# AGENTS.md — production-vllm

This file governs how coding agents work in this repository. It is the contract
between the engineering prompt (`agent.md`) and anyone (human or agent) making
changes here.

## 1. Project Purpose

Build a **production-grade LLM inference and serving platform** powered by vLLM,
exposed to client applications through a secure, OpenAI-compatible API gateway.

The platform must be: reproducible, testable, observable, secure by default, and
operationally documented. It is an **engineering system**, not a demo or tutorial.

Non-goals (do not add without an ADR and explicit approval):

- Chatbot UI as the primary deliverable.
- Kubernetes, Redis, Kafka, or any infrastructure component without a documented,
  measured need.
- Multi-model routing, autoscaling, or distributed inference before the single-node
  platform is validated end to end.
- Unrequested features that increase operational complexity.

## 2. Architecture Boundaries

```
PUBLIC NETWORK                  INTERNAL NETWORK
─────────────                   ────────────────
client app                      vLLM OpenAI server
   │  HTTPS :443                   │  HTTP :8000 (internal only)
   ▼                                ▼
FastAPI GATEWAY  ──────────────►  vLLM engine
  auth / validate                   continuous batching
  rate limit                        PagedAttention / KV cache
  metrics / logging                 GPU
```

Hard rules:

- The **gateway is the only public entry point**. The vLLM admin/OpenAI port must
  never be exposed publicly. Enforce with Docker networks / firewall rules, and
  document it in `docs/security.md`.
- The gateway owns: authentication, request validation, rate limiting, request IDs,
  usage accounting, error normalization, and public metrics.
- The vLLM service owns: inference, KV cache, GPU memory, and its own `/metrics`.
- Gateway → vLLM is a **proxy**, not a reimplementation. Do not parse and rebuild
  inference semantics in the gateway.
- GPU-dependent behavior is owned by the vLLM configuration, not the gateway.

## 3. Coding Standards

- Python **3.11+** (vLLM 0.36.x requires `>=3.11,<3.15`). Type hints on all public
  functions and Pydantic models.
- **Async first** for gateway I/O. No blocking calls (`requests`, `time.sleep`,
  sync file I/O) inside async handlers.
- Use **Pydantic v2** for all request/response/config models.
- Use `structlog` (or stdlib `logging` with a JSON formatter) for **structured
  logs**. Include `request_id`, `key_id`, `model`, `status`, and latency. Never
  log API keys, tokens, or prompt content.
- Configuration comes from environment variables / `.env` via `pydantic-settings`.
  No configuration hardcoded per environment.
- Formatting/linting: `ruff` (format + lint). Type checking: `mypy` (or
  `pyright`) where practical; CI must not be blocked by pre-existing ignores
  added silently — justify any `# type: ignore`.
- Commit messages: conventional commits (`feat:`, `fix:`, `docs:`, `test:`,
  `chore:`, `perf:`). One logical change per commit.

## 4. Security Requirements

- **No secrets in Git.** `.env` is gitignored. Only `.env.example` is committed.
- API keys are **hashed at rest** (salted SHA-256) and compared in constant time.
  Only a non-secret key prefix (`key_id`) is used for lookup.
- Never log, echo, or return API keys, bearer tokens, or raw upstream stack traces.
- Enforce: maximum request body size, maximum prompt length, maximum output tokens,
  request timeouts, rate limits, and concurrency limits.
- Containers run as a **non-root** user; images are built from pinned base images;
  dependencies are pinned and scanned (`pip-audit`, container scan).
- CORS is restricted to an explicit allowlist (default: deny all for an API).
- Security tests (missing/invalid key, oversized body, rate-limit enforcement) are
  part of the test suite and must pass in CI.
- See `docs/security.md` and the threat model in `docs/phase0/05-threat-model.md`.

## 5. Testing Requirements

Layers, all automated:

- **Unit**: validation, auth hashing, rate limiter, token limits, error mapping,
  config loading. Must run CPU-only.
- **Integration**: gateway → (mocked) vLLM. Streaming, timeouts, health/ready,
  error normalization. Must run CPU-only.
- **Contract**: OpenAI-compatible request/response shape for `/v1/chat/completions`
  and `/v1/completions`.
- **Security**: auth failures, oversized requests, rate-limit enforcement.
- **GPU**: model load, real inference, streaming, GPU metrics. **Gated** — runs only
  in a real GPU environment (Colab / RunPod). Never mark these as passed from a
  CPU-only run.
- **Load**: Locust / custom asyncio harness. Results recorded with hardware and
  configuration metadata.

Rules:

- Tests must pass before a phase is reported complete. Do not skip tests to make
  progress look better.
- Use a **fake vLLM upstream** (respx / ASGI transport) for gateway integration
  tests so CI needs no GPU.
- Coverage thresholds are enforced in CI and raised over time.

## 6. Dependency Policies

- **Pin exact versions** in `requirements.txt` / `uv.lock` for services. vLLM is
  pinned to a tested minor (currently `0.36.0`).
- vLLM pulls `torch==2.14.0`, `transformers`, `fastapi`, `prometheus_client`.
  Do not add a conflicting dependency without checking the vLLM constraint set.
- No uncontrolled upgrades. Upgrades are a dedicated change with a changelog entry
  and re-run benchmarks.
- Every dependency must have an engineering justification. Remove unused ones.

## 7. Benchmarking Rules

- **Never fabricate results.** Every number in `benchmarks/results/` must come from
  a recorded run with a command, timestamp, hardware, and config snapshot.
- Record at minimum: GPU model, driver/CUDA, vLLM version, model + revision,
  quantization, `max_model_len`, `gpu_memory_utilization`, `max_num_seqs`,
  dataset, concurrency, output token limit, duration.
- Report: TTFT, TPOT, E2E latency, P50/P95/P99, request throughput, output
  tokens/sec, total tokens/sec, GPU utilization, GPU memory, error rate.
- Distinguish single-request latency from aggregate throughput and saturation.
- Benchmarks are scripts in `benchmarks/scripts/`; results are committed only when
  they are real and reproducible, otherwise referenced from external storage.

## 8. Documentation Rules

- Docs live in `docs/` (`architecture/`, `security/`, `operations/`, `benchmarks/`).
- Significant design decisions get an **ADR** under `docs/adr/`.
- When code changes behavior, update the matching doc in the same change.
- No fake screenshots, dashboards, or benchmark tables. If a dashboard has not
  been observed, say so.

## 9. Deployment Restrictions

- **No deployment and no paid infrastructure usage without explicit user
  approval.** This includes RunPod pods, Colab paid tiers, and cloud GPUs.
- No destructive commands (`rm -rf`, `drop`, `terraform destroy`, force-push)
  without explicit approval.
- Never switch branches to deploy; work only on the session branch and push only
  to it.
- Rollback procedure must be documented before the first deployment.
- Docker images are versioned by git SHA/tag, never `latest` in deployment.

## 10. Definition of Done

A change is done when:

1. Code implements the requirement without bypassing the boundaries above.
2. Unit/integration tests pass locally and in CI.
3. Lint, format, and type checks pass.
4. Security requirements affected by the change are tested.
5. Docs/ADRs are updated.
6. If the change affects inference performance, a benchmark was run (or the
   limitation is explicitly reported as `NOT TESTED`).
7. Changed files, test results, and known limitations are reported to the user.

## 11. Phase Gates

This project runs in gated phases (see `docs/phase0/08-roadmap.md`). After each
gated phase the agent must:

- run the relevant tests,
- report changed files, test results, and limitations,
- **stop and request approval** before starting the next phase.

Do not compress gates. GPU validation and paid deployment are hard gates.
