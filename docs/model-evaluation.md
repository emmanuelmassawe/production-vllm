# Model evaluation (AC-7.5)

## Model under evaluation

**Qwen2.5-7B-Instruct-AWQ** (D1, decision 2026-12-29) — INT4 AWQ (D4) of
Qwen/Qwen2.5-7B-Instruct. Selection rationale: strong general multilingual
chat quality at 7B, official AWQ build, fits >=16 GB GPUs with KV-cache
headroom, and vLLM serves AWQ natively (compute capability >= 7.5).

## Measured operational evaluation (this platform)

| Dimension | Evidence |
|---|---|
| Load & footprint | Phase 1 T4: 11.9/15.4 GiB, ready 140 s; Phase 3/5 A5000: ~19.7-22.7 GiB with gmem 0.85->0.94 |
| Latency | Phase 1: TTFT 50-96 ms, TPOT 21-24 ms, ~42 tok/s (T4, single stream); Phase 5 A5000: TTFT 34-59 ms @1, TPOT 7.8-8.5 ms, ~120 tok/s per stream, 850 tok/s aggregate ceiling |
| Concurrency behavior | ramp 1->16 measured; knee characterized (compute-bound; mns=8 optimal - seqs16 REJECTED) |
| Long-context behavior | KV-cache growth dominates: gmem 0.94 unlocked s4 (long prompts): p95 1647->800 ms, TPOT 10.7->8.4 ms |
| Function/format compliance | OpenAI shapes (chat + completions + stream), finish_reason correct (Phase 3 smoke 9/9, three sessions) |
| Multilingual | demo answers in Kiswahili and English (Phase 7 live, user-confirmed) |
| Stability | 0 errors across 3 full suites (528 requests) + drills; upstream-down drill returned structured 503 |

## Quality evaluation - HONEST LIMITATIONS

- **No standardized quality benchmarks were run** (no MMLU/GSM8K/mt-bench
  evaluations). Quality observations so far are anecdotal (demo answers,
  smoke outputs) - recorded as such, not as scores.
- **AWQ INT4 quality tradeoff is accepted but unquantified** here: INT4
  typically costs a small accuracy delta vs FP16 - the selection accepted
  this for ~2x memory efficiency and the measured speed; a quality gate
  (e.g. an mt-bench subset or the team's own eval set) belongs on the
  production-launch checklist (Phase 8 report).
- Prompt-injection robustness of the *model* is out of scope for this
  platform layer (docs/security.md T7 - the gateway treats prompts as
  opaque content).

## Reproduction

All operational numbers come from committed scripts: benchmarks/run_suite.py
(methodology: docs/benchmarking.md), scripts/runpod/smoke.py,
scripts/runpod/overhead.py, scripts/runpod/phase6_drills.py - raw JSON
on the kept pod volume (/workspace/results/).
