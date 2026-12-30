# Phase 2 — Core Inference Platform (gateway)

**Date:** 2026-12-29 · **Environment:** CPU-only sandbox (Debian 12, Python 3.11.2, no GPU/Docker)
**Status:** COMPLETE for CPU-testable scope. GPU items remain NOT TESTED until Phase 3/5.

## Scope delivered

FastAPI gateway in front of the internal vLLM OpenAI server (`apps/gateway/`):

| Module | Responsibility |
|---|---|
| `config.py` | pydantic-settings, `GATEWAY_` prefix, env validation, parsed CORS/model allowlists |
| `auth.py` | API keys: `sha256(salt ‖ key)`, prefix lookup, constant-time verify, JSON store |
| `keys.py` | `gateway-keys` CLI: create (secret shown once) / list / revoke |
| `validation.py` | Pydantic request models, model allowlist, prompt char/token caps, `max_tokens` cap, `n=1`, upstream payload builder |
| `rate_limit.py` | Per-key token buckets (RPM + TPM), per-key overrides, `Retry-After` |
| `concurrency.py` | Bounded in-flight semaphore → 429 when saturated |
| `proxy.py` | httpx async client: non-streaming, SSE pass-through, `/health`, `/v1/models`, normalized upstream errors (400→400, 5xx→502, unreachable→503, timeout→504) |
| `errors.py` | `GatewayError` hierarchy → OpenAI-style error JSON |
| `logging.py` | structlog JSON, request-ID context binding, no prompts/keys logged |
| `metrics.py` | prometheus-client counters/histograms/gauge (`gateway_*`) |
| `main.py` | App factory, body-size + request-context middleware, auth dependency, routes (`/health`, `/ready`, `/metrics`, `/v1/models`, `/v1/chat/completions`, `/v1/completions`), streaming bridge |

Infrastructure & CI (authored; validated only by inspection — no Docker in sandbox):

- `infrastructure/docker/Dockerfile.gateway` — python:3.11-slim, pinned deps, non-root, healthcheck.
- `infrastructure/docker/Dockerfile.vllm` + `docker-compose.yml` — vLLM `0.36.0` with the Phase 1-validated flags; vLLM on an `internal` network, gateway the only published service; HF cache volume.
- `.github/workflows/ci.yml` — ruff → mypy → pytest → pip-audit on push/PR.
- `.env.example` — full `GATEWAY_*` reference + `HUGGING_FACE_HUB_TOKEN`.

## Test evidence (commands + results)

Run in `apps/gateway/.venv` (pins: fastapi 0.170.3, pydantic 2.14.4, pydantic-settings 2.16.4, uvicorn 0.58.0, httpx 0.29.0, prometheus-client 0.27.0, structlog 26.1.0, python-dotenv 1.2.5; dev: pytest 9.2.0, pytest-asyncio 1.5.0, ruff 0.17.8, mypy 2.5.0, pip-audit 2.10.1):

| Check | Command | Result |
|---|---|---|
| Tests | `pytest apps/gateway/tests` | **35 passed** in 0.57 s |
| Lint | `ruff check apps/gateway` | **All checks passed** |
| Types | `mypy apps/gateway/src/gateway` | **no issues in 13 files** |
| Dependency audit | `pip-audit -r requirements.txt --disable-pip --no-deps` | **No known vulnerabilities found** |
| CI (GitHub Actions) | run 52605320894 on PR #2 | **PASS** in 31 s (ruff, mypy, pytest, pip-audit) |
| Server smoke | `gateway` (no upstream) | `/health` 200, `/metrics` 200, `/ready` 503 (upstream down — expected), unauthenticated POST → 401 |
| Keys CLI smoke | `gateway-keys create/list/revoke` | secret shown once; store contains `salt`+`hash` only |

Integration tests exercise a mock vLLM upstream (`httpx.MockTransport`) — auth, validation, rate limiting, concurrency, proxy mapping, streaming, and security cases (secret never echoed/logged).

