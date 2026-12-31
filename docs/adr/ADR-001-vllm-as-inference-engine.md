# ADR-001: vLLM as the inference engine

**Status:** Accepted (D2/D6 era, 2026-12-29) · **Evidence:** Phases 1, 3, 5, 7

## Context
The platform needs an OpenAI-compatible serving engine with continuous
batching and quantization support on commodity single GPUs.

## Decision
vLLM (pinned 0.36.0; demo template ships 0.35.0) behind the gateway.

## Consequences
+ Continuous batching, PagedAttention, streaming, native AWQ, /metrics.
− Pin sensitivity (fastapi conflicts → separate venvs); AWQ needs cc ≥ 7.5
  (V100 excluded — observed 2026-12-31); version drift between worker
  template (0.35.0) and pod pin (0.36.0) is acceptable for the demo and
  documented.
