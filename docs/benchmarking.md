# Benchmark methodology (AC-7.4)

How `benchmarks/run_suite.py` produces every number in
`benchmarks/results/phase5-report.md`. Reproducible, no fabricated values.

## Design

- **Target:** the gateway (production path) — proxy-hop included by design.
- **Determinism:** prompt corpus generated with `random.Random(42)`;
  `temperature=0` everywhere. Same corpus every run → comparable runs.
- **Workload matrix:** 5 scenarios (short/medium/long prompts × short/long
  outputs) × concurrency ramp 1→4→8→16 (per-scenario level lists), each
  level firing N requests through a thread pool.
- **Key:** a bench-only key minted per run with high limits
  (`--rpm 1200 --tpm 500000`) so the gateway's per-key limiter (by-design
  429s) never contaminates measurements.

## What is measured

| Metric | Source | Notes |
|---|---|---|
| TTFT p50/p95 | first SSE content chunk timestamp − request start | streaming scenarios only |
| TPOT median | (e2e − TTFT) ÷ (chunks − 1) | **estimate**: vLLM emits ~1 SSE chunk per token |
| e2e P50/P95/P99 | per-request completion time, linear-interpolation percentiles on the sorted list | all scenarios |
| Aggregate throughput | total output tokens ÷ wall time of the level | tok/s |
| Exact throughput | `usage.completion_tokens` sums (scenario s5, non-streaming) | removes the chunk≈token estimate |
| Error rate | per-level `errors_by_kind` (`http_429`, `connect_error`, ...) + sample message | any non-200 |
| GPU util/mem | `nvidia-smi` sampler thread, 2 s poll → avg/peak | per run |

## Tuning protocol (Phase 5)

Baseline → one flag change → identical suite → **adopt rule:** p95 e2e at
concurrency ≥ 8 improves ≥ 5% with no >2% error rate; otherwise keep the
previous flags and record why (both outcomes recorded: seqs16 REJECTED,
gmem094 ADOPTED).

## Limitations (honest)

1. Stream token counts are estimates (chunk≈token); exact numbers come only
   from non-streaming s5.
2. Cold-start effects are excluded (runs start from a warm engine).
3. Single GPU, single worker — no multi-node/multi-replica findings.
4. Community pods vary run-to-run; only same-session comparisons are
   apples-to-apples (baseline vs experiments were sequential on one pod).
5. n is small per level (8–16 requests) — the report cites medians and
   broad effects (≥5% threshold), not sub-percent claims.
