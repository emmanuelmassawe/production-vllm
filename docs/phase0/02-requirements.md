# 02 — Requirements

Derived from `agent.md` §§2, 6–15. Each requirement is verifiable and maps to
acceptance evidence in [09-acceptance-criteria.md](09-acceptance-criteria.md).

## 1. Functional requirements

### FR-1 OpenAI-compatible inference
- **FR-1.1** `POST /v1/chat/completions` accepts a valid chat request and returns a
  standards-shaped completion (non-streaming).
- **FR-1.2** The same endpoint supports `stream: true` with Server-Sent Events,
  including the terminal `data: [DONE]` chunk.
- **FR-1.3** `POST /v1/completions` supports text completion, streaming and
  non-streaming.
- **FR-1.4** `GET /v1/models` lists served models.
- **FR-1.5** Requests are proxied to vLLM; the gateway does not reimplement
  inference semantics.

### FR-2 Authentication & authorization
- **FR-2.1** All `/v1/*` endpoints require `Authorization: Bearer <api_key>`.
- **FR-2.2** Missing, malformed, unknown, revoked, and expired keys are rejected
  with a consistent `401` and no distinguishing detail.
- **FR-2.3** Keys are stored only as salted hashes; plaintext keys exist only at
  issuance time.
- **FR-2.4** Health and metrics endpoints are exempt from API-key auth (metrics
  must not be publicly exposed; see network design).

### FR-3 Request validation & resource protection
- **FR-3.1** Request body size is capped (default 1 MiB) → `413`.
- **FR-3.2** Prompt length is capped in characters and estimated tokens → `400`.
- **FR-3.3** `max_tokens` is capped (default 4096) → `400`.
- **FR-3.4** Only models in the configured allowlist are accepted → `400`.
- **FR-3.5** Malformed JSON / schema violations return normalized `400` errors.
- **FR-3.6** Concurrent requests are capped globally and per key → `429` when
  saturated.
- **FR-3.7** Requests have bounded timeouts; streaming has an idle timeout.

### FR-4 Rate limiting & usage
- **FR-4.1** Per-key requests-per-minute and tokens-per-minute limits are enforced
  → `429` with `Retry-After`.
- **FR-4.2** Every request receives a `X-Request-ID`; the ID is logged and
  propagated upstream.
- **FR-4.3** Usage (requests, input/output tokens, latency) is recorded per key for
  the metrics endpoint.

### FR-5 Reliability
- **FR-5.1** `GET /health` reports gateway liveness.
- **FR-5.2** `GET /ready` reports gateway + upstream vLLM readiness (model loaded).
- **FR-5.3** Upstream failure, timeout, and 5xx are normalized to a stable error
  shape; internal details are never leaked.
- **FR-5.4** Graceful shutdown drains in-flight requests and closes upstream
  connections.
- **FR-5.5** GPU exhaustion / model load failure surfaces as `503` with a clear
  reason; the gateway does not retry expensive inference automatically.

### FR-6 Observability
- **FR-6.1** `GET /metrics` exposes Prometheus metrics for request count, status,
  latency, active requests, rate-limit events, and upstream errors.
- **FR-6.2** Structured JSON logs include request ID, key ID, model, status, and
  latency; never keys, tokens, or prompts.
- **FR-6.3** vLLM `/metrics` and GPU metrics (DCGM) are scraped by Prometheus.
- **FR-6.4** Grafana dashboards render API, LLM, GPU, and infrastructure metrics
  from real collected data.

### FR-7 Deployment & operations
- **FR-7.1** Docker images for gateway and vLLM, non-root, pinned base images.
- **FR-7.2** Docker Compose brings up gateway + vLLM + Prometheus + Grafana on a
  single GPU host, with vLLM on an internal network.
- **FR-7.3** RunPod deployment assets and runbook exist; no deployment without
  approval.
- **FR-7.4** Rollback procedure documented and exercised (at least as a runbook
  with a dry-run check).

### FR-8 Benchmarking & evaluation
- **FR-8.1** Reproducible benchmark scripts measure TTFT, TPOT, E2E latency,
  P50/P95/P99, throughput, output tokens/sec, GPU utilization and memory.
- **FR-8.2** Every result records hardware, versions, model revision, quantization,
  inference config, dataset, concurrency, and duration.
- **FR-8.3** Load tests cover short/medium/long prompts, short/long outputs, and
  increasing concurrency.
- **FR-8.4** A basic evaluation framework scores correctness, instruction
  following, JSON validity, latency, and token consumption on a documented
  dataset.

### FR-9 Security
- **FR-9.1** No secrets in Git; environment-based configuration only.
- **FR-9.2** Security tests (missing/invalid key, oversized request, rate-limit
  enforcement, invalid input) pass in CI.
- **FR-9.3** Dependency and container vulnerability scanning in CI.
- **FR-9.4** Threat model maintained; residual risks disclosed.

## 2. Non-functional requirements

| ID | Requirement | Target / note |
|---|---|---|
| NFR-1 | Gateway added latency (proxy overhead) | measure in benchmarks; aim < 5% of E2E at low load |
| NFR-2 | Streaming first-byte overhead | measure; no buffering of the full response |
| NFR-3 | Availability | single-node design; document restart behavior, no HA claim |
| NFR-4 | Time to first token | measured per model/config, not assumed |
| NFR-5 | Configuration | 12-factor, env-based, validated at startup |
| NFR-6 | Portability | Linux + NVIDIA CUDA; Docker; CPU-only tests for gateway |
| NFR-7 | Reproducibility | pinned deps, versioned images, recorded benchmark metadata |
| NFR-8 | Cost | measured cost per 1k output tokens and per request; optimization levers documented |

## 3. Out of scope (explicit)

- Kubernetes and multi-node distributed inference.
- Model training/fine-tuning.
- A public-facing production deployment in this phase.
- Claiming HA, scalability, or performance that has not been measured.

## 4. Dependencies between requirements

- FR-2 and FR-3 are prerequisites for any `/v1/*` behavior (FR-1).
- FR-5.2 depends on vLLM readiness semantics defined in Phase 1.
- FR-6.4 depends on FR-6.1–6.3 and on the GPU environment.
- FR-7.2 depends on Phase 1 evidence (GPU memory, model choice).
- FR-8 and FR-9 are continuous; they gate phase completion, not just the end.