## Acceptance criteria mapping

| # | Criterion | State |
|---|---|---|
| AC-2.1 | API key auth enforced | **PASS** (401 tests: missing/malformed/unknown/revoked) |
| AC-2.2 | Keys hashed at rest | **PASS** (`test_keys_cli.py` asserts plaintext absent from store file; hash == sha256(salt‖key)) |
| AC-2.3 | Rate limiting enforced | **PASS** (429 + `Retry-After`, per-key overrides, disable switch) |
| AC-2.4 | Input limits enforced | **PASS** (body 413, prompt chars/tokens 400, `max_tokens` 400, unknown model 400) |
| AC-2.5 | Request IDs generated and logged | **PASS** (header asserted in tests; smoke log shows `request_id` per request) |
| AC-2.6 | Error normalization, no internal leakage | **PASS** (OpenAI-style errors; 500 handler returns generic message; secret-not-echoed test) |
| AC-2.7 | `/health` and `/ready` behave correctly | **PASS** (ready reflects upstream; 503 when down) |
| AC-2.8 | Graceful shutdown drains requests | **PARTIAL** — uvicorn drains in-flight requests and lifespan closes the proxy client; no automated shutdown test (verified manually in smoke run). Full runbook evidence deferred to Phase 3. |
| AC-3.1–3.5 | Unit/integration/security/lint/types/audit | **PASS** (GitHub Actions run 52605320894, 31 s) |
| AC-3.6 | Docker images build | **NOT TESTED** (no Docker daemon in sandbox) |
| AC-3.7 | Compose brings up stack | **NOT TESTED** (requires GPU host, Phase 3) |
| AC-4.5 | Structured logs without secrets/prompts | **PASS** (JSON logs carry request IDs, method, path, status; no body content) |

## Limitations (documented, known)

1. **Token pre-limit is char-based** (`len//4` estimate); exact tokenizer accounting happens upstream. TPM budgeting includes `max_tokens`.
2. **In-memory rate limiting per replica** (decision D5): correct for a single gateway; Redis path documented for horizontal scale.
3. **Streaming usage accounting** relies on the upstream sending a final `usage` chunk (`stream_options.include_usage` is added to upstream payloads).
4. **Docker/Compose authored but not executed** — sandbox has no Docker. CI **passed** on GitHub Actions (ruff, mypy, pytest, pip-audit); image builds are validated in Phase 3.
5. **Proxy-hop overhead unmeasured** — CPU-only sandbox cannot measure production latency; Phase 5 benchmarks on GPU.
6. **Single-node, no HA** — consistent with Phase 0 scope decisions.

## Changed files

- `apps/gateway/pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `README.md`
- `apps/gateway/src/gateway/`: `__init__.py`, `config.py`, `logging.py`, `metrics.py`, `errors.py`, `auth.py`, `validation.py`, `rate_limit.py`, `concurrency.py`, `proxy.py`, `keys.py`, `main.py`, `__main__.py`
- `apps/gateway/tests/`: `conftest.py`, `test_health.py`, `test_auth.py`, `test_validation.py`, `test_rate_limit.py`, `test_concurrency.py`, `test_proxy.py`, `test_security.py`, `test_keys_cli.py`
- `infrastructure/docker/`: `Dockerfile.gateway`, `Dockerfile.vllm`, `docker-compose.yml`
- `.github/workflows/ci.yml`, `.dockerignore`, `.env.example`
- Docs: this file, `docs/phase0/09-acceptance-criteria.md`, `docs/phase0/08-roadmap.md`, `docs/phase0/README.md`

## Gate status

Phase 2 gate (report changed files, test results, limitations) — **met above**.
GPU-side items (image builds, compose up, real vLLM behind the gateway, DCGM)
stay NOT TESTED for Phase 3/5. **Next gate: user approval of Phase 3**
(RunPod deployment plan + budget; no spend without explicit approval).
