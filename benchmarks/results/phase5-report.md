# Phase 5 Report — Performance Engineering (A5000)

> Values below are transcribed from the operator-run suite output
> (`benchmarks/run_suite.py`, JSON on the pod at
> `/workspace/results/phase5-bench-*.json`). No number is hand-invented.

## Run metadata

| Field | Value |
|---|---|
| Date | 2026-12-31, 13:11 UTC |
| GPU | RTX A5000 24564 MiB (single) |
| Driver / CUDA | 595.112.07 / CUDA 13.2 |
| vLLM version | 0.36.0 (pinned) |
| vLLM flags (baseline) | `--gpu-memory-utilization 0.85 --max-model-len 8192 --max-num-seqs 8 --enable-prefix-caching --disable-log-requests` |
| Gateway | :8002 (production path), per-key rate limits for bench key: rpm=1200, tpm=500000 |
| Suite | main `99b9448` (PR #27: errors_by_kind + records file) |
| Model | Qwen2.5-7B-Instruct-AWQ (INT4, D1/D4) |
| Cost | **< $0.39** (operator-reported, RunPod billing) for the combined Phase 5+6 session: 3 full suite runs, tuning restarts, drills, restores |

## Baseline (`phase5-bench-baseline.json`, tag `baseline`)

All levels: **errors = 0** (`errors_by_kind` empty). Tokens in stream
scenarios are estimates (SSE chunks ≈ tokens); s5 is exact (usage).

| Scenario | Conc | agg tok/s | TTFT p50/p95 (ms) | e2e p50/p95/p99 (ms) | TPOT med (ms) | per-req tok/s |
|---|---|---|---|---|---|---|
| s1 short/64t | 1 | 120.9 | 34.5 / 46.1 | 527 / 540 / 547 | 7.82 | — |
| s1 short/64t | 4 | 444.6 | 51.3 / 70.9 | 553 / 585 / 586 | 8.08 | — |
| s1 short/64t | 8 | 804.4 | 101.6 / 134.3 | 624 / 640 / 642 | 8.24 | — |
| s1 short/64t | 16 | 856.3 | 329.9 / 669.3 | 874 / 1174 / 1180 | 8.46 | — |
| s2 short/256t | 1 | 120.9 | 35.7 / 40.5 | 658 / 877 / 879 | 7.94 | — |
| s2 short/256t | 4 | 407.2 | 44.9 / 74.5 | 762 / 902 / 907 | 8.14 | — |
| s2 short/256t | 8 | 674.5 | 106.3 / 141.1 | 743 / 1007 / 1020 | 8.45 | — |
| s3 medium/64t | 1 | 112.3 | 58.5 / 66.2 | 520 / 558 / 563 | 8.06 | — |
| s3 medium/64t | 4 | 375.0 | 92.9 / 162.6 | 650 / 696 / 701 | 8.67 | — |
| s4 long/256t | 1 | 99.9 | 175.2 / 183.9 | 858 / 893 / 897 | 8.01 | — |
| s4 long/256t | 4 | 247.2 | 406.4 / 593.1 | 1278 / 1647 / 1772 | 10.76 | — |
| s5 exact/128t | 1 | 121.6 | — | 620 / 854 / 877 | — | 121.3 |
| s5 exact/128t | 4 | 465.6 | — | 797 / 867 / 893 | — | 118.3 |
| s5 exact/128t | 8 | 692.4 | — | 900 / 960 / 962 | — | 107.7 |

GPU sampler: util avg **96.2%**, peak 100%; mem avg 19839 MiB, peak
20109 MiB of 24564.

## Observations (from the measured data only)

1. **Decode engine saturates ≈ 850 est tok/s (s1) / 692 exact tok/s (s5).**
   Aggregate throughput flattens between conc 8 and 16 (+6% only) while GPU
   util is already ~96% — compute-bound, not KV-bound.
2. **The conc-16 knee is `--max-num-seqs 8`.** With only 8 batch slots, 8 of
   the 16 concurrent requests wait: TTFT p50 jumps 102→330 ms and e2e p95
   640→1174 ms, while aggregate barely moves. First experiment: raise to 16.
3. **TPOT is rock-stable ≈ 7.8–8.5 ms** across the ramp (per-stream decode
   rate ≈ 120 tok/s); rises to 10.8 ms only for long prompts at conc 4
   (prefill pressure), matching TTFT growth in s4 (175→406 ms).
4. **Long prompts pay at the front door:** s4 TTFT p50 is 175 ms at conc 1
   (prefill of ~720-word inputs) vs 34–59 ms elsewhere.
5. **Memory headroom:** peak 20.1 of 24.6 GiB at gmem 0.85 → the 0.94
   experiment has ~2.2 GiB of KV-cache budget to give.
6. Prefix caching was already ON in the baseline flags → the `prefix-on`
   experiment is a verification, not a change.

## Tuning experiments

Decision rule (docs/phase5/README.md): adopt only if p95 e2e at conc ≥ 8
improves ≥ 5% without >2% errors; otherwise keep previous flags and record
why. (The earlier `mns128` idea is superseded: 128 >> tested concurrency;
the binding value is 8 → tested next value is 16.)

| Tag | Change | Result vs baseline | Adopted? |
|---|---|---|---|
| baseline | v2.3 defaults (mns=8, gmem=0.85, prefix ON) | reference | — |
| seqs16 | `--max-num-seqs 16` | **REJECTED (2026-12-31):** s1 c16 e2e p95 1174→1212 ms (+3.2%), TTFT p50 330→399 ms (+21%), s1 c8 TTFT p50 102→121 ms; s5 c8 p95 960→966 ms (+0.6%) while aggregate dropped −4.7% (692→660 exact). No level met the −5% p95 rule. Interpretation: the A5000 is compute-bound (~850 est tok/s ceiling); more batch slots split the same decode compute across more streams, worsening per-stream TTFT. | **NO — keep mns=8** |
| gmem094 | `--gpu-memory-utilization 0.94` (mns back to 8) | **ADOPTED (2026-12-31, mem verified 22.7 GiB avg by sampler):** long/medium workloads transformed — s4 c4 e2e p95 1647→800 ms (**−51.4%**), TTFT p50 406→68 ms (−83%), agg 247→422 tok/s (+70.5%), TPOT 10.74→8.41 ms; s4 c1 e2e p95 −15.7%; s3 c4 e2e p95 696→600 ms (−13.8%), s3 c1 TTFT −38%; s2 c8 TTFT −10%; s5 c8 p95 −2.7%, aggregate unchanged (692→693 exact). Tradeoff on short-prompt saturation: s1 c16 p95 +2.7%, agg −3.2% (compute-bound either way). Errors 0 in all levels. Mechanism: at 0.85 the KV cache could not hold 8 concurrent long-context requests → admission delay/preemption dominated s4; 0.94 adds ~2.8 GiB KV → all slots run concurrently. | **YES** |
| prefix-on | verified already ON | no change needed | — |

### Adopted production config (measured, 2026-12-31)

`--gpu-memory-utilization 0.94 --max-model-len 8192 --max-num-seqs 8 --enable-prefix-caching --disable-log-requests` — GPU sampler: util avg 94.2%, mem avg/peak 22673 MiB (of 24564). Bootstrap default updated to 0.94 to match.

## Cost per request / per 1k output tokens

Measured inputs (all from the pod JSONs + operator-reported spend):

- Output tokens across the three full suite runs: **38,832** (baseline 12,979
  + seqs16 12,912 + gmem094 12,941; stream scenarios are chunk-estimates, s5
  exact) + ~528 benchmark requests + ~25 drill/smoke requests.
- Session cost: **< $0.39** (includes installs, model loads, idle operator
  wait — everything).

| Figure | Value | Basis |
|---|---|---|
| Cost per 1k output tokens, **session-real** (all overhead included) | **≈ $0.010** | $0.39 ÷ 38.8k tokens |
| Cost per request (benchmark requests, overhead included) | **≈ $0.0007** | $0.39 ÷ ~528 requests |
| Cost per 1M output tokens, **at saturation** (engineering figure) | **≈ $0.10–0.13** | A5000 Community $0.29–0.40/h ÷ 3.06M tok/h at the measured 850 tok/s ceiling |

Read: idle/overhead dominates a sparse session (~100× vs saturation);
a continuously-loaded deployment on the adopted config lands near the
saturation figure. No number here is fabricated — every input is measured
or operator-reported.

## Reproduction

`docs/phase5/README.md` operator block, per-run `--tag`/`--out`. Raw JSON +
per-request records: `/workspace/results/phase5-bench-*.json` and
`*-records.json` on the kept volume.
