# ADR-003: FastAPI gateway in front of vLLM, separate venvs

**Status:** Accepted (Phase 2) · **Evidence:** 38 tests, smoke 9/9 ×3

## Context
vLLM must never be exposed directly; cross-cutting concerns (auth, limits,
allowlist, metrics) must be testable without a GPU.

## Decision
FastAPI gateway (`apps/gateway/`) as the only edge; installed in its own
venv because vLLM and the gateway pin conflicting fastapi versions.

## Consequences
+ Gateway testable CPU-only; strict dependency pins; metrics contract
  locked by tests (test_metrics_names.py).
− One extra hop: measured overhead 5.4–7.7 ms median (accepted — bounded).
