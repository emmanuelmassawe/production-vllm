# Phase 5 — Performance Engineering

**Status: VALIDATED (2026-12-31, RTX A5000, adopted config). Suite + baseline + 2 experiments measured; gmem094 adopted into the bootstrap default. Session cost PENDING operator report — token totals recorded, formula ready in `benchmarks/results/phase5-report.md`.**

## Scope (per `docs/phase0/08-roadmap.md` Phase 5)

- Benchmark suite + workload matrix; run on the real pod through the **gateway** (production path).
- Analyze TTFT, TPOT (estimate via SSE chunks), P50/P95/P99 e2e latency, aggregate throughput, GPU util/memory, error rate.
- Tuning experiments on the vLLM flags, each change measured before/after and documented.
- Cost per request / per 1k output tokens from real runs.

## Suite: `benchmarks/run_suite.py`

Runs against the gateway with the ADMIN key (never printed). Streaming
scenarios record TTFT (first SSE chunk) and count content chunks as
**estimated** output tokens (vLLM emits ~1 chunk/token); scenario `s5` is
non-streaming and reports **exact** tokens from `usage.completion_tokens`.

| Scenario | Prompt | max_tokens | Mode | Concurrency ramp | Reqs/level |
|---|---|---|---|---|---|
| s1-short-in-short-out | ~1 sentence | 64 | stream | 1, 4, 8, 16 | 16 |
| s2-short-in-long-out | ~1 sentence | 256 | stream | 1, 4, 8 | 12 |
| s3-medium-in-short-out | ~130 words | 64 | stream | 1, 4 | 12 |
| s4-long-in-long-out | ~720 words | 256 | stream | 1, 4 | 8 |
| s5-throughput-exact | ~1 sentence | 128 | **non-stream** | 1, 4, 8 | 12 |

Deterministic corpus (`random.Random(42)`, temperature 0). A GPU sampler
thread polls `nvidia-smi` every 2 s (util %, mem MiB → avg/peak). Full run
≈ 176 requests / ~10–20 min on the A5000; `--quick` ≈ 18 requests / ~2–4 min.

## Operator session (A5000 warm, ≈ $0.2–0.4)

`/workspace/gateway.env` holds only gateway config (the key store keeps
hashes — raw keys are minted per run and printed once), so the benchmark
block mints its own key inline. One paste, no manual substitution:

```bash
GATEWAY_PORT=8002 bash /workspace/bootstrap.sh          # warm start (~4-6 min)
bash /workspace/start_monitoring.sh                     # monitoring live for the session
```

Then (single paste — creates the key, launches in background, tails):

```bash
curl -fsSL -o /workspace/production-vllm/benchmarks/run_suite.py \
  https://raw.githubusercontent.com/emmanuelmassawe/production-vllm/main/benchmarks/run_suite.py
mkdir -p /workspace/results
set -a; . /workspace/gateway.env; set +a
BENCH_KEY=$(/root/gateway-venv/bin/gateway-keys create --name phase5-bench --rpm 1200 --tpm 500000 | grep '^vllm_live_' | head -1) && \
ADMIN_API_KEY="$BENCH_KEY" nohup /root/gateway-venv/bin/python /workspace/production-vllm/benchmarks/run_suite.py \
  --base http://127.0.0.1:8002 --model qwen2.5-7b-instruct \
  --tag baseline --out /workspace/results/phase5-bench-baseline.json > /workspace/bench.log 2>&1 &
tail -f /workspace/bench.log
```

(The key is created in the run's own shell and passed to the suite via the
environment — it is never pasted into chat and never written to disk.
The high rpm/tpm overrides are required: the default per-key limits are
rpm=60 / tpm=100k and the ramp would throttle itself with 429s — observed
2026-12-31 when the first baseline run hit the rpm bucket mid-s2. The
suite now also reports `errors_by_kind` per level so throttling is visible
in the JSON itself.)

## Tuning experiment matrix (measure → change → re-measure)

Baseline flags (bootstrap v2.3): `--gpu-memory-utilization 0.85
--max-model-len 8192 --max-num-seqs 8 --enable-prefix-caching
--disable-log-requests`. The baseline run (2026-12-31) showed the conc-16
knee (TTFT p50 102→330 ms, e2e p95 640→1174 ms, aggregate ~flat). The
`seqs16` experiment tested the hypothesis that the knee was queueing —
**rejected**: the GPU is compute-bound and raising slots worsened per-stream
TTFT (report table). The knee is compute saturation, not a tunable queue.

| Tag | Change | Hypothesis to verify | Outcome |
|---|---|---|---|
| `baseline` | v2.3 defaults (mns=8, gmem=0.85, prefix ON) | reference point | measured |
| `seqs16` | `--max-num-seqs 16` | conc-16 queueing collapses | **REJECTED** (no −5% p95 gain; TTFT regressed) |
| `gmem094` | `--gpu-memory-utilization 0.94` (from 0.85) | +~2.2 GiB KV cache → headroom | **ADOPTED** (s4 c4 p95 −51%, agg +70%; tradeoff on short prompts documented) |
| `prefix-on` | verified already ON in baseline | no change needed | recorded |

**Adopted config** (bootstrap default, evidence in `benchmarks/results/phase5-report.md`):
`--gpu-memory-utilization 0.94 --max-model-len 8192 --max-num-seqs 8 --enable-prefix-caching`.

Decision rule: adopt a change only if **p95 e2e at conc ≥ 8 improves ≥ 5%**
without a >2% error rate; otherwise keep the previous flag set and record why.

## Acceptance mapping

- AC-5.1 TTFT — PASS at conc 1 (Phase 1); suite re-measures under ramp.
- AC-5.2 TPOT — PASS at conc 1 (Phase 1); suite adds concurrency levels.
- AC-5.3 P50/P95/P99 — closed by the suite (e2e percentiles per level).
- AC-5.4 Throughput at ramp — closed by `agg_tok_per_s_*` per level.
- AC-5.5 Output tokens/s — exact in s5, estimated in stream scenarios.
- AC-5.6 GPU util/memory — closed by the GPU sampler (avg/peak per run).
- AC-5.7 Error rate under load — closed by `error_rate_pct` per level.

Report: `benchmarks/results/phase5-report.md` (numbers filled only from the
JSON files produced on the pod — no fabricated values).
