# 04 — Technology Decisions (ADRs)

Lightweight ADRs. Full ADR files will live in `docs/adr/` once a decision is
implemented; this document records the Phase 0 proposals.

## ADR-001 — Inference engine: vLLM (selected)

- **Context:** need high-throughput, low-latency LLM serving with continuous
  batching and KV cache management.
- **Alternatives:** TensorRT-LLM, text-generation-inference (TGI), Ollama,
  llama.cpp server, SGLang, naive HF `transformers` generate loop.
- **Decision:** vLLM `0.36.0`, OpenAI-compatible server.
- **Reasons:** PagedAttention + continuous batching are first-class; OpenAI API
  compatibility reduces client friction; strong Prometheus metrics; active
  development; Python ecosystem fits the gateway.
- **Trade-offs:** heavy dependency footprint (torch 2.14.0); very new release
  line; GPU-only for real workloads.
- **Rollback:** pin `0.35.0` (released 2026-12-08) if 0.36.0 shows instability.
- **Status:** **validated (Phase 1, 2026-12-29)** — vLLM 0.36.0 installed and
  served Qwen2.5-7B-Instruct-AWQ on a Colab T4 (sm_75) with CUDA 13.0. Rollback
  not needed so far. See `benchmarks/results/phase1-validation-report.md`.

## ADR-002 — Gateway: FastAPI + Pydantic v2 + httpx (selected)

- **Context:** need auth, validation, rate limiting, SSE streaming, metrics.
- **Alternatives:** Nginx/OpenResty + Lua, Go gateway, Envoy ext_authz, Flask,
  raw ASGI.
- **Decision:** FastAPI async service in Python.
- **Reasons:** same language as the platform; first-class async SSE proxying;
  Pydantic validation; `prometheus-client` integration; testable with ASGI
  transport without a network.
- **Trade-offs:** Python GIL limits CPU-bound work (not a concern for a proxy);
  adds a hop.
- **Status:** proposed.

## ADR-003 — API keys: salted SHA-256 hash store (selected)

- **Context:** need revocable, non-recoverable key storage without a database.
- **Alternatives:** plaintext keys, HMAC only, bcrypt/argon2, DB-backed keys.
- **Decision:** `sha256(salt || key)` per key, random 16-byte salt, key prefix
  (`key_id`) for lookup, constant-time comparison. Store JSON (or file) with
  metadata: name, created, expires, scopes, limits, enabled.
- **Reasons:** API keys are high-entropy, so a fast salted hash is appropriate
  (bcrypt adds cost without benefit here); no DB needed for the first version;
  supports revocation and expiry.
- **Trade-offs:** file-based store is single-replica; rotation tooling required;
  no per-key audit history yet.
- **Security:** keys are shown once at issuance; never logged.
- **Status:** proposed.

## ADR-004 — Rate limiting: in-memory token bucket (selected, scoped)

- **Context:** protect the GPU from abuse and control cost.
- **Alternatives:** Redis-backed sliding window, Nginx `limit_req`, cloud WAF.
- **Decision:** in-memory token bucket per key (RPM + estimated TPM) and global
  concurrency semaphore.
- **Reasons:** zero extra infrastructure; sufficient for a single gateway replica;
  deterministic and testable.
- **Trade-offs:** not shared across replicas; on restart counters reset.
  **Documented path:** replace with Redis if horizontal scale is approved.
- **Status:** proposed.

## ADR-005 — Packaging: Docker + Docker Compose, single node (selected)

- **Context:** reproducible GPU deployment.
- **Alternatives:** Kubernetes, bare-metal scripts, RunPod serverless, Modal.
- **Decision:** Docker images (gateway, vLLM) + Compose for single-node; RunPod
  pod as the host. Kubernetes explicitly deferred.
- **Reasons:** matches the scale and team size; GPU passthrough is simple;
  Compose is enough for gateway + vLLM + monitoring.
- **Trade-offs:** no autoscaling, no rolling upgrades; single point of failure.
- **Status:** proposed.

