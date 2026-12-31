# ADR-002: AWQ INT4 quantization (D4)

**Status:** Accepted (2026-12-29) · **Evidence:** Phases 1/3/5 measurements

## Context
7B model must fit single-GPU 16–24 GB with KV-cache headroom and high
throughput.

## Decision
Qwen2.5-7B-Instruct-AWQ (official INT4 build).

## Consequences
+ ~2× memory efficiency; measured 850 tok/s aggregate ceiling on A5000.
− Requires compute capability ≥ 7.5; INT4 quality delta accepted but
  unquantified (docs/model-evaluation.md — production-launch checklist).
