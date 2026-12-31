# Phase 5 Report — Performance Engineering (A5000)

> **STATUS: PENDING POD SESSION.** Every value below is filled ONLY from the
> JSON files produced by `benchmarks/run_suite.py` on the pod. No number in
> this report may be written by hand from memory or estimated on paper.

## Run metadata (fill per session)

| Field | Value |
|---|---|
| Date | PENDING |
| GPU | PENDING (expect RTX A5000 24564 MiB) |
| Driver / CUDA | PENDING (from `nvidia-smi` header) |
| vLLM version | 0.36.0 (pinned) |
| vLLM flags | PENDING (bootstrap defaults for `baseline`; deltas per tag) |
| Gateway | :8002 (production path) |
| Suite commit | PENDING |
| Cost | PENDING (operator-reported) |

## Baseline results (`phase5-bench-baseline.json`)

PENDING — table auto-shaped from JSON:

| Scenario | Conc | n | err% | TTFT p50/p95 (ms) | e2e p50/p95/p99 (ms) | TPOT med (ms, est) | agg tok/s | per-req tok/s |
|---|---|---|---|---|---|---|---|---|

## Tuning experiments

| Tag | Change | Result vs baseline | Adopted? |
|---|---|---|---|
| baseline | v2.3 defaults | reference | — |
| mns128 | max-num-seqs 128 | PENDING | PENDING |
| gmem094 | gpu-memory-utilization 0.94 | PENDING | PENDING |
| prefix-on | prefix caching verified | PENDING | PENDING |

Decision rule (README): adopt only if p95 e2e at conc ≥ 8 improves ≥ 5%
without >2% errors; otherwise keep previous flags and record why.

## GPU (sampler, avg/peak)

PENDING.

## Cost per request / per 1k output tokens

PENDING — from exact-token scenario s5 totals and the operator-reported
session cost.

## Reproduction

Commands per `docs/phase5/README.md` (operator session block) with each
run's `--tag`/`--out`. Raw JSON files live in `/workspace/results/` on the
kept volume.