## ADR-006 — Monitoring: Prometheus + Grafana + DCGM (selected)

- **Context:** need real API, LLM, GPU, and infrastructure metrics.
- **Alternatives:** Datadog, cloud managed Prometheus, custom logging only.
- **Decision:** Prometheus scraping gateway `/metrics`, vLLM `/metrics`,
  `dcgm-exporter`, `node_exporter`; Grafana dashboards provisioned from JSON.
- **Reasons:** no per-seat cost; works on-prem/RunPod; vendor-neutral; vLLM
  exposes TTFT/TPOT/queue metrics natively.
- **Trade-offs:** self-hosted operational burden; retention sizing required.
- **Status:** proposed.

## ADR-007 — Model & quantization strategy (proposal; Phase 1 decides)

Candidate matrix (quality vs memory vs speed; all require Phase 1 measurement):

| Model | Class | Precision | Approx. GPU mem | Notes |
|---|---|---|---|---|
| Qwen2.5-7B-Instruct | 7B | AWQ INT4 | ~4.5–5 GB | good quality/size; fits T4 16 GB |
| Qwen2.5-3B-Instruct | 3B | bf16 | ~6–7 GB | fits T4 easily; lower capability |
| Llama-3.2-3B-Instruct | 3B | bf16 | ~6–7 GB | strong small model; license check |
| Llama-3.1-8B-Instruct | 8B | FP8/AWQ | ~8–9 GB | needs ≥24 GB for bf16; 4090/A100 target |
| Qwen2.5-7B-Instruct | 7B | bf16 | ~15 GB | too tight for T4 with KV cache; L4/A100 only |

- **Decision (proposed):** Phase 1 validates **Qwen2.5-7B-Instruct AWQ** on a
  Colab T4. Production candidate is the same model class on an RTX 4090 (AWQ) or
  A100 80 GB (FP8/bf16), decided by Phase 5 measurements.
- **Reasons:** 7B is the smallest class that demonstrates real capability; AWQ
  fits the validation GPU with room for KV cache; INT4 quality loss is measurable
  and documented.
- **Trade-offs:** quantization adds build/complexity; bf16 is preferable for
  quality where memory allows.
- **Licensing:** verify each model's license before production use (Qwen is
  permissive; Llama has acceptable-use terms).
- **Status:** **validated for the 7B class (Phase 1, 2026-12-29)** —
  `Qwen/Qwen2.5-7B-Instruct-AWQ` (5.58 GB) loaded on a 16 GB T4 at
  `gpu-memory-utilization=0.85`, `max_model_len=8192`, `max_num_seqs=8`, leaving
  ~3.4 GB headroom. Production GPU (RTX 4090 24 GB) is expected to allow more
  concurrency; final tuning in Phase 5.

## ADR-008 — Public demo: separate Hugging Face Space (deferred, isolated)

- **Context:** agent.md requires a public demo distinct from production.
- **Decision:** Phase 7 implements a Space using a ZeroGPU-compatible runtime
  (or a small non-GPU fallback) after evaluating ZeroGPU limits. It must not
  share infrastructure, keys, or model artifacts with the RunPod platform.
- **Trade-offs:** ZeroGPU has runtime/dependency constraints; the demo may use a
  different model size. Clearly labeled as a demo.
- **Status:** deferred to Phase 7; constraints to be evaluated then.

## ADR-009 — Testing stack (selected)

- pytest + pytest-asyncio + respx/ASGI transport (unit/integration, CPU-only);
- Locust or a custom asyncio harness (load);
- custom benchmark scripts with metadata capture (performance);
- `pip-audit`/bandit + container scan in CI (security).
- **Reason:** CPU-only CI can validate all gateway logic; GPU tests are gated and
  explicitly labeled.

## ADR-010 — CI/CD (selected)

- GitHub Actions: lint (`ruff`), format check, type check, unit tests, integration
  tests, security scan, Docker build. No deployment job until approved.
- Environments: test/staging/prod config via env; no secrets in repo.
- **Rollback:** previous image tag redeploy + runbook; documented before first
  deployment.
