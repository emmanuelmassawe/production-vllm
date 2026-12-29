# 07 — Cost Estimate

**All GPU prices below are indicative planning figures, not quotes.** They must be
verified on the provider's pricing page before any commitment. No paid compute has
been used or authorized yet.

## 1. Cost model

```
hourly_cost = instance_price_per_hour
request_cost ≈ hourly_cost / requests_per_hour
cost_per_1k_output_tokens ≈ hourly_cost / (output_tokens_per_hour / 1000)
idle_cost = instance_price_per_hour * idle_fraction
```

The platform will measure `requests_per_hour` and `output_tokens_per_hour` from
real benchmark runs and fill this in. No fabricated numbers.

## 2. Indicative GPU instance costs (verify before use)

| GPU | Class | Indicative hourly range | Notes |
|---|---|---|---|
| Colab free T4 | 16 GB | $0 | session limits; validation only |
| Colab paid T4 | 16 GB | ~$1–2/hr equivalent | short validation runs |
| Colab paid L4 | 24 GB | ~$2–4/hr equivalent | 7B bf16 feasible |
| Colab paid A100 | 40/80 GB | ~$5–10/hr equivalent | production-class validation |
| RunPod RTX 4090 | 24 GB | ~$0.30–0.60/hr | community vs secure cloud differs |
| RunPod A100 40 GB | 40 GB | ~$1.00–1.80/hr | production target |
| RunPod A100 80 GB | 80 GB | ~$1.50–3.00/hr | large context / throughput |

Factors that change price: community vs secure cloud, on-demand vs spot, region,
disk size, egress. **RunPod pricing must be checked at deployment time.**

## 3. Cost levers

| Lever | Effect | Trade-off |
|---|---|---|
| Quantization (AWQ INT4) | ~2–3× more models per GPU; higher throughput | quality loss (measure) |
| Right-size GPU | avoid over-provisioning | context/throughput limits |
| Spot / community cloud | 30–70% cheaper | preemption, availability |
| Autostart/idle shutdown | avoid idle burn | cold start latency |
| Batch/concurrency tuning | more tokens per dollar | latency at saturation |
| Shorter outputs (`max_tokens` policy) | direct cost cut | task suitability |
| Model size choice | large quality/cost gap | capability requirements |

## 4. Measurement plan (Phase 5)

1. Record instance price, GPU, and configuration.
2. Run the benchmark suite at increasing concurrency until saturation.
3. Compute requests/hour, output tokens/hour, cost/request, cost/1k output tokens,
   idle cost/hour.
4. Repeat for at least two configurations (e.g., AWQ vs FP8, concurrency levels).
5. Store results in `benchmarks/results/` with the exact command and environment
   snapshot. Only real measurements are published.

## 5. Budget guardrails (proposed)

- Phase 1: free Colab tier only unless the user approves otherwise.
- Phase 3+: explicit approval per deployment, with a stated hourly budget and an
  idle-shutdown policy.
- Never leave a paid GPU pod running unattended; document shutdown commands in the
  runbook.

## 6. What this estimate cannot yet answer

- Actual throughput on the chosen GPU (needs Phase 1/5).
- Whether quantization quality is acceptable (needs evaluation).
- Real RunPod pricing and availability (provider page unreachable from sandbox).
- True cost per request under production traffic (needs load tests).
