# 06 — Risk Assessment

Phase 0 register. Likelihood/impact scored Low/Medium/High.

| ID | Risk | L | I | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | vLLM 0.36.0 is days old and may have regressions | M | H | pin exact version; keep 0.35.0 rollback pin; run Phase 1 smoke + Phase 5 soak; isolate version bump as its own change | engineering |
| R2 | Chosen model does not fit GPU memory after KV cache | M | H | measure first; start with AWQ 7B on T4; have 3B fallback; set `gpu-memory-utilization` conservatively | engineering |
| R3 | Quantization quality loss is unacceptable | M | M | evaluate on documented dataset (FR-8.4) before/after quantization; prefer FP8/bf16 where memory allows | engineering |
| R4 | No GPU/Docker in the dev sandbox → unvalidated GPU claims | H | H | strict gating: GPU items labeled `NOT TESTED`; Phase 1 on Colab; CI only claims CPU results | engineering |
| R5 | Model downloads blocked in sandbox (HF unreachable) | H | M | Phase 1 runs where HF is reachable; no model artifacts in repo; document the constraint | engineering |
| R6 | RunPod cost overrun | M | H | no deployment without approval; budget cap; idle shutdown; prefer spot/community cloud; measure cost per token | operator |
| R7 | Single point of failure / no HA | H | M | disclose limitation; document restart and rollback; design for future multi-replica | engineering |
| R8 | Rate limiter resets on restart; not shared across replicas | M | M | document; persist counters only if horizontal scale is approved (Redis path) | engineering |
| R9 | Gateway proxy adds latency / buffering | M | M | pass-through SSE (no full buffering); measure overhead in benchmarks; aim <5% | engineering |
| R10 | Prompt token limiting is approximate | M | L | character estimate + vLLM hard cap; optional `/tokenize` in Phase 2 | engineering |
| R11 | Dependency supply chain / vulnerabilities | M | M | pinned deps, `pip-audit`, container scan in CI, minimal images | engineering |
| R12 | Secret leakage via logs/env/repo | L | H | `.env` gitignored, keys hashed, logs scrubbed, CI secret scan, pre-commit hooks | engineering |
| R13 | Colab session limits (idle timeout, session cap) disrupt long runs | M | M | checkpoint model load steps; prefer RunPod for long benchmarks; keep runs bounded | engineering |
| R14 | RunPod template/network differences vs Colab | M | M | do not reuse Colab config blindly; validate Docker on RunPod; document differences | engineering |
| R15 | ZeroGPU demo constraints force a different architecture | M | L | isolate demo (ADR-008); evaluate limits before building; label as demo | engineering |
| R16 | Scope creep into K8s/multi-node | M | M | ADR-005 defers; change requires new ADR + approval | engineering |
| R17 | Model license restricts production use | L | H | verify license for the selected model before Phase 3 | operator |
| R18 | Benchmark results not comparable over time | M | M | capture full metadata; store config snapshots; keep datasets in repo | engineering |

## Watch items for Phase 1

- R1, R2, R4, R5 are the highest-priority unknowns; Phase 1 exists to retire them.
- If Phase 1 cannot run on a real GPU, the project stays `NOT TESTED` for all GPU
  acceptance criteria and no production claims are made.

## Escalation triggers

- Any requirement to spend money → explicit user approval.
- Any change to architecture boundaries (exposing vLLM, adding Redis/K8s,
  changing auth model) → new ADR + approval.
- Any fallback from vLLM 0.36.0 to 0.35.0 → report with evidence.
