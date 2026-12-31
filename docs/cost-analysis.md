# Cost analysis (AC-7.3) — real measurements only

All figures are operator-reported RunPod billing or derived from measured
token counts. Nothing is estimated beyond the labeled projections.

## Project-to-date spend (reported)

| Session | Work | Cost |
|---|---|---|
| 2026-12-30 (A5000, bmcd3pbr69w8fs) | Phase 3 validation: bootstrap v2, smoke 9/9, overhead, graceful-shutdown | **$0.41** |
| 2026-12-31 (A5000 + 2 probe pods) | Phase 4: monitoring live validation (incl. V100 AWQ-rejection probe, RTX 4000 Ada volume-stall probe) | **$0.51** |
| 2026-12-31 (A5000, 44a064443fa4) | Phases 5+6: 3 benchmark suites (38,832 output tokens), 2 tuning restarts, drills, restore | **< $0.39** |
| Demo (ongoing) | HF Space CPU tier $0; serverless workers 0–1 (billed per ms only while running) | ~$0 idle; cold start ≈ $0.02; warm request ≈ $0.0005 |
| **Total reported** | Phases 0–7 | **≈ $1.31 of the approved $10 cap (87% under)** |

## Measured unit economics (A5000 Community, ~$0.29–0.40/h observed)

| Figure | Value | Derivation |
|---|---|---|
| Output tokens measured (3 suite runs) | 38,832 | suite JSONs (streams are chunk-estimates; s5 exact) |
| Cost per 1k output tokens, session-real | **≈ $0.010** | $0.39 ÷ 38.8k — includes every install, load, and idle wait |
| Cost per benchmark request | ≈ $0.0007 | $0.39 ÷ ~528 requests |
| Cost per 1M output tokens at saturation | **≈ $0.10–0.13** | hourly price ÷ measured 850 tok/s ceiling (3.06 M tok/h) |
| Proxy-hop overhead cost | 0 | the gateway adds 5.4–7.7 ms median CPU time, no GPU |

**Reading:** sparse sessions pay ~100× the saturation rate because
installs/model loads dominate. A continuously loaded deployment lands near
the saturation figure. Scale-to-zero (demo) is the cheapest shape for
bursty public traffic.

## Production projection (D3 target: RTX 4090 24 GB host)

- Same AWQ model, same flags — expected ceiling ≥ A5000's 850 tok/s
  (4090 has higher memory bandwidth and clocks; measured on Phase 8's
  checklist, not yet claimed).
- Cost model: host hourly rate ÷ measured tok/s after the Phase-8 benchmark
  on that host. Required before any committed production pricing.
